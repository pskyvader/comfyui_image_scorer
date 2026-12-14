"""Filesystem-boundary behavior of the ranked-image pairing processor."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import NamedTuple, cast

from comfyui_image_scorer.application.services.graph_service import CrystalGraph
from comfyui_image_scorer.application.services.pairing_processor import PairingProcessor
from comfyui_image_scorer.core.io.serialization import clean_json_metadata
from comfyui_image_scorer.domain.analysis.trueskill import (
    INITIAL_MEAN,
    INITIAL_UNCERTAINTY,
)
from comfyui_image_scorer.domain.ports.files import FilePort
from comfyui_image_scorer.domain.ports.repository import (
    ComparisonRepository,
    ComparisonRow,
    ImageRepository,
    ImageRow,
    ImageRowForInsert,
    ParameterLink,
    ParameterRepository,
    ParameterRow,
    RatingStateUpdate,
)


class TempFilePort:
    """FilePort rooted in a temporary directory that records delegated calls."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.calls: list[str] = []
        self.sync_calls: list[tuple[str, float, float, float, int]] = []

    def ranked_root(self) -> Path:
        return self.root

    def compute_path(self, filename: str, score: float) -> Path:
        self.calls.append("compute_path")
        return self.root / f"scored_{score:.1f}" / filename

    def sync_metadata(
        self,
        filename: str,
        score: float,
        rating_mu: float,
        rating_sigma: float,
        comparison_count: int,
        filename_to_path: dict[str, Path],
        filename_to_comparisons: dict[str, list[ComparisonRow]],
        filename_to_image_data: dict[str, ImageRow],
        filename_to_entry: dict[str, dict[str, object]],
    ) -> bool:
        del (
            filename_to_path,
            filename_to_comparisons,
            filename_to_image_data,
            filename_to_entry,
        )
        self.calls.append("sync_metadata")
        self.sync_calls.append(
            (filename, score, rating_mu, rating_sigma, comparison_count)
        )
        return True

    def pop_sync_counters(self) -> tuple[int, int]:
        self.calls.append("pop_sync_counters")
        return (0, 0)

    def clear_folder_cache(self) -> None:
        self.calls.append("clear_folder_cache")

    def prewarm_folder_cache(self, path: Path) -> None:
        del path
        self.calls.append("prewarm_folder_cache")

    def deduplicate_scored(self, root: Path) -> int:
        del root
        self.calls.append("deduplicate_scored")
        return 0

    def cleanup_orphans(self, root: Path) -> int:
        del root
        self.calls.append("cleanup_orphans")
        return 0


class MemoryImageRepository:
    """In-memory ImageRepository so graph reloads see what the rebuild wrote."""

    def __init__(self) -> None:
        self.rows: dict[str, ImageRow] = {}
        self.tag_updates: list[tuple[str, str]] = []

    def find_node(self, filename: str) -> ImageRow | None:
        return self.rows.get(filename)

    def list_nodes(self) -> list[ImageRow]:
        return list(self.rows.values())

    def get_image_count(self) -> int:
        return len(self.rows)

    def add_image(
        self,
        filename: str,
        score: float,
        comparison_count: int,
        prompt_tags: str | None,
        rating_mu: float,
        rating_sigma: float,
        added_at: float,
    ) -> bool:
        self.rows[filename] = ImageRow(
            filename=filename,
            score=score,
            rating_mu=rating_mu,
            rating_sigma=rating_sigma,
            comparison_count=comparison_count,
            last_compared_at=None,
            ranking_generation=0,
            prompt_tags=prompt_tags,
            added_at=added_at,
        )
        return True

    def add_images_bulk(self, rows: list[ImageRowForInsert]) -> int:
        for row in rows:
            self.add_image(
                filename=row["filename"],
                score=row["score"],
                comparison_count=row["comparison_count"],
                prompt_tags=row["prompt_tags"],
                rating_mu=row["rating_mu"],
                rating_sigma=row["rating_sigma"],
                added_at=row["added_at"],
            )
        return len(rows)

    def update_image_rating_states_bulk(
        self, rows: list[RatingStateUpdate]
    ) -> int:
        for filename, score, rating_mu, rating_sigma, comparison_count in rows:
            self.update_image_rating_state(
                filename=filename,
                score=score,
                rating_mu=rating_mu,
                rating_sigma=rating_sigma,
                comparison_count=comparison_count,
                touch_timestamp=False,
            )
        return len(rows)

    def update_image_rating_state(
        self,
        filename: str,
        score: float,
        rating_mu: float,
        rating_sigma: float,
        comparison_count: int,
        touch_timestamp: bool,
    ) -> bool:
        row = self.rows[filename]
        row["score"] = score
        row["rating_mu"] = rating_mu
        row["rating_sigma"] = rating_sigma
        row["comparison_count"] = comparison_count
        if touch_timestamp:
            row["last_compared_at"] = "2026-01-01T00:00:00+00:00"
        return True

    def update_image_tags(self, filename: str, prompt_tags: str) -> bool:
        self.tag_updates.append((filename, prompt_tags))
        row = self.rows.get(filename)
        if row is not None:
            row["prompt_tags"] = prompt_tags
        return True

    def clear_all_images(self) -> int:
        count = len(self.rows)
        self.rows.clear()
        return count

    def reset_all_image_ratings(self, score: float) -> bool:
        for row in self.rows.values():
            row["score"] = score
            row["rating_mu"] = INITIAL_MEAN
            row["rating_sigma"] = INITIAL_UNCERTAINTY
            row["comparison_count"] = 0
        return True


class MemoryComparisonRepository:
    """In-memory ComparisonRepository that assigns stable incrementing ids."""

    def __init__(self) -> None:
        self.rows: list[ComparisonRow] = []
        self._next_id = 1

    def add_comparison(
        self,
        filename_a: str,
        filename_b: str,
        winner: str,
        timestamp: str | None,
    ) -> int:
        link_id = self._next_id
        self._next_id += 1
        row: ComparisonRow = {
            "id": link_id,
            "filename_a": filename_a,
            "filename_b": filename_b,
            "winner": winner,
        }
        if timestamp is not None:
            row["timestamp"] = timestamp
        self.rows.append(row)
        return link_id

    def add_comparisons_bulk(self, rows: list[ComparisonRow]) -> list[int]:
        return [
            self.add_comparison(
                filename_a=str(row["filename_a"]),
                filename_b=str(row["filename_b"]),
                winner=str(row["winner"]),
                timestamp=str(row.get("timestamp") or "") or None,
            )
            for row in rows
        ]

    def comparison_exists_for_pair(self, filename_a: str, filename_b: str) -> bool:
        pair = {filename_a, filename_b}
        return any({row["filename_a"], row["filename_b"]} == pair for row in self.rows)

    def list_links(self) -> list[ComparisonRow]:
        return list(self.rows)

    def get_total_comparisons(self) -> int:
        return len(self.rows)

    def clean_comparisons(self) -> dict[str, int]:
        return {
            "missing_nodes_removed": 0,
            "self_links_removed": 0,
            "same_direction_duplicates_removed": 0,
            "contradictions_removed": 0,
            "kept": len(self.rows),
        }

    def clear_all_comparisons(self) -> int:
        count = len(self.rows)
        self.rows.clear()
        self._next_id = 1
        return count


class MemoryParameterRepository:
    """In-memory ParameterRepository recording what the rebuild indexed."""

    def __init__(self) -> None:
        self.links: dict[str, list[ParameterLink]] = {}
        self.rows: dict[tuple[str, str], ParameterRow] = {}
        self._next_id = 1

    def set_image_parameters(
        self, filename: str, parameters: list[ParameterLink]
    ) -> bool:
        self.links[filename] = list(parameters)
        for name, kind, _weight in parameters:
            key = (name, kind)
            if key not in self.rows:
                self.rows[key] = {"id": self._next_id, "name": name, "type": kind}
                self._next_id += 1
        return True

    def list_image_parameters(self, filename: str) -> list[ParameterLink]:
        return list(self.links.get(filename, []))

    def list_parameters(self, parameter_type: str | None = None, prefix: str = "") -> list[ParameterRow]:
        return [
            row
            for (name, kind), row in self.rows.items()
            if (parameter_type is None or kind == parameter_type)
            and name.startswith(prefix)
        ]

    def find_images_for_parameter(
        self, name: str, parameter_type: str, min_weight: float, max_weight: float
    ) -> set[str]:
        return {
            filename
            for filename, links in self.links.items()
            for link_name, kind, weight in links
            if link_name == name
            and kind == parameter_type
            and min_weight <= weight <= max_weight
        }


class _RebuildHarness(NamedTuple):
    pairing_processor: PairingProcessor
    graph: CrystalGraph
    port: TempFilePort
    images: MemoryImageRepository
    comparisons: MemoryComparisonRepository
    parameters: MemoryParameterRepository


def _pairing_processor(root: Path) -> tuple[PairingProcessor, TempFilePort]:
    port = TempFilePort(root)
    graph = CrystalGraph(parameter_repo=MemoryParameterRepository())
    pairing_processor = PairingProcessor(max_workers=1, graph=graph, path_ops=port)
    return pairing_processor, port


def _harness(root: Path) -> _RebuildHarness:
    port = TempFilePort(root)
    images = MemoryImageRepository()
    comparisons = MemoryComparisonRepository()
    parameters = MemoryParameterRepository()
    graph = CrystalGraph(
        image_repo=cast(ImageRepository, images),
        comparison_repo=cast(ComparisonRepository, comparisons),
        parameter_repo=cast(ParameterRepository, parameters),
    )
    pairing_processor = PairingProcessor(max_workers=1, graph=graph, path_ops=port)
    return _RebuildHarness(
        pairing_processor, graph, port, images, comparisons, parameters
    )


def _write_ranked(tier: Path, filename: str, payload: dict[str, object]) -> Path:
    tier.mkdir(parents=True, exist_ok=True)
    _touch(tier / filename)
    meta = tier / (Path(filename).stem + ".json")
    meta.write_text(json.dumps(payload), encoding="utf-8")
    return meta


def _touch(path: Path, payload: bytes = b"image") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def test_get_fast_total_count_owns_source_scan(tmp_path: Path) -> None:
    """Image discovery stays in the application layer, not on the port."""
    source = tmp_path / "incoming"
    _touch(source / "a.png")
    _touch(source / "nested" / "b.jpg")

    pairing_processor, port = _pairing_processor(tmp_path)

    assert pairing_processor.get_fast_total_count(str(source)) == 2
    assert port.calls == []


def test_reorganize_folder_structure_moves_loose_files(tmp_path: Path) -> None:
    """Tier scanning is owned; the resulting moves use core filesystem operations."""
    loose = tmp_path / "scored_0.5" / "loose.png"
    _touch(loose)
    (tmp_path / "scored_0.5" / "scored_0.55").mkdir(parents=True)
    loose.with_suffix(".json").write_text(
        json.dumps({"score": 0.7, "prompt_tags": "tag"}), encoding="utf-8"
    )

    pairing_processor, port = _pairing_processor(tmp_path)
    pairing_processor.reorganize_folder_structure()

    assert (tmp_path / "scored_0.7" / "loose.png").is_file()
    assert (tmp_path / "scored_0.7" / "loose.json").is_file()
    assert not loose.exists()
    assert "compute_path" in port.calls
    assert "move_file" not in port.calls


def test_process_image_file_uses_core_file_operations(tmp_path: Path) -> None:
    """Reads, writes, and moves of one candidate image use core file operations."""
    image = tmp_path / "incoming" / "shot.png"
    _touch(image)
    image.with_suffix(".json").write_text(
        json.dumps({"prompt_tags": "tag", "score": 0.4}), encoding="utf-8"
    )

    pairing_processor, port = _pairing_processor(tmp_path)
    success, message, *_rest = pairing_processor.process_image_file(image)

    assert success, message
    assert (tmp_path / "scored_0.5" / "shot.png").is_file()
    assert (tmp_path / "scored_0.5" / "shot.json").is_file()
    assert "compute_path" in port.calls


def test_duplicate_candidate_is_deleted_permanently(tmp_path: Path) -> None:
    """Deletion of a duplicate candidate uses permanent core deletion."""
    existing = tmp_path / "scored_0.5" / "dup.png"
    _touch(existing, b"same-size")
    incoming = tmp_path / "incoming" / "dup.png"
    _touch(incoming, b"same-size")
    incoming.with_suffix(".json").write_text(
        json.dumps({"prompt_tags": "tag", "score": 0.5}), encoding="utf-8"
    )

    pairing_processor, _port = _pairing_processor(tmp_path)
    success, message, *_rest = pairing_processor.process_image_file(incoming)

    assert success, message
    assert not incoming.exists()


def test_port_still_satisfies_the_protocol(tmp_path: Path) -> None:
    _port: FilePort = TempFilePort(tmp_path)
    assert _port.ranked_root() == tmp_path


def test_rebuild_database_from_ranked_rebuilds_every_ranked_image(
    tmp_path: Path,
) -> None:
    """Each ranked image+JSON pair becomes an image node at the default rating."""
    _write_ranked(tmp_path / "scored_0.5", "a.png", {"positive_prompt": "tag-a"})
    _write_ranked(tmp_path / "scored_0.6", "b.png", {"positive_prompt": "tag-b"})
    _write_ranked(tmp_path / "scored_0.6", "c.png", {"positive_prompt": "tag-c"})

    harness = _harness(tmp_path)
    harness.pairing_processor.rebuild_database_from_ranked()

    assert harness.graph.get_node_count() == 3
    rows = {row["filename"]: row for row in harness.images.list_nodes()}
    assert set(rows) == {"a.png", "b.png", "c.png"}
    for name, row in rows.items():
        assert row["score"] == harness.pairing_processor.default_score
        assert row["rating_mu"] == INITIAL_MEAN
        assert row["rating_sigma"] == INITIAL_UNCERTAINTY
        assert row["comparison_count"] == 0
        assert row["prompt_tags"] == f"tag-{name[0]}"


def test_rebuild_database_from_ranked_replays_comparison_history(
    tmp_path: Path,
) -> None:
    """Self-links and unknown files never become links; the newest outcome wins."""
    tier = tmp_path / "scored_0.5"
    _write_ranked(
        tier,
        "a.png",
        {
            "positive_prompt": "tag-a",
            "comparison_history": [
                {"other": "b.png", "timestamp": "2026-01-01T01:00:00Z", "winner": True},
                {"other": "b.png", "timestamp": "2026-01-01T02:00:00Z", "winner": True},
                {"other": "a.png", "timestamp": "2026-01-01T02:30:00Z", "winner": True},
                {
                    "other": "ghost.png",
                    "timestamp": "2026-01-01T03:00:00Z",
                    "winner": True,
                },
            ],
        },
    )
    _write_ranked(
        tier,
        "b.png",
        {
            "positive_prompt": "tag-b",
            "comparison_history": [
                {"other": "a.png", "timestamp": "2026-01-01T04:00:00Z", "winner": True}
            ],
        },
    )
    _write_ranked(tier, "c.png", {"positive_prompt": "tag-c"})

    harness = _harness(tmp_path)
    harness.pairing_processor.rebuild_database_from_ranked()

    links = harness.comparisons.list_links()
    assert len(links) == 1
    assert links[0]["winner"] == "b.png"
    assert links[0].get("timestamp") == "2026-01-01T04:00:00Z"

    rows = {row["filename"]: row for row in harness.images.list_nodes()}
    assert rows["a.png"]["rating_mu"] < INITIAL_MEAN
    assert rows["b.png"]["rating_mu"] > INITIAL_MEAN
    assert rows["a.png"]["comparison_count"] == 1
    assert rows["b.png"]["comparison_count"] == 1
    assert rows["c.png"]["rating_mu"] == INITIAL_MEAN
    assert rows["c.png"]["comparison_count"] == 0


def test_rebuild_database_from_ranked_prompt_tags_match_cleaned_metadata(
    tmp_path: Path,
) -> None:
    """prompt_tags agrees with clean_json_metadata for both JSON shapes."""
    tier = tmp_path / "scored_0.5"
    flat: dict[str, object] = {"positive_prompt": "flat-tag", "steps": 20}
    wrapped: dict[str, object] = {
        "9f1c2e40-1111-2222-3333-444455556666": {
            "positive_prompt": "wrapped-tag",
            "steps": 20,
        }
    }
    _write_ranked(tier, "flat.png", flat)
    _write_ranked(tier, "wrapped.png", wrapped)

    harness = _harness(tmp_path)
    harness.pairing_processor.rebuild_database_from_ranked()

    default_score = harness.pairing_processor.default_score
    rows = {row["filename"]: row for row in harness.images.list_nodes()}
    for name, payload in (("flat.png", flat), ("wrapped.png", wrapped)):
        expected = clean_json_metadata(
            payload,
            default_score=default_score,
            filename=name,
            initial_mu=INITIAL_MEAN,
            initial_sigma=INITIAL_UNCERTAINTY,
        )["prompt_tags"]
        assert rows[name]["prompt_tags"] == expected
    assert rows["flat.png"]["prompt_tags"] == "flat-tag"
    assert rows["wrapped.png"]["prompt_tags"] == "wrapped-tag"
    assert harness.images.tag_updates == []


def test_rebuild_indexes_parameters_and_sync_does_not_change_them(
    tmp_path: Path,
) -> None:
    tier = tmp_path / "scored_0.5"
    _write_ranked(
        tier,
        "index.png",
        {
            "positive_prompt": "(person:1.2), forest",
            "model_name": "model1",
            "lora_name": ["loraA", "loraB"],
            "lora_strength": 0.8,
        },
    )

    harness = _harness(tmp_path)
    harness.pairing_processor.rebuild_database_from_ranked()

    links = harness.parameters.links["index.png"]
    assert ("person", "prompt", 1.2) in links
    assert ("forest", "prompt", 1.0) in links
    assert ("model1", "model", 1.0) in links
    assert ("loraA", "lora", 0.8) in links
    assert ("loraB", "lora", 0.8) in links

    harness.pairing_processor.sync_ranked_files_from_database()
    assert harness.parameters.links["index.png"] == links


def test_rebuild_indexes_custom_text_model_and_weighted_loras(
    tmp_path: Path,
) -> None:
    tier = tmp_path / "scored_0.5"
    _write_ranked(
        tier,
        "custom.png",
        {
            "custom_text": {
                "model": "modelX",
                "loras": [
                    {"name": "loraA", "weight": 0.8, "clip_weight": 0.7},
                    {"name": "loraB", "weight": 0.4},
                ],
                "lora": "loraA",
                "lora_weight": 0.8,
            },
            "positive_prompt": "(person:1.2), forest",
            "score": 0.5,
        },
    )

    harness = _harness(tmp_path)
    harness.pairing_processor.rebuild_database_from_ranked()

    links = harness.parameters.links["custom.png"]
    assert ("person", "prompt", 1.2) in links
    assert ("forest", "prompt", 1.0) in links
    assert ("modelX", "model", 1.0) in links
    assert ("loraA", "lora", 0.8) in links
    assert ("loraB", "lora", 0.4) in links
    assert sum(1 for _name, kind, _weight in links if kind == "lora") == 2


def test_common_properties_returns_shared_metadata_and_parameters(
    tmp_path: Path,
) -> None:
    tier = tmp_path / "scored_0.5"
    for filename, lora in (("a.png", "loraA"), ("b.png", "loraB")):
        _write_ranked(
            tier,
            filename,
            {
                "score": 0.5,
                "positive_prompt": "(person:1.2), forest",
                "custom_text": {
                    "model": "modelX",
                    "steps": 20,
                    "sampler": "euler",
                    "loras": [{"name": lora, "weight": 0.8}],
                },
            },
        )

    harness = _harness(tmp_path)
    harness.pairing_processor.rebuild_database_from_ranked()

    result = harness.pairing_processor.describe_common_properties(["a.png", "b.png"])

    parameters = cast(list[dict[str, object]], result["parameters"])
    metadata = cast(dict[str, object], result["metadata"])
    assert result["files"] == 2
    names = {(item["type"], item["name"]) for item in parameters}
    assert ("model", "modelX") in names
    assert ("prompt", "person") in names
    assert ("lora", "loraA") not in names
    assert metadata["steps"] == 20
    assert metadata["sampler"] == "euler"
    assert all(item["partial"] is False for item in parameters)


def test_common_properties_reports_partial_prompt_overlap(
    tmp_path: Path,
) -> None:
    tier = tmp_path / "scored_0.5"
    for filename, prompt in (
        ("a.png", "(woman in red dress:1.2), forest"),
        ("b.png", "(woman in red hat:1.1), forest"),
    ):
        _write_ranked(
            tier,
            filename,
            {
                "score": 0.5,
                "positive_prompt": prompt,
                "custom_text": {"model": "modelX", "steps": 20},
            },
        )

    harness = _harness(tmp_path)
    harness.pairing_processor.rebuild_database_from_ranked()

    result = harness.pairing_processor.describe_common_properties(["a.png", "b.png"])

    parameters = cast(list[dict[str, object]], result["parameters"])
    by_name = {(item["type"], item["name"]): item for item in parameters}
    partial = by_name[("prompt", "woman in red")]
    assert partial["partial"] is True
    assert partial["min_weight"] == 1.1
    assert partial["max_weight"] == 1.2
    assert by_name[("prompt", "forest")]["partial"] is False
    assert by_name[("model", "modelX")]["partial"] is False


def test_describe_image_properties_returns_parameters_and_metadata(
    tmp_path: Path,
) -> None:
    tier = tmp_path / "scored_0.5"
    _write_ranked(
        tier,
        "a.png",
        {
            "score": 0.5,
            "positive_prompt": "(person:1.2), forest",
            "custom_text": {
                "model": "modelX",
                "steps": 20,
                "sampler": "euler",
                "loras": [{"name": "loraA", "weight": 0.8}],
            },
        },
    )

    harness = _harness(tmp_path)
    harness.pairing_processor.rebuild_database_from_ranked()

    result = harness.pairing_processor.describe_image_properties("a.png")

    parameters = cast(list[dict[str, object]], result["parameters"])
    links = {
        (item["type"], item["name"]): (item["min_weight"], item["max_weight"], item["partial"])
        for item in parameters
    }
    assert links[("prompt", "person")] == (1.2, 1.2, False)
    assert links[("model", "modelX")] == (1.0, 1.0, False)
    assert links[("lora", "loraA")] == (0.8, 0.8, False)
    metadata = cast(dict[str, object], result["metadata"])
    assert metadata["steps"] == 20
    assert metadata["sampler"] == "euler"


def test_rebuild_database_from_ranked_is_deterministic(tmp_path: Path) -> None:
    """Rebuilding identical files yields identical ratings regardless of RNG state."""
    tier = tmp_path / "scored_0.5"
    _write_ranked(
        tier,
        "a.png",
        {
            "positive_prompt": "tag-a",
            "comparison_history": [
                {"other": "b.png", "timestamp": "2026-01-01T01:00:00Z", "winner": True},
                {"other": "d.png", "timestamp": "2026-01-01T04:00:00Z", "winner": True},
            ],
        },
    )
    _write_ranked(
        tier,
        "b.png",
        {
            "positive_prompt": "tag-b",
            "comparison_history": [
                {"other": "c.png", "timestamp": "2026-01-01T02:00:00Z", "winner": True},
                {"other": "d.png", "timestamp": "2026-01-01T05:00:00Z", "winner": True},
            ],
        },
    )
    _write_ranked(
        tier,
        "c.png",
        {
            "positive_prompt": "tag-c",
            "comparison_history": [
                {"other": "d.png", "timestamp": "2026-01-01T03:00:00Z", "winner": True}
            ],
        },
    )
    _write_ranked(tier, "d.png", {"positive_prompt": "tag-d"})

    def ratings_for_seed(seed: int) -> dict[str, tuple[float, float]]:
        random.seed(seed)
        harness = _harness(tmp_path)
        harness.pairing_processor.rebuild_database_from_ranked()
        return {
            row["filename"]: (row["rating_mu"], row["rating_sigma"])
            for row in harness.images.list_nodes()
        }

    first = ratings_for_seed(1)
    second = ratings_for_seed(1)
    third = ratings_for_seed(999)
    # Distinguishes the two ways determinism can break: the JSON round trip
    # feeding different input back in, versus a shuffled replay order.
    assert first == second, "round-trip on disk changed the result"
    assert first == third, "result depends on RNG state"
    assert first["d.png"][0] < INITIAL_MEAN
    assert first["a.png"][0] > INITIAL_MEAN


def test_rebuild_database_from_ranked_syncs_json_to_disk(tmp_path: Path) -> None:
    """Every ranked image is handed to the port with its post-rebuild state."""
    tier = tmp_path / "scored_0.5"
    _write_ranked(tier, "a.png", {"positive_prompt": "tag-a"})
    _write_ranked(tier, "b.png", {"positive_prompt": "tag-b"})

    harness = _harness(tmp_path)
    harness.pairing_processor.rebuild_database_from_ranked()

    synced = {entry[0]: entry for entry in harness.port.sync_calls}
    assert set(synced) == {"a.png", "b.png"}
    for name, entry in synced.items():
        filename, score, rating_mu, rating_sigma, comparison_count = entry
        row = harness.images.rows[name]
        assert filename == name
        assert score == row["score"]
        assert rating_mu == row["rating_mu"]
        assert rating_sigma == row["rating_sigma"]
        assert comparison_count == row["comparison_count"]


def test_sync_ranked_files_from_database_writes_current_database_state(
    tmp_path: Path,
) -> None:
    """Database-only sync writes current rows, including metadata without a score."""
    tier = tmp_path / "scored_0.5"
    _write_ranked(tier, "a.png", {"positive_prompt": "tag-a"})

    harness = _harness(tmp_path)
    harness.pairing_processor.rebuild_database_from_ranked()
    harness.port.sync_calls.clear()
    harness.port.calls.clear()

    row = harness.images.rows["a.png"]
    row["score"] = 0.9
    row["rating_mu"] = 30.0
    row["rating_sigma"] = 4.0
    row["comparison_count"] = 7
    harness.graph.rebuild_from_database()

    harness.pairing_processor.sync_ranked_files_from_database()

    assert harness.port.sync_calls == [("a.png", 0.9, 30.0, 4.0, 7)]
    assert "deduplicate_scored" not in harness.port.calls
    assert "cleanup_orphans" not in harness.port.calls


def test_sync_ranked_files_from_database_keeps_database_images_missing_files(
    tmp_path: Path,
) -> None:
    """A database image with no companion JSON is still handed to the port."""
    tier = tmp_path / "scored_0.5"
    _write_ranked(tier, "a.png", {"positive_prompt": "tag-a"})

    harness = _harness(tmp_path)
    harness.pairing_processor.rebuild_database_from_ranked()
    harness.port.sync_calls.clear()

    harness.images.rows["ghost.png"] = ImageRow(
        filename="ghost.png",
        score=0.4,
        rating_mu=INITIAL_MEAN,
        rating_sigma=INITIAL_UNCERTAINTY,
        comparison_count=0,
        last_compared_at=None,
        ranking_generation=0,
        prompt_tags=None,
    )
    harness.graph.rebuild_from_database()

    harness.pairing_processor.sync_ranked_files_from_database()

    assert {entry[0] for entry in harness.port.sync_calls} == {"a.png", "ghost.png"}
