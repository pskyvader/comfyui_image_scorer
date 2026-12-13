"""Tests for extracted pair-phase selection rules."""

from __future__ import annotations

import ast
from collections import deque
from collections.abc import Sequence
import inspect
from dataclasses import dataclass
from threading import Lock
from typing import cast

import numpy as np
import numpy.typing as npt
import pytest

from comfyui_image_scorer.domain.comparison.algorithm import (
    pair_active,
    pair_candidates,
    pair_opponents,
    pair_pipeline,
)
from comfyui_image_scorer.domain.comparison.algorithm.history_collapse import (
    canonicalize_pair,
)
from comfyui_image_scorer.domain.graph.node_proxy import NodeProxy
from comfyui_image_scorer.domain.ports.comparison import PairingProcessorPort
from comfyui_image_scorer.domain.ports.graph import CrystalGraphPort


@dataclass(eq=False)
class _Node:
    filename: str
    link_count: int
    trueskill_score: float = 0.5
    sigma_uncertainty: float = 10.0
    score: float = 0.5
    position: int = 50
    chain: _Chain | None = None
    known_better_count: int = 0
    known_worse_count: int = 0

    @property
    def mu_skill(self) -> float:
        return self.score

    @property
    def position_score(self) -> int:
        return self.position

    def get_links(
        self, worse_than: bool = False, better_than: bool = False
    ) -> list[_Node]:
        return [self] if worse_than or better_than else []

    def get_chain(self) -> list[_Chain]:
        return [self.chain] if self.chain is not None else []

    def is_bottom(self) -> bool:
        return True

    def is_top(self) -> bool:
        return True


@dataclass(eq=False)
class _CountNode:
    filename: str
    wins: int = 0
    losses: int = 0
    trueskill_score: float = 0.5
    sigma_uncertainty: float = 10.0
    link_count: int = 0

    @property
    def position_score(self) -> int:
        return 50

    def get_links(
        self, worse_than: bool = False, better_than: bool = False
    ) -> list[_CountNode]:
        if worse_than:
            return [self] * self.wins
        if better_than:
            return [self] * self.losses
        return [self] * (self.wins + self.losses)


@dataclass
class _Chain:
    nodes: list[NodeProxy]
    id: int = 0

    @property
    def first(self) -> NodeProxy | None:
        return self.nodes[0] if self.nodes else None

    @property
    def last(self) -> NodeProxy | None:
        return self.nodes[-1] if self.nodes else None

    @property
    def main_nodes(self) -> list[NodeProxy]:
        return self.nodes

    @property
    def main_length(self) -> int:
        return len(self.nodes)

    def main_node_at(self, position: int) -> NodeProxy | None:
        if 0 <= position < len(self.nodes):
            return self.nodes[position]
        return None

    def get_position(self, node: NodeProxy) -> int | None:
        if node in self.nodes:
            return self.nodes.index(node)
        return None


class _Graph:
    def __init__(
        self,
        chains: list[_Chain],
        node_count: int | None = None,
        capped_better: dict[str, int] | None = None,
        capped_worse: dict[str, int] | None = None,
    ) -> None:
        self.chains = chains
        self._node_count = (
            node_count
            if node_count is not None
            else len({node.filename for chain in chains for node in chain.nodes})
        )
        self._capped_better = capped_better
        self._capped_worse = capped_worse

    def get_node_count(self) -> int:
        return self._node_count

    def get_all_chains(
        self, min_length: int = 0, sort_order: str = "asc"
    ) -> list[_Chain]:
        chains = [
            chain for chain in self.chains if len(chain.nodes) >= min_length
        ]
        return sorted(
            chains,
            key=lambda chain: len(chain.nodes),
            reverse=sort_order == "desc",
        )

    def are_in_same_path(self, filename_a: str, filename_b: str) -> bool:
        return filename_a == filename_b

    def reachable_pair_mask(
        self, pairs: Sequence[tuple[str, str]]
    ) -> npt.NDArray[np.bool_]:
        return np.array(
            [self.are_in_same_path(a, b) for a, b in pairs], dtype=bool
        )

    def get_cascade_range(
        self, _first: str, _second: str, _cap: int | None = None
    ) -> tuple[int, int]:
        return 0, 0

    def get_capped_known_counts(
        self, _cap: int
    ) -> tuple[dict[str, int], dict[str, int]]:
        if self._capped_better is not None and self._capped_worse is not None:
            return dict(self._capped_better), dict(self._capped_worse)
        better: dict[str, int] = {}
        worse: dict[str, int] = {}
        for chain in self.chains:
            for node in chain.nodes:
                better[node.filename] = node.known_better_count
                worse[node.filename] = node.known_worse_count
        return better, worse

    def get_node(self, filename: str) -> NodeProxy | None:
        return next(
            (
                node
                for chain in self.chains
                for node in chain.nodes
                if node.filename == filename
            ),
            None,
        )


class _SamePathGraph(_Graph):
    """Graph variant that reports one specific filename pair as same-path."""

    def are_in_same_path(self, filename_a: str, filename_b: str) -> bool:
        return {filename_a, filename_b} == {"best-below", "best-above"}


class _CascadeGraph(_Graph):
    """Graph variant giving a configured cascade score to specific pairs."""

    def __init__(
        self,
        scores: dict[frozenset[str], int],
        node_count: int,
    ) -> None:
        super().__init__([], node_count)
        self.scores = scores

    def get_cascade_range(
        self, first: str, second: str, _cap: int | None = None
    ) -> tuple[int, int]:
        score = self.scores.get(frozenset((first, second)), 0)
        return score, score


class _FakePairingProcessor:
    def __init__(self) -> None:
        self.recent_images: deque[str] = deque()
        self.recent_lock = Lock()


def _processor() -> PairingProcessorPort:
    return cast("PairingProcessorPort", _FakePairingProcessor())


def _empty_graph() -> CrystalGraphPort:
    return cast("CrystalGraphPort", _Graph([]))


def _nodes(*values: tuple[str, int]) -> list[NodeProxy]:
    return [
        cast("NodeProxy", _Node(filename, link_count))
        for filename, link_count in values
    ]


def _middle_node(
    filename: str, known_better: int, known_worse: int
) -> NodeProxy:
    return cast(
        "NodeProxy",
        _Node(
            filename,
            known_better + known_worse,
            known_better_count=known_better,
            known_worse_count=known_worse,
        ),
    )


def _settler_fixture() -> tuple[
    NodeProxy,
    NodeProxy,
    NodeProxy,
    NodeProxy,
    NodeProxy,
    _Chain,
    _Chain,
]:
    upper = cast("NodeProxy", _Node("upper", 0))
    anchor = cast(
        "NodeProxy", _Node("anchor", 1, trueskill_score=0.5)
    )
    above = cast("NodeProxy", _Node("above", 3))
    first_below = cast(
        "NodeProxy", _Node("first-below", 2, trueskill_score=0.1)
    )
    second_below = cast(
        "NodeProxy", _Node("second-below", 2, trueskill_score=0.49)
    )
    small_chain = _Chain([upper, anchor], id=1)
    long_chain = _Chain([above, first_below, second_below], id=2)
    cast("_Node", upper).chain = small_chain
    cast("_Node", anchor).chain = small_chain
    cast("_Node", above).chain = long_chain
    cast("_Node", first_below).chain = long_chain
    cast("_Node", second_below).chain = long_chain
    return (
        upper,
        anchor,
        above,
        first_below,
        second_below,
        small_chain,
        long_chain,
    )


def _config() -> dict[str, dict[str, object]]:
    return {
        "ranking": {
            "seed_percentage": 50,
            "seed_target_comparisons": 5,
            "sigma_range_multiplier": 3.0,
            "insertion_target_comparisons": 0,
            "reserve_count": 1,
            "lru_size": 160,
            "minimum_chains_for_pairing": 2,
            "chain_length_threshold": 10,
        }
    }


def _pick_first_node(nodes: list[NodeProxy]) -> NodeProxy:
    return nodes[0]


def _zero_pool_index(_pool_size: int) -> int:
    return 0


@pytest.fixture(autouse=True)
def patch_config(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = _config()
    monkeypatch.setattr(pair_active, "config", cfg)
    monkeypatch.setattr(pair_candidates, "config", cfg)
    monkeypatch.setattr(pair_opponents, "config", cfg)
    monkeypatch.setattr(pair_pipeline, "config", cfg)


def test_seed_coverage_skips_when_ready_pool_reaches_target() -> None:
    seed_pool = _nodes(
        ("ready-a", 5),
        ("ready-b", 6),
        ("ready-c", 7),
        ("ready-d", 8),
        ("ready-e", 9),
    )

    assert pair_active.phase_seed_coverage([], set(), seed_pool, 10, _empty_graph()) is None


def test_seed_coverage_selects_anchor_from_candidate_nodes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pair_active.random, "choice", _pick_first_node)
    candidates = _nodes(("most-ready", 4), ("less-ready", 2), ("over-target", 6))

    result = pair_active.phase_seed_coverage(candidates, set(), [], 10, _empty_graph())

    assert result == (candidates[0], candidates[1])


def test_exact_count_selector_counts_wins_for_bottom_pool_and_allows_orphans(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pair_active.random, "randrange", _zero_pool_index)
    orphan = _CountNode("orphan")
    never_won = _CountNode("never-won", wins=0, losses=2, trueskill_score=0.4)
    double_winner = _CountNode("double-winner", wins=2, losses=0)
    candidates = [
        cast("NodeProxy", orphan),
        cast("NodeProxy", never_won),
        cast("NodeProxy", double_winner),
    ]

    result = pair_active.select_exact_count_pair(
        candidates,
        set(),
        _processor(),
        _empty_graph(),
        bottom=True,
        count=0,
        closest=False,
        retry=0,
    )

    assert result == (candidates[0], candidates[1])


def test_exact_count_selector_counts_losses_for_top_pool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pair_active.random, "randrange", _zero_pool_index)
    never_lost_a = _CountNode("a", wins=3, losses=0)
    never_lost_b = _CountNode("b", wins=1, losses=0)
    single_loss = _CountNode("c", wins=1, losses=1)
    candidates = [
        cast("NodeProxy", never_lost_a),
        cast("NodeProxy", never_lost_b),
        cast("NodeProxy", single_loss),
    ]

    result = pair_active.select_exact_count_pair(
        candidates,
        set(),
        _processor(),
        _empty_graph(),
        bottom=False,
        count=0,
        closest=False,
        retry=0,
    )

    assert result == (candidates[0], candidates[1])


def test_exact_count_selector_returns_none_when_pool_too_small() -> None:
    candidates = [cast("NodeProxy", _CountNode("lonely"))]

    result = pair_active.select_exact_count_pair(
        candidates,
        set(),
        _processor(),
        _empty_graph(),
        bottom=True,
        count=0,
        closest=False,
        retry=0,
    )

    assert result is None


def test_exact_count_selector_skips_existing_pairs_without_marking_recent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pair_active.random, "randrange", _zero_pool_index)
    processor = _FakePairingProcessor()
    candidates = [
        cast("NodeProxy", _CountNode("a")),
        cast("NodeProxy", _CountNode("b")),
        cast("NodeProxy", _CountNode("c")),
    ]
    existing_pair_set = {canonicalize_pair("a", "b")}

    result = pair_active.select_exact_count_pair(
        candidates,
        existing_pair_set,
        cast("PairingProcessorPort", processor),
        _empty_graph(),
        bottom=True,
        count=0,
        closest=False,
        retry=0,
    )

    assert result == (candidates[0], candidates[2])
    assert list(processor.recent_images) == []


def test_exact_count_selector_uses_position_gap_when_scores_are_far_apart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pair_active.random, "randrange", _zero_pool_index)
    processor = _FakePairingProcessor()
    uncertain = _CountNode(
        "uncertain", trueskill_score=0.5, sigma_uncertainty=0.01
    )
    opponent = _CountNode("opponent", trueskill_score=0.1)
    candidates = [cast("NodeProxy", uncertain), cast("NodeProxy", opponent)]

    result = pair_active.select_exact_count_pair(
        candidates,
        set(),
        cast("PairingProcessorPort", processor),
        _empty_graph(),
        bottom=True,
        count=0,
        closest=False,
        retry=0,
    )

    assert result == (candidates[0], candidates[1])


def test_exact_count_prefers_high_cascade_pair(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pair_active.random, "randrange", _zero_pool_index)
    candidates = [
        cast("NodeProxy", _CountNode("anchor")),
        cast("NodeProxy", _CountNode("high")),
        cast("NodeProxy", _CountNode("low")),
    ]
    graph = _CascadeGraph(
        {
            frozenset(("anchor", "high")): 10,
            frozenset(("anchor", "low")): 1,
        },
        node_count=3,
    )

    result = pair_active.select_exact_count_pair(
        candidates,
        set(),
        _processor(),
        cast("CrystalGraphPort", graph),
        bottom=True,
        count=0,
        closest=False,
        retry=0,
    )

    assert result == (candidates[0], candidates[1])


def test_pair_pipeline_caps_filter_and_cascade_shortlist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = _config()
    cfg["ranking"]["lru_size"] = 8
    monkeypatch.setattr(pair_pipeline, "config", cfg)
    anchor = cast("NodeProxy", _Node("anchor", 0))
    opponents = [cast("NodeProxy", _Node(f"n{i}", 0)) for i in range(20)]
    graph = _empty_graph()

    pair_list = pair_pipeline.form_candidate_pairs(anchor, opponents)
    filtered = pair_pipeline.filter_existing_pairs(pair_list, set(), graph)

    assert len(filtered) == 8
    assert len(pair_pipeline.shortlist_by_cascade(filtered, graph)) == 2


def test_chain_small_pairs_small_chain_extreme_with_long_chain_member(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    upper, anchor, _, first_below, second_below, small_chain, long_chain = (
        _settler_fixture()
    )
    candidates = [upper, anchor, first_below, second_below]
    graph = _Graph([small_chain, long_chain])
    cfg = _config()
    cfg["ranking"]["chain_length_threshold"] = 2
    monkeypatch.setattr(pair_active, "config", cfg)
    monkeypatch.setattr(pair_active.random, "randrange", _zero_pool_index)

    result = pair_active.phase_chain_small(
        candidates, set(), cast("CrystalGraphPort", graph), _processor()
    )

    assert result == (candidates[0], candidates[3])


def test_chain_small_returns_none_without_long_chains() -> None:
    upper, anchor, above, first_below, second_below, small_chain, long_chain = (
        _settler_fixture()
    )
    candidates = [upper, anchor, above, first_below, second_below]
    graph = _Graph([small_chain, long_chain])

    result = pair_active.phase_chain_small(
        candidates, set(), cast("CrystalGraphPort", graph), _processor()
    )

    assert result is None


def test_chain_small_marks_recent_when_every_pair_is_filtered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, anchor, _, first_below, _, small_chain, long_chain = _settler_fixture()
    candidates = [anchor, first_below]
    graph = _Graph([small_chain, long_chain])
    cfg = _config()
    cfg["ranking"]["chain_length_threshold"] = 2
    monkeypatch.setattr(pair_active, "config", cfg)
    monkeypatch.setattr(pair_active.random, "randrange", _zero_pool_index)
    processor = _FakePairingProcessor()
    existing_pair_set = {canonicalize_pair("anchor", "first-below")}

    result = pair_active.phase_chain_small(
        candidates,
        existing_pair_set,
        cast("CrystalGraphPort", graph),
        cast("PairingProcessorPort", processor),
    )

    assert result is None
    assert list(processor.recent_images) == ["anchor"]


def test_filter_to_middle_pool_uses_matching_count() -> None:
    inside = _middle_node("inside", 2, 2)
    edge = _middle_node("edge", 3, 1)
    outside = _middle_node("outside", 4, 1)

    kept, dropped = pair_active.filter_to_middle_pool(
        [inside, edge, outside], 3
    )

    assert kept == [inside, edge]
    assert dropped == 1


def test_chain_middle_picks_side_from_closest_to_exit_then_highest_known_worse() -> None:
    closer = _middle_node("closer", 2, 4)
    better_a = _middle_node("better-a", 3, 2)
    better_b = _middle_node("better-b", 1, 2)
    graph = _Graph(
        [],
        node_count=10,
        capped_better={"closer": 2, "better-a": 3, "better-b": 1},
        capped_worse={"closer": 4, "better-a": 2, "better-b": 2},
    )

    result = pair_active.phase_chain_middle(
        [closer, better_a, better_b],
        set(),
        cast("CrystalGraphPort", graph),
        _processor(),
    )

    assert result is not None
    assert result[0].filename == "closer"

    closer = _middle_node("closer", 4, 0)
    better_a = _middle_node("better-a", 3, 3)
    better_b = _middle_node("better-b", 2, 1)
    graph = _Graph(
        [],
        node_count=10,
        capped_better={"closer": 4, "better-a": 3, "better-b": 2},
        capped_worse={"closer": 0, "better-a": 3, "better-b": 1},
    )

    result = pair_active.phase_chain_middle(
        [closer, better_a, better_b],
        set(),
        cast("CrystalGraphPort", graph),
        _processor(),
    )

    assert result is not None
    assert result[0].filename == "better-a"


def test_chain_middle_picks_worse_side_node_with_highest_known_better() -> None:
    exit_node = _middle_node("exit", 1, 5)
    balanced = _middle_node("balanced", 4, 5)
    better = _middle_node("better", 4, 4)
    graph = _Graph(
        [],
        node_count=10,
        capped_better={"exit": 1, "balanced": 4, "better": 4},
        capped_worse={"exit": 5, "balanced": 5, "better": 4},
    )

    result = pair_active.phase_chain_middle(
        [exit_node, balanced, better],
        set(),
        cast("CrystalGraphPort", graph),
        _processor(),
    )

    assert result is not None
    assert result[0].filename == "balanced"


def test_chain_middle_anchor_uses_capped_opposite_within_side() -> None:
    # Better side: total opposite (known_worse) would pick total-winner;
    # capped opposite picks capped-winner. Side choice stays total-based.
    setter = _middle_node("setter", 6, 0)
    total_winner = _middle_node("total-winner", 5, 4)
    capped_winner = _middle_node("capped-winner", 5, 3)
    graph = _Graph(
        [],
        node_count=20,
        capped_better={"setter": 6, "total-winner": 5, "capped-winner": 5},
        capped_worse={"setter": 0, "total-winner": 1, "capped-winner": 4},
    )

    result = pair_active.phase_chain_middle(
        [setter, total_winner, capped_winner],
        set(),
        cast("CrystalGraphPort", graph),
        _processor(),
    )

    assert result is not None
    assert result[0].filename == "capped-winner"

    # Worse side mirror: sort by capped_better within the worse side.
    setter = _middle_node("setter", 0, 6)
    total_winner = _middle_node("total-winner", 4, 5)
    capped_winner = _middle_node("capped-winner", 3, 5)
    graph = _Graph(
        [],
        node_count=20,
        capped_better={"setter": 0, "total-winner": 1, "capped-winner": 4},
        capped_worse={"setter": 6, "total-winner": 5, "capped-winner": 5},
    )

    result = pair_active.phase_chain_middle(
        [setter, total_winner, capped_winner],
        set(),
        cast("CrystalGraphPort", graph),
        _processor(),
    )

    assert result is not None
    assert result[0].filename == "capped-winner"


def test_chain_middle_uses_half_set_bound_on_even_node_count() -> None:
    first = _middle_node("first", 2, 2)
    second = _middle_node("second", 3, 2)
    third = _middle_node("third", 2, 3)
    ruled_out = _middle_node("ruled-out", 4, 1)
    graph = _Graph([], node_count=6)

    result = pair_active.phase_chain_middle(
        [first, second, third, ruled_out],
        set(),
        cast("CrystalGraphPort", graph),
        _processor(),
    )

    assert result is not None
    assert ruled_out not in result


def test_chain_middle_returns_none_with_one_eligible_candidate() -> None:
    only = _middle_node("only", 2, 2)
    ruled_out = _middle_node("ruled-out", 4, 1)
    graph = _Graph([], node_count=6)

    result = pair_active.phase_chain_middle(
        [only, ruled_out],
        set(),
        cast("CrystalGraphPort", graph),
        _processor(),
    )

    assert result is None


def test_chain_middle_pairs_two_remaining_candidates_without_special_case() -> None:
    first = _middle_node("first", 3, 1)
    second = _middle_node("second", 1, 3)
    graph = _Graph([], node_count=7)

    result = pair_active.phase_chain_middle(
        [first, second],
        set(),
        cast("CrystalGraphPort", graph),
        _processor(),
    )

    assert result is not None
    assert set(result) == {first, second}


def test_chain_middle_skips_same_path_opponent_after_filtering(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = _config()
    cfg["ranking"]["lru_size"] = 8
    for module in (pair_active, pair_candidates, pair_opponents, pair_pipeline):
        monkeypatch.setattr(module, "config", cfg)
    anchor = _middle_node("best-below", 3, 1)
    blocked = _middle_node("best-above", 2, 1)
    allowed = _middle_node("allowed", 1, 1)
    graph = _SamePathGraph([], node_count=7)
    processor = _FakePairingProcessor()

    result = pair_active.phase_chain_middle(
        [anchor, blocked, allowed],
        set(),
        cast("CrystalGraphPort", graph),
        cast("PairingProcessorPort", processor),
    )

    assert result == (anchor, allowed)
    assert list(processor.recent_images) == []


def test_chain_middle_marks_anchor_recent_without_valid_opponents() -> None:
    anchor = _middle_node("best-below", 3, 1)
    blocked = _middle_node("best-above", 2, 1)
    processor = _FakePairingProcessor()
    graph = _SamePathGraph([], node_count=7)

    result = pair_active.phase_chain_middle(
        [anchor, blocked],
        set(),
        cast("CrystalGraphPort", graph),
        cast("PairingProcessorPort", processor),
    )

    assert result == (anchor, blocked)
    assert list(processor.recent_images) == ["best-below"]


def test_chain_middle_picks_first_shortlist_pair_on_cascade_tie(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = _config()
    cfg["ranking"]["lru_size"] = 12
    monkeypatch.setattr(pair_active, "config", cfg)
    anchor = cast(
        "NodeProxy",
        _Node("anchor", 4, known_better_count=4, known_worse_count=0, trueskill_score=0.5),
    )
    close_count = cast(
        "NodeProxy",
        _Node("close-count", 3, known_better_count=3, known_worse_count=0, trueskill_score=0.1),
    )
    middle_count = cast(
        "NodeProxy",
        _Node("middle-count", 2, known_better_count=2, known_worse_count=0, trueskill_score=0.3),
    )
    close_score = cast(
        "NodeProxy",
        _Node("close-score", 1, known_better_count=1, known_worse_count=0, trueskill_score=0.5),
    )
    graph = _Graph([], node_count=9)

    result = pair_active.phase_chain_middle(
        [anchor, close_count, middle_count, close_score],
        set(),
        cast("CrystalGraphPort", graph),
        _processor(),
    )

    assert result == (anchor, close_count)


def test_chain_middle_prefers_high_cascade_pairs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = _config()
    cfg["ranking"]["lru_size"] = 8
    monkeypatch.setattr(pair_active, "config", cfg)
    anchor = _middle_node("anchor", 4, 0)
    near = _middle_node("near", 3, 0)
    middle = _middle_node("middle", 2, 0)
    far = _middle_node("far", 1, 0)
    graph = _CascadeGraph(
        {
            frozenset(("anchor", "far")): 10,
            frozenset(("anchor", "middle")): 5,
            frozenset(("anchor", "near")): 1,
        },
        node_count=9,
    )

    result = pair_active.phase_chain_middle(
        [anchor, near, middle, far],
        set(),
        cast("CrystalGraphPort", graph),
        _processor(),
    )

    assert result is not None
    assert result[1] in (far, middle)


def test_phase_pipeline_uses_data_arguments_instead_of_rule_callbacks() -> None:
    tree = ast.parse(inspect.getsource(pair_active))
    functions = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }
    phase_names = [name for name in functions if name.startswith("phase_")]
    stage_helpers = {
        "get_compatible_nodes",
        "form_candidate_pairs",
    }

    for phase_name in phase_names:
        phase = functions[phase_name]
        assert not any(
            isinstance(node, ast.Lambda)
            for node in ast.walk(phase)
        )
        final_statement = phase.body[-1]
        assert isinstance(final_statement, ast.Return)
        assert isinstance(final_statement.value, ast.Name)
        assert final_statement.value.id == "result"
        assert any(
            isinstance(node, ast.Compare)
            and isinstance(node.left, ast.Name)
            and node.left.id == "result"
            and any(isinstance(operator, ast.Is) for operator in node.ops)
            and any(
                isinstance(comparator, ast.Constant)
                and comparator.value is None
                for comparator in node.comparators
            )
            for node in ast.walk(phase)
        )
        assert not any(
            isinstance(node, ast.Return) and isinstance(node.value, ast.Call)
            for node in ast.walk(phase)
        )

    function_names = set(functions)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        if node.func.id not in stage_helpers:
            continue
        assert all(
            not isinstance(argument, ast.Lambda)
            and not (
                isinstance(argument, ast.Name)
                and argument.id in function_names
            )
            for argument in node.args
        )


def test_each_phase_logs_selected_pair_before_returning() -> None:
    tree = ast.parse(inspect.getsource(pair_active))
    expected_message = (
        "f'selected pair: {result[0].filename}({result[0].link_count}) vs "
        "{result[1].filename}({result[1].link_count})'"
    )
    functions = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }
    phases = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("phase_")
    ]

    for phase in phases:
        log_statement, return_statement = phase.body[-2:]
        assert isinstance(log_statement, ast.Expr)
        assert isinstance(log_statement.value, ast.Call)
        call = log_statement.value
        assert isinstance(call.func, ast.Name)
        assert call.func.id == "_log_selected_pair"
        assert [ast.unparse(arg) for arg in call.args] == ["result", "_start"]
        assert isinstance(return_statement, ast.Return)
        assert isinstance(return_statement.value, ast.Name)
        assert return_statement.value.id == "result"

    log_func = functions["_log_selected_pair"]
    log_stmt = log_func.body[1]
    assert isinstance(log_stmt, ast.Expr)
    log_call = log_stmt.value
    assert isinstance(log_call, ast.Call)
    assert isinstance(log_call.func, ast.Attribute)
    assert log_call.func.attr == "debug"
    assert ast.unparse(log_call.args[0]) == expected_message
    assert [(keyword.arg, ast.unparse(keyword.value)) for keyword in log_call.keywords] == [
        ("start_timer", "_start")
    ]


def test_phases_do_not_emit_temporary_step_timing_logs() -> None:
    assert "phase step" not in inspect.getsource(pair_active)


def test_pair_active_calls_assign_inner_results_before_outer_calls() -> None:
    tree = ast.parse(inspect.getsource(pair_active))

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        arguments = [*node.args, *(keyword.value for keyword in node.keywords)]
        assert not any(isinstance(argument, ast.Call) for argument in arguments), (
            f"nested call passed to {ast.unparse(node.func)} at line {node.lineno}"
        )
