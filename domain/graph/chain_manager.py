from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Sequence
from datetime import datetime, timezone
import sys
import time

import numpy as np
import numpy.typing as npt
from tqdm import tqdm

from ...core.observability.logger import get_logger, ModuleLogger
from ..ports.repository import ComparisonRow
from .link_proxy import LinkRecord

logger: ModuleLogger = get_logger(__name__)


# ======================================================================
# Tiny helpers (pure, no self)
# ======================================================================


def add_directed_edge(
    better_than: defaultdict[str, list[str]],
    worse_than: defaultdict[str, list[str]],
    winner: str,
    loser: str,
) -> None:
    better_than[loser].append(winner)
    worse_than[winner].append(loser)


def add_undirected_edge(
    adjacency: defaultdict[str, set[str]],
    filenames: set[str],
    filename_a: str,
    filename_b: str,
) -> None:
    adjacency[filename_a].add(filename_b)
    adjacency[filename_b].add(filename_a)
    filenames.add(filename_a)
    filenames.add(filename_b)


# ------------------------------------------------------------------
# Top / bottom detection
# ------------------------------------------------------------------


def has_no_predecessors(
    node: str,
    better_than: defaultdict[str, list[str]],
) -> bool:
    return not better_than[node]


def has_no_successors(
    node: str,
    worse_than: defaultdict[str, list[str]],
) -> bool:
    return not worse_than[node]


def find_top_nodes(
    all_filenames: set[str],
    better_than: defaultdict[str, list[str]],
) -> set[str]:
    return {n for n in all_filenames if has_no_predecessors(n, better_than)}


def find_bottom_nodes(
    all_filenames: set[str],
    worse_than: defaultdict[str, list[str]],
) -> set[str]:
    return {n for n in all_filenames if has_no_successors(n, worse_than)}


# ------------------------------------------------------------------
# Components (BFS)
# ------------------------------------------------------------------


def bfs_one_component(
    start: str,
    adjacency: defaultdict[str, set[str]],
    visited: set[str],
) -> list[str]:
    queue: deque[str] = deque([start])
    visited.add(start)
    members: list[str] = []
    while queue:
        current: str = queue.popleft()
        members.append(current)
        neighbors = adjacency.get(current, set())
        for neighbor in neighbors:
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append(neighbor)
    return members


def index_component(
    members: list[str],
    comp_id: int,
    node_component: dict[str, int],
    component_members: dict[int, list[str]],
) -> None:
    component_members[comp_id] = members
    with tqdm(
        total=len(members),
        desc="Indexing component",
        unit="node",
        leave=False,
        delay=3.0,
    ) as pbar:
        for member in members:
            node_component[member] = comp_id
            pbar.update(1)


def build_components(
    all_filenames: set[str],
    adjacency: defaultdict[str, set[str]],
) -> tuple[dict[str, int], dict[int, list[str]]]:
    visited: set[str] = set()
    node_component: dict[str, int] = {}
    component_members: dict[int, list[str]] = {}
    comp_id: int = 0

    for filename in all_filenames:
        if filename in visited:
            continue
        members: list[str] = bfs_one_component(filename, adjacency, visited)
        index_component(members, comp_id, node_component, component_members)
        comp_id += 1

    return node_component, component_members


# ------------------------------------------------------------------
# Reachability helpers
# ------------------------------------------------------------------


def same_component(
    u: str,
    v: str,
    node_component: dict[str, int],
) -> bool | None:
    comp_u = node_component.get(u)
    comp_v = node_component.get(v)
    if comp_u is not None and comp_v is not None:
        return comp_u == comp_v
    return None


# ------------------------------------------------------------------
# Tarjan SCC (cycle condensation)
# ------------------------------------------------------------------


def tarjan_scc(
    nodes: set[str],
    successors: defaultdict[str, list[str]],
) -> tuple[dict[str, int], dict[int, list[str]]]:
    index_counter: int = 0
    stack: list[str] = []
    on_stack: set[str] = set()
    indices: dict[str, int] = {}
    lowlinks: dict[str, int] = {}
    scc_id_of: dict[str, int] = {}
    scc_members: dict[int, list[str]] = {}
    scc_count: int = 0

    def strongconnect(v: str) -> None:
        nonlocal index_counter, scc_count
        indices[v] = index_counter
        lowlinks[v] = index_counter
        index_counter += 1
        stack.append(v)
        on_stack.add(v)

        for w in successors.get(v, []):
            if w not in indices:
                strongconnect(w)
                lowlinks[v] = min(lowlinks[v], lowlinks[w])
            elif w in on_stack:
                lowlinks[v] = min(lowlinks[v], indices[w])

        if lowlinks[v] == indices[v]:
            component: list[str] = []
            while True:
                w: str = stack.pop()
                on_stack.discard(w)
                component.append(w)
                scc_id_of[w] = scc_count
                if w == v:
                    break
            scc_members[scc_count] = component
            scc_count += 1

    # Recursion depth of strongconnect is bounded by the longest chain,
    # which can exceed the default limit on large datasets.
    prev_limit = sys.getrecursionlimit()
    if len(nodes) + 100 > prev_limit:
        sys.setrecursionlimit(len(nodes) + 100)
    try:
        for v in sorted(nodes):
            if v not in indices:
                strongconnect(v)
    finally:
        sys.setrecursionlimit(prev_limit)

    return scc_id_of, scc_members


# ------------------------------------------------------------------
# Transitive reach counts (known better/worse per node)
# ------------------------------------------------------------------


def build_reach_counts(
    scc_members: dict[int, list[str]],
    scc_predecessors: dict[int, set[int]],
    scc_successors: dict[int, set[int]],
    scc_order: list[int],
) -> tuple[
    dict[str, int], dict[str, int], list[int], list[int]
]:
    """Count images provably better/worse than each image via reachability.

    Contradiction groups (SCCs) count as one ranking unit: a group's members
    share the same counts and never count each other. The bitset sweeps run
    in topological order so every group ORs already-final neighbor sets.
    """
    group_count: int = len(scc_members)
    better_bits: list[int] = [0] * group_count
    for group_id in scc_order:
        bits: int = 0
        for predecessor in scc_predecessors[group_id]:
            bits |= better_bits[predecessor] | (1 << predecessor)
        better_bits[group_id] = bits

    worse_bits: list[int] = [0] * group_count
    for group_id in reversed(scc_order):
        bits = 0
        for successor in scc_successors[group_id]:
            bits |= worse_bits[successor] | (1 << successor)
        worse_bits[group_id] = bits

    singleton_mask: int = 0
    group_sizes: dict[int, int] = {}
    for group_id in range(group_count):
        size: int = len(scc_members[group_id])
        if size == 1:
            singleton_mask |= 1 << group_id
        else:
            group_sizes[group_id] = size

    known_better: dict[str, int] = {}
    known_worse: dict[str, int] = {}
    for group_id in range(group_count):
        better_count: int = (better_bits[group_id] & singleton_mask).bit_count()
        worse_count: int = (worse_bits[group_id] & singleton_mask).bit_count()
        for member_group, size in group_sizes.items():
            if better_bits[group_id] >> member_group & 1:
                better_count += size
            if worse_bits[group_id] >> member_group & 1:
                worse_count += size
        for member in scc_members[group_id]:
            known_better[member] = better_count
            known_worse[member] = worse_count
    return known_better, known_worse, better_bits, worse_bits


# ======================================================================
# ChainManager class
# ======================================================================


class ChainManager:
    def __init__(self) -> None:
        self._better_than: defaultdict[str, list[str]] = defaultdict(list)
        self._worse_than: defaultdict[str, list[str]] = defaultdict(list)
        self._adjacency: defaultdict[str, set[str]] = defaultdict(set)

        self._top_nodes: set[str] = set()
        self._bottom_nodes: set[str] = set()

        self._node_component: dict[str, int] = {}
        self._component_members: dict[int, list[str]] = {}

        self._all_filenames: set[str] = set()
        self._built_at: datetime | None = None

        self._chains: dict[int, list[str]] = {}
        self._node_to_chains: dict[str, list[tuple[int, list[str]]]] = {}
        self._node_main_chain: dict[str, tuple[int, list[str]]] = {}
        self._main_chain_nodes: dict[int, list[str]] = {}
        self._main_chain_member_count: dict[int, int] = {}
        self._node_main_position: dict[str, int] = {}
        self._node_known_better: dict[str, int] = {}
        self._node_known_worse: dict[str, int] = {}
        self._capped_cache_cap: int | None = None
        self._capped_cache_better: dict[str, int] = {}
        self._capped_cache_worse: dict[str, int] = {}
        self._node_group: dict[str, int] = {}
        self._better_group_bits: list[int] = []
        self._worse_group_bits: list[int] = []
        self._reachability_matrix: npt.NDArray[np.uint8] | None = None

        self._link_history: list[LinkRecord] = []
        self._history_index: dict[tuple[str, str], int] = {}

    # ==================================================================
    # Public accessors
    # ==================================================================

    def get_all_filenames(self) -> set[str]:
        return self._all_filenames

    def get_top_nodes(self) -> list[str]:
        return list(self._top_nodes)

    def get_bottom_nodes(self) -> list[str]:
        return list(self._bottom_nodes)

    def get_better_than(self, node_id: str) -> list[str]:
        return self._better_than.get(node_id, [])

    def get_worse_than(self, node_id: str) -> list[str]:
        return self._worse_than.get(node_id, [])

    def get_all_edges(self) -> list[tuple[str, str]]:
        return [
            (winner, loser)
            for winner, losers in self._worse_than.items()
            for loser in losers
        ]

    def is_top(self, node_id: str) -> bool:
        return node_id in self._top_nodes

    def is_bottom(self, node_id: str) -> bool:
        return node_id in self._bottom_nodes

    def get_component_id(self, node_id: str) -> int | None:
        return self._node_component.get(node_id)

    def get_component_members(self, comp_id: int) -> list[str]:
        return self._component_members.get(comp_id, [])

    def get_component_count(self) -> int:
        return len(self._component_members)

    def get_component_ids(self) -> list[int]:
        return list(self._component_members)

    def get_built_at(self) -> datetime | None:
        return self._built_at

    def set_built_at(self, dt: datetime | None) -> None:
        self._built_at = dt

    def get_link_history(self) -> list[LinkRecord]:
        return list(self._link_history)

    def get_link_count(self) -> int:
        return len(self._link_history)

    def clear_link_history(self) -> None:
        self._link_history.clear()
        self._history_index.clear()

    def _reindex_link_history(self) -> None:
        """Point each (winner, loser) at its first entry, matching scan order."""
        self._history_index.clear()
        for index, entry in enumerate(self._link_history):
            key = (entry.winner, entry.loser)
            if key not in self._history_index:
                self._history_index[key] = index

    # ==================================================================
    # Build (full rebuild from comparison list)
    # ==================================================================

    def build(
        self,
        comparisons: list[ComparisonRow],
        all_filenames: set[str] | None = None,
    ) -> None:
        _start: float = time.perf_counter()

        self._reset_adjacency()
        graph_filenames: set[str] = self._build_from_comparisons(comparisons)
        self._all_filenames = (
            all_filenames if all_filenames is not None else graph_filenames
        )
        self._identify_top_bottom()
        self._build_components()
        self._build_chains()
        # Replace history with fresh entries from this build
        self._link_history = [
            LinkRecord(
                id=comp.get("id", index),
                winner=comp["winner"],
                loser=(
                    comp["filename_b"]
                    if comp["winner"] == comp["filename_a"]
                    else comp["filename_a"]
                ),
                timestamp=comp.get("timestamp", ""),
            )
            for index, comp in enumerate(comparisons)
        ]
        self._reindex_link_history()

    def _reset_adjacency(self) -> None:
        self._better_than.clear()
        self._worse_than.clear()
        self._adjacency.clear()

    def _apply_comparison_row(
        self, comp: ComparisonRow, graph_filenames: set[str]
    ) -> None:
        """Fold one stored comparison row into the graph during a build.

        The row is database vocabulary; the edges it produces are graph
        vocabulary. Keeping the translation here leaves the internal
        structures private to this class.
        """
        filename_a: str = comp["filename_a"]
        filename_b: str = comp["filename_b"]
        winner: str = comp["winner"]
        loser: str = filename_b if winner == filename_a else filename_a
        add_directed_edge(self._better_than, self._worse_than, winner, loser)
        add_undirected_edge(self._adjacency, graph_filenames, filename_a, filename_b)

    def _build_from_comparisons(self, comparisons: list[ComparisonRow]) -> set[str]:
        graph_filenames: set[str] = set()
        with tqdm(
            total=len(comparisons),
            desc="Building graph from comparisons",
            unit="comp",
            delay=3.0,
        ) as pbar:
            for comp in comparisons:
                self._apply_comparison_row(comp, graph_filenames)
                pbar.update(1)
        return graph_filenames

    # ==================================================================
    # Incremental update (single comparison, no DB)
    # ==================================================================

    def apply_link(self, winner: str, loser: str) -> LinkRecord:
        self._all_filenames.update([winner, loser])

        add_directed_edge(self._better_than, self._worse_than, winner, loser)
        add_undirected_edge(self._adjacency, set(), winner, loser)

        self._update_top_bottom_for_edge(winner, loser)
        self._merge_node_components(winner, loser)

        # Record in link history (replaces last entry if present)
        ts = datetime.now(timezone.utc).isoformat()
        key = (winner, loser)
        existing_index = self._history_index.get(key)
        if existing_index is not None:
            record = self._link_history[existing_index]
            record.timestamp = ts
        else:
            record = LinkRecord(
                id=len(self._link_history),
                winner=winner,
                loser=loser,
                timestamp=ts,
            )
            self._history_index[key] = len(self._link_history)
            self._link_history.append(record)

        self._built_at = datetime.now(timezone.utc)

        return record

    def _remove_from_bottom_if_not_anymore(self, winner: str) -> None:
        if winner in self._bottom_nodes and self._worse_than[winner]:
            self._bottom_nodes.discard(winner)

    def _remove_from_top_if_not_anymore(self, loser: str) -> None:
        if loser in self._top_nodes and self._better_than[loser]:
            self._top_nodes.discard(loser)

    def _add_to_bottom_if_needed(self, loser: str) -> None:
        if not self._worse_than[loser]:
            self._bottom_nodes.add(loser)

    def _add_to_top_if_needed(self, winner: str) -> None:
        if not self._better_than[winner]:
            self._top_nodes.add(winner)

    def _update_top_bottom_for_edge(self, winner: str, loser: str) -> None:
        self._remove_from_bottom_if_not_anymore(winner)
        self._remove_from_top_if_not_anymore(loser)
        self._add_to_bottom_if_needed(loser)
        self._add_to_top_if_needed(winner)

    def _component_of(self, node: str) -> int | None:
        return self._node_component.get(node)

    def _both_have_components_and_different(
        self, cw: int | None, cl: int | None
    ) -> bool:
        return cw is not None and cl is not None and cw != cl

    def _neither_has_component(self, cw: int | None, cl: int | None) -> bool:
        return cw is None and cl is None

    def _winner_lacks_component(self, cw: int | None, cl: int | None) -> bool:
        return cw is None and cl is not None

    def _loser_lacks_component(self, cw: int | None, cl: int | None) -> bool:
        return cl is None and cw is not None

    def _create_new_component(self, winner: str, loser: str) -> None:
        new_id: int = max(self._component_members.keys(), default=-1) + 1
        self._component_members[new_id] = [winner, loser]
        self._node_component[winner] = new_id
        self._node_component[loser] = new_id

    def _add_winner_to_loser_component(self, winner: str, cl: int) -> None:
        self._node_component[winner] = cl
        self._component_members[cl].append(winner)

    def _add_loser_to_winner_component(self, loser: str, cw: int) -> None:
        self._node_component[loser] = cw
        self._component_members[cw].append(loser)

    def _merge_node_components(self, winner: str, loser: str) -> None:
        cw: int | None = self._component_of(winner)
        cl: int | None = self._component_of(loser)

        if self._both_have_components_and_different(cw, cl):
            assert cw is not None and cl is not None
            self._merge_components(cw, cl)
        elif self._neither_has_component(cw, cl):
            self._create_new_component(winner, loser)
        elif self._winner_lacks_component(cw, cl):
            assert cl is not None
            self._add_winner_to_loser_component(winner, cl)
        elif self._loser_lacks_component(cw, cl):
            assert cw is not None
            self._add_loser_to_winner_component(loser, cw)

    # ------------------------------------------------------------------
    # Component merging
    # ------------------------------------------------------------------

    def _ensure_larger_component_kept(
        self, keep_id: int, remove_id: int
    ) -> tuple[int, int]:
        if len(self._component_members.get(keep_id, [])) < len(
            self._component_members.get(remove_id, [])
        ):
            return remove_id, keep_id
        return keep_id, remove_id

    def _absorb_removed_component(self, keep_id: int, remove_id: int) -> None:
        self._component_members[keep_id].extend(
            self._component_members.pop(remove_id, [])
        )

    def _merge_components(self, keep_id: int, remove_id: int) -> None:
        keep_id, remove_id = self._ensure_larger_component_kept(keep_id, remove_id)
        with tqdm(
            self._component_members.get(remove_id, []),
            desc="Merging components",
            unit="node",
            delay=3.0,
        ) as pbar:
            for node in pbar:
                self._node_component[node] = keep_id
        self._absorb_removed_component(keep_id, remove_id)

    # ==================================================================
    # Internal build helpers
    # ==================================================================

    def _identify_top_bottom(self) -> None:
        self._top_nodes = find_top_nodes(self._all_filenames, self._better_than)
        self._bottom_nodes = find_bottom_nodes(self._all_filenames, self._worse_than)

    def _build_components(self) -> None:
        self._node_component, self._component_members = build_components(
            self._all_filenames,
            self._adjacency,
        )

    # ------------------------------------------------------------------
    # Chain building
    # ------------------------------------------------------------------

    @staticmethod
    def _dedup_path(path: list[str]) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for x in path:
            if x in seen:
                break
            seen.add(x)
            result.append(x)
        return result

    def _build_chains(self) -> None:
        _start: float = time.perf_counter()
        self._node_main_chain = {}
        self._chains = {}
        self._main_chain_nodes = {}
        self._main_chain_member_count = {}
        self._node_main_position = {}
        self._node_known_better = {}
        self._node_known_worse = {}
        self._capped_cache_cap = None
        self._capped_cache_better = {}
        self._capped_cache_worse = {}
        self._node_group = {}
        self._better_group_bits = []
        self._worse_group_bits = []
        self._reachability_matrix = None

        # 1. Find SCCs (condense cycles into single nodes)
        scc_id_of, scc_members = tarjan_scc(
            self._all_filenames,
            self._worse_than,
        )

        # 2. Build condensed DAG (edges between different SCCs)
        scc_successors: dict[int, set[int]] = {}
        for scc_id in scc_members:
            scc_successors[scc_id] = set()
        for n in self._all_filenames:
            n_scc = scc_id_of[n]
            for v in self._worse_than.get(n, []):
                v_scc = scc_id_of[v]
                if n_scc != v_scc:
                    scc_successors[n_scc].add(v_scc)

        scc_predecessors: dict[int, set[int]] = {}
        for scc_id in scc_members:
            scc_predecessors[scc_id] = set()
        for n in self._all_filenames:
            n_scc = scc_id_of[n]
            for parent in self._better_than.get(n, []):
                p_scc = scc_id_of[parent]
                if n_scc != p_scc:
                    scc_predecessors[n_scc].add(p_scc)

        # 3. Topological sort of SCC DAG
        scc_in_degree: dict[int, int] = {
            scc: len(scc_predecessors.get(scc, [])) for scc in scc_members
        }
        scc_order: list[int] = []
        queue: deque[int] = deque(s for s, deg in scc_in_degree.items() if deg == 0)
        remaining_sccs: set[int] = set(scc_members.keys())
        while remaining_sccs:
            while queue:
                scc = queue.popleft()
                if scc not in remaining_sccs:
                    continue
                remaining_sccs.discard(scc)
                scc_order.append(scc)
                for succ in scc_successors.get(scc, []):
                    scc_in_degree[succ] -= 1
                    if scc_in_degree[succ] == 0:
                        queue.append(succ)
            if not remaining_sccs:
                break
            pick = min(remaining_sccs)
            queue.append(pick)

        logger.debug(f"Forward dp...", start_timer=_start)
        # 4. Forward DP (single pass on SCC DAG, reverse topo order)
        downward_chains: dict[str, list[str]] = {}
        for n in self._all_filenames:
            downward_chains[n] = [n]

        for scc_id in reversed(scc_order):
            members: list[str] = scc_members[scc_id]

            # Phase A: incorporate edges to successor SCCs (already processed)
            for n in members:
                best: list[str] = [n]
                best_to_bottom: list[str] = []
                for loser in self._worse_than.get(n, []):
                    if scc_id_of[loser] == scc_id:
                        continue
                    path = downward_chains[loser]
                    candidate = [n] + path
                    if len(candidate) > len(best):
                        best = candidate
                    if self.is_bottom(candidate[-1]) and len(candidate) > len(
                        best_to_bottom
                    ):
                        best_to_bottom = candidate
                downward_chains[n] = best_to_bottom if best_to_bottom else best

            # Phase B: propagate external suffixes backwards through SCC
            internal_pred: dict[str, list[str]] = {}
            for n in members:
                for loser in self._worse_than.get(n, []):
                    if scc_id_of[loser] == scc_id:
                        internal_pred.setdefault(loser, []).append(n)
            q: deque[str] = deque(
                n for n in members if self.is_bottom(downward_chains[n][-1])
            )
            reached_bottom: set[str] = set(q)
            while q:
                src = q.popleft()
                src_path = downward_chains[src]
                for pred in internal_pred.get(src, []):
                    if pred not in reached_bottom:
                        reached_bottom.add(pred)
                        downward_chains[pred] = [pred] + src_path
                        q.append(pred)
        logger.debug(f"Backward dp...", start_timer=_start)
        # 5. Backward DP (single pass on SCC DAG, forward topo order)
        upward_chains: dict[str, list[str]] = {}
        for n in self._all_filenames:
            upward_chains[n] = [n]

        for scc_id in scc_order:
            members = scc_members[scc_id]

            # Phase A: incorporate edges from predecessor SCCs (already processed)
            for n in members:
                best = [n]
                best_to_top: list[str] = []
                for beater in self._better_than.get(n, []):
                    if scc_id_of[beater] == scc_id:
                        continue
                    path = upward_chains[beater]
                    candidate = path + [n]
                    if len(candidate) > len(best):
                        best = candidate
                    if self.is_top(candidate[0]) and len(candidate) > len(best_to_top):
                        best_to_top = candidate
                upward_chains[n] = best_to_top if best_to_top else best

            # Phase B: propagate external prefixes forward through SCC
            internal_succ: dict[str, list[str]] = {}
            for n in members:
                for beater in self._better_than.get(n, []):
                    if scc_id_of[beater] == scc_id:
                        internal_succ.setdefault(beater, []).append(n)
            q = deque(n for n in members if self.is_top(upward_chains[n][0]))
            reached_top: set[str] = set(q)
            while q:
                src = q.popleft()
                src_path = upward_chains[src]
                for succ in internal_succ.get(src, []):
                    if succ not in reached_top:
                        reached_top.add(succ)
                        upward_chains[succ] = src_path + [succ]
                        q.append(succ)
        logger.debug(f"Building unique chains...", start_timer=_start)
        # Register unique candidate chains first, then assign main chains
        candidates: dict[tuple[str, ...], list[str]] = {}
        assigned: set[str] = set()

        for top in self._top_nodes:
            down_chain = self._dedup_path(downward_chains[top])
            if down_chain and self.is_bottom(down_chain[-1]):
                candidate_key = tuple(down_chain)
                if candidate_key not in candidates:
                    candidates[candidate_key] = down_chain
                chain_len = len(down_chain)
                for idx, node in enumerate(down_chain):
                    if (
                        len(upward_chains[node]) == idx + 1
                        and len(downward_chains[node]) == chain_len - idx
                    ):
                        assigned.add(node)

        with tqdm(
            total=len(self._all_filenames),
            desc="Building main chains",
            unit="node",
            delay=3.0,
            mininterval=1.0,
        ) as pbar:
            for n in sorted(self._all_filenames):
                if n in assigned:
                    pbar.update(1)
                    continue
                down_chain = self._dedup_path(downward_chains[n])
                up_chain = self._dedup_path(upward_chains[n])
                if len(up_chain) > 1:
                    prefix: set[str] = set(up_chain[:-1])
                    full: list[str] = up_chain[:-1] + [
                        x for x in down_chain if x not in prefix
                    ]
                else:
                    full = down_chain
                candidate_key = tuple(full)
                if candidate_key not in candidates:
                    candidates[candidate_key] = full
                pbar.update(1)

        ordered_chains: list[list[str]] = sorted(
            candidates.values(), key=lambda c: (-len(c), c)
        )
        self._chains = {
            chain_id: chain for chain_id, chain in enumerate(ordered_chains)
        }

        self._node_to_chains = {n: [] for n in self._all_filenames}
        best_len: dict[str, int] = {}
        best_id: dict[str, int] = {}
        for chain_id, chain in self._chains.items():
            chain_len = len(chain)
            for node_id in chain:
                self._node_to_chains[node_id].append((chain_id, chain))
                if chain_len > best_len.get(node_id, -1):
                    best_len[node_id] = chain_len
                    best_id[node_id] = chain_id

        for n in sorted(self._all_filenames):
            chain_id = best_id[n]
            self._node_main_chain[n] = (chain_id, self._chains[chain_id])

        for chain_id, nodes in self._chains.items():
            main_nodes = [
                node_id
                for node_id in nodes
                if (main := self._node_main_chain.get(node_id)) is not None
                and main[0] == chain_id
            ]
            self._main_chain_nodes[chain_id] = main_nodes
            self._main_chain_member_count[chain_id] = len(main_nodes)

        seen_main_chains: set[int] = set()
        for _, full_chain in self._node_main_chain.values():
            main_key: int = id(full_chain)
            if main_key in seen_main_chains:
                continue
            seen_main_chains.add(main_key)
            for position, node_id in enumerate(full_chain):
                self._node_main_position[node_id] = position

        # 6. Known better/worse counts (transitive reachability over the SCC DAG)
        (
            self._node_known_better,
            self._node_known_worse,
            self._better_group_bits,
            self._worse_group_bits,
        ) = build_reach_counts(
            scc_members, scc_predecessors, scc_successors, scc_order
        )
        self._node_group = dict(scc_id_of)

        logger.info(
            f"Built {len(self._chains)} main chains",
            start_timer=_start,
        )

    # ==================================================================
    # Chain accessors
    # ==================================================================

    def get_chains(self) -> dict[int, list[str]]:
        return self._chains

    def get_node_chains(self, node_id: str) -> list[tuple[int, list[str]]]:
        return self._node_to_chains.get(node_id, [])

    def get_node_main_chain(self, node_id: str) -> tuple[int, list[str]] | None:
        return self._node_main_chain.get(node_id)

    def get_main_chain_member_count(self, chain_id: int) -> int:
        return self._main_chain_member_count.get(chain_id, 0)

    def get_node_main_position(self, node_id: str) -> int | None:
        return self._node_main_position.get(node_id)

    def get_node_known_better_count(self, node_id: str) -> int:
        return self._node_known_better.get(node_id, 0)

    def get_node_known_worse_count(self, node_id: str) -> int:
        return self._node_known_worse.get(node_id, 0)

    def get_capped_known_counts(
        self, cap: int
    ) -> tuple[dict[str, int], dict[str, int]]:
        """Better/worse counts counting only within-cap source groups.

        Like the cascade cap, the cap is a call-time parameter: counts are
        derived from the stored SCC bitsets on first request for a cap and
        cached single-entry until the next build.
        """
        if self._capped_cache_cap == cap:
            return dict(self._capped_cache_better), dict(self._capped_cache_worse)

        groups: dict[int, list[str]] = {}
        for node_id, group_id in self._node_group.items():
            groups.setdefault(group_id, []).append(node_id)

        singleton_within: int = 0
        multi_within: list[tuple[int, int]] = []
        for group_id, members in groups.items():
            first: str = members[0]
            if (
                max(
                    self._node_known_better.get(first, 0),
                    self._node_known_worse.get(first, 0),
                )
                > cap
            ):
                continue
            if len(members) == 1:
                singleton_within |= 1 << group_id
            else:
                multi_within.append((group_id, len(members)))

        capped_better: dict[str, int] = {}
        capped_worse: dict[str, int] = {}
        for node_id, group_id in self._node_group.items():
            better_bits: int = self._better_group_bits[group_id]
            worse_bits: int = self._worse_group_bits[group_id]
            better_count: int = (better_bits & singleton_within).bit_count()
            worse_count: int = (worse_bits & singleton_within).bit_count()
            for member_group, size in multi_within:
                if better_bits >> member_group & 1:
                    better_count += size
                if worse_bits >> member_group & 1:
                    worse_count += size
            capped_better[node_id] = better_count
            capped_worse[node_id] = worse_count

        self._capped_cache_cap = cap
        self._capped_cache_better = capped_better
        self._capped_cache_worse = capped_worse
        return dict(capped_better), dict(capped_worse)

    def get_reachability_bits(
        self,
    ) -> tuple[dict[str, int], list[int], list[int]]:
        return (
            dict(self._node_group),
            list(self._better_group_bits),
            list(self._worse_group_bits),
        )

    def reachable_pair_mask(
        self, pairs: Sequence[tuple[str, str]]
    ) -> npt.NDArray[np.bool_]:
        if self._reachability_matrix is None:
            group_count = len(self._better_group_bits)
            byte_width = (group_count + 7) // 8
            packed = np.zeros((group_count, byte_width), dtype=np.uint8)
            for group in range(group_count):
                bits = self._better_group_bits[group] | self._worse_group_bits[group]
                packed[group] = np.frombuffer(
                    bits.to_bytes(byte_width, "little"), dtype=np.uint8
                )
            self._reachability_matrix = packed

        indices = np.fromiter(
            (
                group
                for first, second in pairs
                for group in (
                    self._node_group.get(first, -1),
                    self._node_group.get(second, -1),
                )
            ),
            dtype=np.int32,
            count=2 * len(pairs),
        )
        first = indices[0::2]
        second = indices[1::2]
        known = (first >= 0) & (second >= 0)
        reachable = np.zeros(len(pairs), dtype=bool)
        if known.any():
            words = second[known] >> 3
            masks = (1 << (second[known] & 7)).astype(np.uint8)
            reachable[known] = (first[known] == second[known]) | (
                (self._reachability_matrix[first[known], words] & masks) != 0
            )
        return reachable

    def get_cascade_range(
        self, first: str, second: str, cap: int | None = None
    ) -> tuple[int, int]:
        """New ordering facts under both outcomes, counted for within-cap recipients."""
        first_group: int | None = self._node_group.get(first)
        second_group: int | None = self._node_group.get(second)
        # A group is an SCC of the comparison DAG. A missing group means the
        # image is not in the built graph, so it has no ordering facts.
        if first_group is None or second_group is None:
            return 0, 0

        first_within_cap: bool = cap is None or (
            self._node_known_better[first] <= cap
            and self._node_known_worse[first] <= cap
        )
        second_within_cap: bool = cap is None or (
            self._node_known_better[second] <= cap
            and self._node_known_worse[second] <= cap
        )
        # Both images are outside the cap, so every new fact would benefit only
        # an over-cap image and none of it is counted.
        if not first_within_cap and not second_within_cap:
            return 0, 0

        first_better: int = self._better_group_bits[first_group]
        second_better: int = self._better_group_bits[second_group]
        first_worse: int = self._worse_group_bits[first_group]
        second_worse: int = self._worse_group_bits[second_group]

        first_wins: int = (
            (first_better & ~second_better).bit_count() if second_within_cap else 0
        ) + ((second_worse & ~first_worse).bit_count() if first_within_cap else 0)
        second_wins: int = (
            (second_better & ~first_better).bit_count() if first_within_cap else 0
        ) + ((first_worse & ~second_worse).bit_count() if second_within_cap else 0)
        return min(first_wins, second_wins), max(first_wins, second_wins)

    def get_main_chain_node(self, chain_id: int, position: int) -> str | None:
        nodes = self._main_chain_nodes.get(chain_id, [])
        if 0 <= position < len(nodes):
            return nodes[position]
        return None

    # ==================================================================
    # Reachability
    # ==================================================================

    def _quick_reject_shared(self, start: str, end: str) -> str | None:
        if start not in self._all_filenames or end not in self._all_filenames:
            return "missing node"
        same = same_component(start, end, self._node_component)
        if same is False:
            return "different component"
        return None

    def are_in_same_path(self, start: str, end: str) -> bool:
        if self._quick_reject_shared(start, end) is not None:
            return False
        forward_possible = bool(self._worse_than.get(start)) and bool(
            self._better_than.get(end)
        )
        reverse_possible = bool(self._worse_than.get(end)) and bool(
            self._better_than.get(start)
        )
        if not forward_possible and not reverse_possible:
            return False
        if start == end:
            return True

        start_group: int | None = self._node_group.get(start)
        end_group: int | None = self._node_group.get(end)
        if start_group is None or end_group is None:
            return False
        if start_group == end_group:
            return True

        end_bit: int = 1 << end_group
        return bool(
            self._better_group_bits[start_group] & end_bit
            or self._worse_group_bits[start_group] & end_bit
        )
