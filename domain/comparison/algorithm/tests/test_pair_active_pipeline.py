"""Candidate-boundary coverage for active pair phases."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import cast

import numpy as np
import numpy.typing as npt

from comfyui_image_scorer.domain.comparison.algorithm.pair_active import (
    phase_fallback,
)
from comfyui_image_scorer.domain.comparison.algorithm.history_collapse import (
    canonicalize_pair,
)
from comfyui_image_scorer.domain.graph.node_proxy import NodeProxy
from comfyui_image_scorer.domain.ports.graph import CrystalGraphPort


@dataclass
class _Node:
    filename: str
    link_count: int


def _nodes(*nodes: tuple[str, int]) -> list[NodeProxy]:
    return [cast("NodeProxy", _Node(name, link_count)) for name, link_count in nodes]


class _Graph:
    def are_in_same_path(self, _a: str, _b: str) -> bool:
        return False

    def get_node_count(self) -> int:
        return 10

    def reachable_pair_mask(
        self, _pairs: Sequence[tuple[str, str]]
    ) -> npt.NDArray[np.bool_]:
        return np.zeros(len(_pairs), dtype=bool)

    def get_cascade_range(
        self, _first: str, _second: str, _cap: int | None = None
    ) -> tuple[int, int]:
        return 0, 0


def test_fallback_returns_only_candidate_nodes_and_skips_existing_pairs() -> None:
    candidates = _nodes(("anchor", 1), ("first", 2), ("next", 3))

    result = phase_fallback(
        candidates,
        {canonicalize_pair("anchor", "first")},
        cast("CrystalGraphPort", _Graph()),
    )

    assert result is not None
    assert result == (candidates[0], candidates[2])
    assert all(any(node is candidate for candidate in candidates) for node in result)
