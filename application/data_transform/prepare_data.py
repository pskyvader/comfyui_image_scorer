from __future__ import annotations

import os
from typing import Any, Iterator

from ...core.observability.logger import get_logger, ModuleLogger
from ...core.filesystem.paths import (
    vectors_file,
    scores_file,
    comparisons_file,
    text_data_file,
    vectors_dir,
    image_root,
)
from ...core.io.serialization import (
    write_single_jsonl,
    discover_files,
    collect_valid_files,
)
from ...core.configuration.settings import config
from ...domain.analysis.image_analysis import ImageAnalysis
from ...domain.analysis.trueskill import (
    replay_ratings,
    public_score_from_rating,
)
from ...domain.ports.loading import BatchSizerFactory, MapsProvider, ModelLoader
from ...domain.ports.cache import CacheProvider
from ...domain.ports.ml_providers import MediaPipePort
from ...domain.vectors.helpers import get_value_from_entry
from ...application.services.vector_list import VectorList

logger: ModuleLogger = get_logger(__name__)


def register_map_values(
    processed_data: list[tuple[str, dict[str, object], str, str]],
    maps_provider: MapsProvider,
) -> None:
    map_configs = [
        v for v in config["vector"]["vectors"] if v["type"] in ("map", "person_map")
    ]
    if not map_configs:
        return
    for _path, entry, _cat, _extra in processed_data:
        for v in map_configs:
            name = v["name"]
            alias = v.get("alias")
            value = get_value_from_entry(entry, name, alias)
            if value is None:
                continue
            maps_provider.register_value(name, value)


def build_split_files(
    limit: int,
    model_loader: ModelLoader,
    batch_sizer_factory: BatchSizerFactory,
    maps_provider: MapsProvider,
    cache: CacheProvider,
    mediapipe: MediaPipePort,
) -> dict[str, int]:
    logger.info("Starting image processing...")

    if not os.path.isdir(image_root):
        raise FileNotFoundError(
            f"Configured image_root does not exist or is not a directory: {image_root}"
        )
    batch_size = config["prepare"]["batch_size"]
    max_workers = config["prepare"]["max_workers"]

    logger.debug("loading already-processed ids from split files...")
    split_ids = VectorList(
        [],
        read_only=False,
        model_loader=model_loader,
        batch_sizer_factory=batch_sizer_factory,
        maps_provider=maps_provider,
        cache=cache,
    )
    processed_files: set[str] | None = None
    for c in split_ids.sorted_vectors.values():
        ids: set[str] = set(c["vector"].vector_list.keys())
        if ids:
            processed_files = ids if processed_files is None else processed_files & ids
        else:
            logger.info(
                f"No ids found in {c['name']}, setting processed files to empty"
            )
            processed_files = None
            break
    processed_files = processed_files or set()
    logger.info(f"processed files:{len(processed_files)}")

    files: Iterator[tuple[str, str]] = discover_files(image_root)

    if processed_files:
        files = (f for f in files if os.path.basename(f[0]) not in processed_files)

    # The collector applies the limit: capping the file stream here would
    # under-deliver whenever one of the first `limit` files fails validation,
    # and the collector also cancels the work it does not need.
    collected_data = collect_valid_files(
        files,
        max_workers=max_workers,
        scored_only=True,
        limit=limit,
    )

    if len(collected_data) == 0:
        logger.info("No new valid files found. Exiting.")
        result = {"total": len(processed_files), "new": 0}

        return result

    logger.info("analyzing images ...")
    image_analysis = ImageAnalysis(
        collected_data,
        model_loader=model_loader,
        batch_sizer_factory=batch_sizer_factory,
        cache=cache,
        mediapipe=mediapipe,
    )
    processed_data = image_analysis.analyze_images_from_paths(batch_size, max_workers)
    register_map_values(processed_data, maps_provider)
    logger.info(f"processed data:{len(processed_data)}. Creating vector list object...")
    vectors_list_parser = VectorList(
        processed_data,
        read_only=False,
        model_loader=model_loader,
        batch_sizer_factory=batch_sizer_factory,
        maps_provider=maps_provider,
        cache=cache,
    )

    vectors_list_parser.create_vectors()
    vectors_list_parser.export_split_files()

    summary = {
        "total": len(processed_files) + len(processed_data),
        "new": len(processed_data),
    }

    logger.info("=== DONE ===")
    logger.info(f"Total: {summary['total']} ({summary['new']} new)")

    return summary


def build_full_files(
    model_loader: ModelLoader,
    batch_sizer_factory: BatchSizerFactory,
    maps_provider: MapsProvider,
    cache: CacheProvider,
) -> dict[str, Any]:
    os.makedirs(vectors_dir, exist_ok=True)

    vector_list = VectorList(
        [],
        read_only=False,
        model_loader=model_loader,
        batch_sizer_factory=batch_sizer_factory,
        maps_provider=maps_provider,
        cache=cache,
    )

    if not vector_list.unique_ids:
        logger.info("No split data found, skipping full file build.")
        return {"vectors": 0, "text_data": 0}

    vector_list.filter_missing_vectors()
    if not vector_list.unique_ids:
        logger.warning(
            "No ids have vectors for every configured category, so the full "
            "vector files will not be recreated. Build over every image, or "
            "clear the stale split/image data, to regenerate them."
        )
        return {"vectors": 0, "text_data": 0}

    vector_list.join_vectors()
    vector_list.join_text_data()
    vector_list.update_lists()

    write_single_jsonl(vectors_file, vector_list.vectors_list)
    write_single_jsonl(text_data_file, vector_list.text_list)

    return {
        "vectors": len(vector_list.vectors_list),
        "text_data": len(vector_list.text_list),
    }


def run_rebuild_scores_only(graph: Any) -> dict[str, Any]:
    graph.rebuild_from_database()
    rows = [link.data for link in graph.get_all_links()]

    comparisons = [
        {
            "id": comp["id"],
            "filename_a": comp["filename_a"],
            "filename_b": comp["filename_b"],
            "winner": comp["winner"],
            "timestamp": comp["timestamp"],
        }
        for comp in rows
    ]
    write_single_jsonl(comparisons_file, comparisons)

    replayed = replay_ratings(rows, order="default")

    # Removed `mode`: it selected the score form written to scores.jsonl. Only
    # "public" was reachable from CLI; the trueskill branch would have used
    # trueskill_score_from_rating. "position" was not offered because
    # NodeProxy.position_score is a chain-rank signal.
    scores = [
        {fid: public_score_from_rating(rating)}
        for fid, (rating, _count) in replayed.items()
    ]
    write_single_jsonl(scores_file, scores)

    return {"scores": len(scores)}
