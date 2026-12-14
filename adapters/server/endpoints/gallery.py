"""Gallery API - endpoints for viewing and filtering ranked images."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from flask import Blueprint, Flask, jsonify, request

from ....core.observability.logger import get_logger, ModuleLogger
from ....domain.graph.node_proxy import NodeProxy
from ....domain.ports.repository import ImageRow
from ..deps import ServerDeps, get_server_deps

gallery_bp = Blueprint("gallery_v2", __name__, url_prefix="/api/gallery")
logger: ModuleLogger = get_logger(__name__)


class SearchTerm(BaseModel):
    """One weighted term in the structured gallery search expression.

    Null weights mean the term matches at every weight; a range is only
    applied when both bounds are given.
    """

    kind: Literal["prompt", "model", "lora", "filename"]
    term: str = Field(..., min_length=1)
    min_weight: float | None = Field(default=None, ge=-3.0, le=2.0)
    max_weight: float | None = Field(default=None, ge=-3.0, le=2.0)
    connector: Literal["and", "or"] = "and"
    negate: bool = False

    @model_validator(mode="after")
    def _check_range(self) -> SearchTerm:
        if (self.min_weight is None) != (self.max_weight is None):
            raise ValueError("min_weight and max_weight must be given together or both be null")
        if (
            self.min_weight is not None
            and self.max_weight is not None
            and self.min_weight > self.max_weight
        ):
            raise ValueError("min_weight must not exceed max_weight")
        return self


class SearchGroup(BaseModel):
    """One grouped expression; connector joins it to the previous group."""

    connector: Literal["and", "or"] = "and"
    terms: list[SearchTerm] = Field(default_factory=list[SearchTerm])


class SearchGroupsPayload(BaseModel):
    groups: list[SearchGroup] = Field(default_factory=list[SearchGroup])
    terms: list[SearchTerm] = Field(default_factory=list[SearchTerm])


def _combine(matches: list[bool], connectors: list[str]) -> bool:
    """Combine booleans; AND binds tighter than OR."""
    or_groups: list[bool] = []
    current = False
    for index, matched in enumerate(matches):
        connector = connectors[index] if index > 0 else "and"
        if index > 0 and connector == "and":
            current = current and matched
        else:
            if index > 0:
                or_groups.append(current)
            current = matched
    or_groups.append(current)
    return any(or_groups)


def _selected_score(node: NodeProxy, score_type: str) -> float:
    """Score value in the requested form: public, trueskill, or position_score."""
    if score_type == "trueskill":
        return float(node.trueskill_score)
    if score_type == "position_score":
        return float(node.position_score)
    return node.score


@gallery_bp.route("/images", methods=["GET"])
def list_images():
    deps = get_server_deps()
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = request.args.get("per_page", 20, type=int)
    if per_page < 1 or per_page > 100:
        per_page = 20

    nodes = deps.graph.get_all_nodes()
    score_type = request.args.get("score_type", "public").lower()
    score_min = request.args.get("score_min", 0.0, type=float)
    score_max = request.args.get("score_max", 1.0, type=float)
    comparisons_min = request.args.get("comparisons_min", 0, type=int)
    comparisons_max = request.args.get("comparisons_max", 999999, type=int)
    search_mode = request.args.get("search_mode", "both").lower()
    tags_query = request.args.get("tags", "").strip().lower()
    search_tags = [tag.strip() for tag in tags_query.split(",")] if tags_query else []
    raw_filters = request.args.get("filters")
    payload = (
        SearchGroupsPayload.model_validate_json(raw_filters)
        if raw_filters
        else SearchGroupsPayload()
    )
    groups = payload.groups
    if not groups and payload.terms:
        groups = [SearchGroup(terms=payload.terms)]
    terms = [term for group in groups for term in group.terms]
    term_sets: list[set[str]] = []
    for term in terms:
        if term.kind == "filename":
            needle = term.term.lower()
            term_sets.append(
                {
                    node.data["filename"]
                    for node in nodes
                    if needle in node.data["filename"].lower()
                }
            )
        else:
            term_sets.append(
                deps.graph.find_images_for_parameter(
                    term.term,
                    term.kind,
                    term.min_weight if term.min_weight is not None else float("-inf"),
                    term.max_weight if term.max_weight is not None else float("inf"),
                )
            )
    # Before the first rebuild the parameter tables are empty; keep prompt
    # search usable from the raw prompt tags until that rebuild happens.
    for index, term in enumerate(terms):
        if term_sets[index] or term.kind != "prompt":
            continue
        in_default_range = term.min_weight is None or (
            term.max_weight is not None and term.min_weight <= 1.0 <= term.max_weight
        )
        if not in_default_range:
            continue
        needle = term.term.lower()
        term_sets[index] = {
            node.data["filename"]
            for node in nodes
            if needle in (node.data.get("prompt_tags") or "").lower()
        }

    filtered_and: list[tuple[float, ImageRow]] = []
    filtered_or: list[tuple[float, ImageRow]] = []
    for node in nodes:
        img = node.data
        score_value = _selected_score(node, score_type)
        if not (score_min <= score_value <= score_max):
            continue
        comp_count = int(img.get("comparison_count", 0))
        if not (comparisons_min <= comp_count <= comparisons_max):
            continue

        if groups:
            matches = [
                (img["filename"] in found) != term.negate
                for found, term in zip(term_sets, terms)
            ]
            group_results: list[bool] = []
            offset = 0
            for group in groups:
                size = len(group.terms)
                group_results.append(
                    _combine(
                        matches[offset : offset + size],
                        [term.connector for term in group.terms],
                    )
                )
                offset += size
            if _combine(group_results, [group.connector for group in groups]):
                filtered_and.append((score_value, img))
            continue

        if not search_tags:
            filtered_and.append((score_value, img))
            continue

        img_tags = ((img.get("prompt_tags") or "") + " " + img["filename"]).lower()
        if all(tag in img_tags for tag in search_tags):
            filtered_and.append((score_value, img))
        elif search_mode != "and" and any(tag in img_tags for tag in search_tags):
            filtered_or.append((score_value, img))

    sort_by = request.args.get("sort", "score_desc")

    def sort_list(items: list[tuple[float, ImageRow]]) -> None:
        if sort_by == "score_asc":
            items.sort(key=lambda item: item[0])
        elif sort_by == "score_desc":
            items.sort(key=lambda item: item[0], reverse=True)
        elif sort_by == "comparisons_asc":
            items.sort(key=lambda item: int(item[1]["comparison_count"]))
        elif sort_by == "comparisons_desc":
            items.sort(key=lambda item: int(item[1]["comparison_count"]), reverse=True)
        elif sort_by == "added_desc":
            items.sort(key=lambda item: item[1].get("added_at", 0.0), reverse=True)
        elif sort_by == "added_asc":
            items.sort(key=lambda item: item[1].get("added_at", 0.0))

    if search_tags and not terms:
        sort_list(filtered_and)
        sort_list(filtered_or)
        filtered = (
            filtered_or
            if search_mode == "or"
            else filtered_and if search_mode == "and" else filtered_and + filtered_or
        )
    else:
        filtered = filtered_and
        sort_list(filtered)

    total = len(filtered)
    offset = (page - 1) * per_page
    paginated = filtered[offset : offset + per_page]
    images = [
        {
            "filename": item[1]["filename"],
            "score": round(item[0], 3),
            "file": f"{item[1]['filename']}?score={round(item[0], 3)}",
            "comparison_count": int(item[1].get("comparison_count", 0)),
            "prompt_tags": item[1].get("prompt_tags"),
        }
        for item in paginated
    ]
    result = jsonify(
        {
            "images": images,
            "total": total,
            "page": page,
            "per_page": per_page,
            "max_comparison_count": max(
                (int(item[1].get("comparison_count", 0)) for item in filtered_and + filtered_or), default=0
            ),
        }
    )
    return result


@gallery_bp.route("/image/<path:filename>", methods=["GET"])
def get_image_info(filename: str):
    deps = get_server_deps()
    node = deps.graph.get_node(filename)
    if node is None:
        result = jsonify({"error": "Image not found"}), 404
        return result
    properties = deps.pairing_processor.describe_image_properties(node.filename)
    result = jsonify(
        {
            "filename": node.filename,
            "score": round(node.score, 4),
            "link_count": node.link_count,
            "last_compared_at": node.last_compared_at,
            "prompt_tags": node.prompt_tags,
            "parameters": properties["parameters"],
            "metadata": properties["metadata"],
        }
    )
    return result


@gallery_bp.route("/history/<path:filename>", methods=["GET"])
def get_image_history(filename: str):
    deps = get_server_deps()
    score_type = request.args.get("score_type", "public").lower()
    wins: list[dict[str, Any]] = []
    losses: list[dict[str, Any]] = []
    for link in deps.graph.get_all_links():
        if link.winner != filename and link.loser != filename:
            continue
        opponent = link.loser if link.winner == filename else link.winner
        opponent_node = deps.graph.get_node(opponent)
        if opponent_node is None:
            opponent_score = 0.5
        else:
            opponent_score = _selected_score(opponent_node, score_type)
        item = {
            "opponent": opponent,
            "opponent_score": opponent_score,
            "timestamp": link.timestamp,
        }
        if link.winner == filename:
            wins.append(item)
        else:
            losses.append(item)

    result = jsonify(
        {
            "filename": filename,
            "wins": wins,
            "losses": losses,
            "total_comparisons": len(wins) + len(losses),
        }
    )
    return result


class CommonPropertiesPayload(BaseModel):
    files: list[str] = Field(..., min_length=2)


@gallery_bp.route("/common", methods=["POST"])
def common_properties():
    deps = get_server_deps()
    payload = CommonPropertiesPayload.model_validate(request.get_json(silent=True) or {})
    result = deps.pairing_processor.describe_common_properties(payload.files)
    return jsonify(result)


@gallery_bp.route("/options", methods=["GET"])
def list_parameter_options():
    kind = request.args.get("kind", "prompt")
    if kind not in ("prompt", "model", "lora", "filename"):
        result = jsonify({"error": "Invalid parameter kind"}), 400
        return result
    prefix = request.args.get("prefix", "").strip()
    deps = get_server_deps()
    if kind == "filename":
        options = sorted(
            {
                node.data["filename"]
                for node in deps.graph.get_all_nodes()
                if prefix.lower() in node.data["filename"].lower()
            }
        )
        result = jsonify({"options": options})
        return result
    rows = deps.graph.list_parameters(kind, prefix)
    options = [row["name"] for row in rows]
    if not options and kind == "prompt":
        values: set[str] = set()
        for node in deps.graph.get_all_nodes():
            for value in (node.data.get("prompt_tags") or "").split(","):
                value = value.strip()
                if value and prefix.lower() in value.lower():
                    values.add(value)
        options = sorted(values)
    result = jsonify({"options": options})
    return result


def register_gallery_routes(app: Flask, deps: ServerDeps) -> None:
    app.extensions["server_deps"] = deps
    app.register_blueprint(gallery_bp)
