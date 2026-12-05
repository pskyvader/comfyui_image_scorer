"""Cycle cutting under the positive-gap filter and its override."""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass
from typing import cast

import pytest

from comfyui_image_scorer.domain.comparison.algorithm.loop_detection import (
    CutGraph,
    run_cut_pass,
)
from comfyui_image_scorer.domain.graph.link_proxy import LinkProxy

_LOGGER_NAME = "comfyui_image_scorer.domain.comparison.algorithm.loop_detection"


@dataclass(frozen=True)
class _Link:
    id: int
    winner: str
    loser: str
    timestamp: str


def _cycle_graph() -> CutGraph:
    names = ("a.png", "b.png", "c.png")
    edges = ((names[0], names[1]), (names[1], names[2]), (names[2], names[0]))
    edge_to_comp: dict[tuple[str, str], LinkProxy] = {}
    successors: defaultdict[str, list[str]] = defaultdict(list)
    for index, (winner, loser) in enumerate(edges):
        link = cast(LinkProxy, _Link(index, winner, loser, ""))
        edge_to_comp[(winner, loser)] = link
        successors[winner].append(loser)
    return CutGraph(
        all_filenames=set(names),
        edge_to_comp=edge_to_comp,
        successors=successors,
        cyclic_sccs=[(1, list(names))],
        cyclic_members=set(names),
    )


def test_tied_cycle_is_left_uncut_by_default(
    caplog: pytest.LogCaptureFixture,
) -> None:
    graph = _cycle_graph()
    scores = {name: 0.0 for name in graph.all_filenames}
    sigmas = {name: 1.0 for name in graph.all_filenames}
    with caplog.at_level(logging.ERROR, logger=_LOGGER_NAME):
        result = run_cut_pass(
            graph, scores, sigmas, "sigma", prune=False, lower_bound=False, seed=0
        )
    assert result.entries == []
    assert result.complete is False
    assert result.scc_stats[0].clean is False
    assert "allow_non_positive_gap=True" in caplog.text


def test_tied_cycle_is_cut_when_non_positive_gaps_allowed() -> None:
    graph = _cycle_graph()
    scores = {name: 0.0 for name in graph.all_filenames}
    sigmas = {"a.png": 1.0, "b.png": 2.0, "c.png": 3.0}
    result = run_cut_pass(
        graph,
        scores,
        sigmas,
        "sigma",
        prune=False,
        lower_bound=False,
        seed=0,
        allow_non_positive_gap=True,
    )
    assert [entry.canon for entry in result.entries] == [("b.png", "c.png")]
    assert result.complete is True
    assert result.scc_stats[0].clean is True


def test_positive_gap_cut_is_unchanged_when_override_off() -> None:
    graph = _cycle_graph()
    scores = {"a.png": 0.0, "b.png": 1.0, "c.png": 0.0}
    sigmas = {name: 1.0 for name in graph.all_filenames}
    result = run_cut_pass(
        graph, scores, sigmas, "sigma", prune=False, lower_bound=False, seed=0
    )
    assert [entry.canon for entry in result.entries] == [("a.png", "b.png")]
    assert result.complete is True
