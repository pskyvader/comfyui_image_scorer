from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from tqdm import tqdm

from comfyui_image_scorer.core.filesystem.operations import DeletionMode, delete_file
from comfyui_image_scorer.infrastructure.persistence.path_handler import (
    compute_path_from_filename,
)


class RankedNode(Protocol):
    @property
    def id(self) -> str: ...

    @property
    def score(self) -> float: ...

    @property
    def link_count(self) -> int: ...


def select_nodes_by_link_count(
    nodes: Sequence[RankedNode], threshold: int, limit: int | None = None
) -> list[RankedNode]:
    selected = sorted(
        (node for node in nodes if node.link_count > threshold),
        key=lambda node: node.link_count,
        reverse=True,
    )
    return selected if limit is None else selected[:limit]


def companion_json_paths(nodes: Sequence[RankedNode]) -> list[tuple[int, Path]]:
    return [
        (
            node.link_count,
            compute_path_from_filename(node.id, node.score).with_suffix(".json"),
        )
        for node in nodes
    ]


def delete_json_files(files: Sequence[tuple[int, Path]], dry_run: bool) -> None:
    with tqdm(
        total=len(files), desc="Deleting companion files", unit="file", delay=3
    ) as bar:
        for comparison_count, json_path in files:
            if dry_run:
                print(f"Would delete ({comparison_count} comparisons): {json_path}")
            else:
                delete_file(json_path, mode=DeletionMode.TRASH)
                print(f"Deleted ({comparison_count} comparisons): {json_path}")
            bar.update(1)
