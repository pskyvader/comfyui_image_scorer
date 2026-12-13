from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from textwrap import wrap

import numpy as np
from tqdm import tqdm

from comfyui_image_scorer.domain.graph.chain_manager import ChainManager
from comfyui_image_scorer.domain.graph.node_proxy import NodeProxy
from comfyui_image_scorer.domain.ports.graph import CrystalGraphPort

SCORE_FORMS = ("public", "trueskill", "position")


def score_values(nodes: Sequence[NodeProxy], score_form: str) -> dict[str, float]:
    if score_form not in SCORE_FORMS:
        raise ValueError(f"unknown score form: {score_form}")
    values: dict[str, float] = {}
    for node in nodes:
        name = str(node.filename)
        if score_form == "public":
            values[name] = float(node.score)
        elif score_form == "position":
            values[name] = float(node.position_score) / 100.0
        else:
            values[name] = float(node.trueskill_score)
    if score_form == "trueskill" and values:
        low, high = min(values.values()), max(values.values())
        span = high - low
        if span > 0.0:
            values = {name: (value - low) / span for name, value in values.items()}
    return values


def candidate_pairs(
    nodes: Sequence[NodeProxy],
    scores: Mapping[str, float],
    min_gap: float,
    max_gap: float,
    min_score: float,
    max_score: float,
    per_node: int,
    seed: int,
) -> list[tuple[NodeProxy, NodeProxy]]:
    ordered = sorted(nodes, key=lambda node: scores[node.filename])
    values = np.array([scores[node.filename] for node in ordered], dtype=np.float64)
    score_low = int(np.searchsorted(values, np.float64(min_score), side="left"))
    score_high = int(np.searchsorted(values, np.float64(max_score), side="right"))
    rng = random.Random(seed)
    pairs: list[tuple[NodeProxy, NodeProxy]] = []
    with tqdm(
        total=len(ordered), desc="Forming score-gap pairs", unit="node", delay=3
    ) as bar:
        for position, node in enumerate(ordered):
            if position < score_low or position >= score_high:
                bar.update(1)
                continue
            low = max(
                int(
                    np.searchsorted(
                        values, np.float64(values[position] + min_gap), side="left"
                    )
                ),
                score_low,
            )
            high = min(
                int(
                    np.searchsorted(
                        values, np.float64(values[position] + max_gap), side="right"
                    )
                ),
                score_high,
            )
            if high > low:
                choices = rng.sample(range(low, high), min(per_node, high - low))
                pairs.extend(
                    (node, ordered[index])
                    for index in choices
                    if index != position and values[index] >= values[position]
                )
            bar.update(1)
    rng.shuffle(pairs)
    return pairs


def filter_pairs(
    pairs: Sequence[tuple[NodeProxy, NodeProxy]],
    sigma_threshold: float,
    comparison_threshold: int,
    candidate_limit: int,
) -> tuple[list[tuple[NodeProxy, NodeProxy]], dict[str, int]]:
    stats: dict[str, int] = {"sigma": 0, "settled": 0}
    kept: list[tuple[NodeProxy, NodeProxy]] = []
    with tqdm(
        total=len(pairs),
        desc="Filtering candidate pairs",
        unit="pair",
        delay=3,
        mininterval=1.0,
        miniters=1000.0,
    ) as bar:
        for loser, winner in pairs:
            if (
                loser.sigma_uncertainty < sigma_threshold
                or winner.sigma_uncertainty < sigma_threshold
            ):
                stats["sigma"] += 1
                bar.update(1)
                continue
            if (
                loser.link_count > comparison_threshold
                and winner.link_count > comparison_threshold
            ):
                stats["settled"] += 1
                bar.update(1)
                continue
            kept.append((loser, winner))
            bar.update(1)
            if len(kept) >= candidate_limit:
                break
    return kept, stats


def rank_by_cascade(
    pairs: Sequence[tuple[NodeProxy, NodeProxy]],
    chain: ChainManager,
    min_cascade: int,
    keep_limit: int,
    keep_higher: bool = True,
    cap: int | None = None,
) -> list[tuple[NodeProxy, NodeProxy, int]]:
    scored: list[tuple[NodeProxy, NodeProxy, int]] = []
    highest_cascade = -1
    with tqdm(total=len(pairs), desc="Scoring cascade", unit="pair", delay=3) as bar:
        for loser, winner in pairs:
            cascade = min(
                chain.get_cascade_range(loser.filename, winner.filename, cap)
            )
            if cascade > highest_cascade:
                highest_cascade = cascade
            if cascade >= min_cascade:
                scored.append((loser, winner, cascade))
            bar.update(1)
    if not scored:
        print(f"No pairs met the minimum cascade threshold of {min_cascade}.")
        print(f"Highest cascade score found: {highest_cascade}")
    scored.sort(key=lambda row: row[2], reverse=keep_higher)
    return scored[:keep_limit]


def image_detail_lines(node: NodeProxy) -> list[str]:
    lines = [
        f"score {node.score:.3f}",
        f"position {node.position_score}",
        f"links {node.link_count}",
        f"better/worse {node.known_better_count}/{node.known_worse_count}",
    ]
    if node.is_top():
        lines.append("top")
    elif node.is_bottom():
        lines.append("bottom")
    return lines


def pair_titles(pairs: Sequence[tuple[NodeProxy, NodeProxy]]) -> list[str]:
    titles: list[str] = []
    for winner, loser in pairs:
        wrapped_winner = "\n".join(
            wrap(
                winner.filename, width=28, break_long_words=True, break_on_hyphens=False
            )
        )
        wrapped_loser = "\n".join(
            wrap(
                loser.filename, width=28, break_long_words=True, break_on_hyphens=False
            )
        )
        titles.append(
            "WINNER\n" + "\n".join([wrapped_winner, *image_detail_lines(winner)])
        )
        titles.append("LOSER\n" + "\n".join([wrapped_loser, *image_detail_lines(loser)]))
    return titles


def add_pairs(
    pairs: Sequence[tuple[NodeProxy, NodeProxy]],
    preview: bool,
    graph: CrystalGraphPort,
) -> int:
    timestamp = datetime.now(timezone.utc).isoformat()
    added = 0
    with tqdm(
        total=len(pairs), desc="Processing comparisons", unit="pair", delay=3
    ) as bar:
        for winner, loser in pairs:
            if preview:
                bar.update(1)
                continue
            identifier = graph.add_link(
                filename_a=loser.filename,
                filename_b=winner.filename,
                winner=winner.filename,
                timestamp=timestamp,
            )
            if identifier:
                added += 1
            bar.update(1)
    return added if not preview else 0
