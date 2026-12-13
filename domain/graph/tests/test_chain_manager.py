"""Check that bottom nodes are the last element in their main chain.

We enforce strict validation of the top/bottom requirements and include a
performance test for large linear chains that scales via DATASET_SIZE.
"""

import logging
import time
import tqdm
from ..chain_manager import ChainManager
from ....core.observability.logger import (
    get_logger,
    configure_package_logging,
    ModuleLogger,
)
from ....domain.ports.repository import ComparisonRow

configure_package_logging(logging.DEBUG)
logger: ModuleLogger = get_logger(__name__)

# Change this variable to test the 30-second time limit on large chains.
# Set to 1000 by default. To stress test performance limits, try 10000 or 35000.
DATASET_SIZE = 30000


def _build_manager(
    comparisons: list[ComparisonRow],
    all_filenames: set[str] | None = None,
) -> ChainManager:
    cm = ChainManager()
    cm.build(comparisons, all_filenames=all_filenames)
    return cm


def _load_real_data() -> tuple[list[ComparisonRow], set[str]]:
    """Load real comparison data from the database."""
    from comfyui_image_scorer.infrastructure.persistence.images_repository import (
        list_nodes,
    )
    from comfyui_image_scorer.infrastructure.persistence.comparisons_repository import (
        list_links,
    )

    images = list_nodes()
    comparisons = list_links()
    all_filenames = {img["filename"] for img in images}
    return comparisons, all_filenames


def _main_chain(cm: ChainManager, node_id: str) -> list[str]:
    entry = cm.get_node_main_chain(node_id)
    assert entry is not None, f"{node_id} is not part of any built chain"
    return entry[1]


def test_bottom_nodes_are_chain_last() -> None:
    """Strictly assert that chains always start at tops and end at bottoms."""
    logger.debug("Starting test_bottom_nodes_are_chain_last...")

    images = ["a", "b", "c", "d"]
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "c", "filename_b": "d", "winner": "c"},
    ]

    cm = _build_manager(comparisons, all_filenames=set(images))
    tops = set(cm.get_top_nodes())
    bottoms = set(cm.get_bottom_nodes())

    bad = 0
    total = 0
    for chain in cm.get_chains().values():
        if not chain:
            continue
        total += 1
        first = chain[0]
        last = chain[-1]

        if first not in tops:
            logger.error(f"Chain ends at {first} which is NOT a top node.")
            bad += 1
        if last not in bottoms:
            logger.error(f"Chain ends at {last} which is NOT a bottom node.")
            bad += 1

    assert bad == 0, f"{bad}/{total} chains do not start/end at the absolute extremes!"


def test_performance_on_large_chains() -> None:
    """Test that ChainManager processes a large dataset under 30 seconds."""
    logger.debug("Starting test_performance_on_large_chains...")
    cm = ChainManager()

    all_real_comparisons: list[ComparisonRow] = [
        {"filename_a": f"img_{i}", "filename_b": f"img_{i + 1}", "winner": f"img_{i}"}
        for i in range(DATASET_SIZE)
    ]

    comparisons: list[ComparisonRow] = []
    with tqdm.tqdm(
        all_real_comparisons, desc="TEST: Filtering comparisons", delay=3.0
    ) as pbar:
        for c in pbar:
            comparisons.append(c)
    logger.debug(f"Filtered down to {len(comparisons)} comparisons.")

    start_time = time.perf_counter()
    cm.build(comparisons)
    end_time = time.perf_counter()

    elapsed = end_time - start_time
    logger.info(
        f"ChainManager.build processed {len(comparisons)} comparisons in {elapsed:.4f} seconds."
    )

    # Requirement 3: Must never take longer than 30 seconds
    assert (
        elapsed < 30.0
    ), f"Processing took {elapsed:.2f}s, which exceeds the 30s limit!"


def test_cycles_do_not_prevent_bottom_reachability() -> None:
    """Test that cyclic paths still properly reach and end at the absolute bottom."""
    logger.debug("Starting test_cycles_do_not_prevent_bottom_reachability...")
    cm = ChainManager()

    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "c", "filename_b": "a", "winner": "c"},  # cycle a>b>c>a
        {
            "filename_a": "a",
            "filename_b": "d",
            "winner": "a",
        },  # branch to absolute bottom d
    ]

    cm.build(comparisons)

    chains = cm.get_chains()
    for _chain_id, chain in chains.items():
        # Every chain built MUST end at 'd', because 'd' is the only absolute bottom!
        assert (
            chain[-1] == "d"
        ), f"Chain {chain} ends at {chain[-1]} instead of the absolute bottom 'd'"


def test_transitive_reduction_sorting() -> None:
    """Test that a>b, b>c, a>c correctly builds a single sorted chain a>b>c."""
    logger.debug("Starting test_transitive_reduction_sorting...")
    cm = ChainManager()

    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "a", "filename_b": "c", "winner": "a"},  # Transitive edge
    ]

    cm.build(comparisons)
    chains = cm.get_chains()

    # Requirement 2: should return just 1 main chain a>b>c
    assert len(chains) == 1, f"Expected 1 chain, got {len(chains)}"
    main_chain = list(chains.values())[0]
    assert main_chain == ["a", "b", "c"], f"Expected ['a', 'b', 'c'], got {main_chain}"


def test_uncompared_nodes_are_isolated_top_bottom() -> None:
    """Test that uncompared images form single-node chains acting as both top and bottom."""
    logger.debug("Starting test_uncompared_nodes_are_isolated_top_bottom...")
    cm = ChainManager()

    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
    ]
    all_filenames = {"a", "b", "isolated_1", "isolated_2"}

    cm.build(comparisons, all_filenames=all_filenames)

    # Requirement 4: Tops and bottoms behave properly for isolated nodes
    tops = cm.get_top_nodes()
    bottoms = cm.get_bottom_nodes()

    assert "isolated_1" in tops and "isolated_1" in bottoms
    assert "isolated_2" in tops and "isolated_2" in bottoms
    assert "a" in tops and "a" not in bottoms
    assert "b" in bottoms and "b" not in tops

    # They should form their own chains of length 1
    chains = list(cm.get_chains().values())
    assert ["isolated_1"] in chains
    assert ["isolated_2"] in chains
    assert ["a", "b"] in chains


def test_top_bottom_match_database_exactly() -> None:
    """Test that computed tops/bottoms match expected: tops only have wins, bottoms only have losses."""
    logger.debug("Starting test_top_bottom_match_database_exactly...")

    images = ["a", "b", "c", "d"]
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "c", "filename_b": "d", "winner": "c"},
    ]

    cm = _build_manager(comparisons, all_filenames=set(images))

    cm_tops = set(cm.get_top_nodes())
    cm_bottoms = set(cm.get_bottom_nodes())

    assert cm_tops == {"a"}, f"Expected only 'a' as top, got {cm_tops}"
    assert cm_bottoms == {"d"}, f"Expected only 'd' as bottom, got {cm_bottoms}"


def test_chain_snapshot_matches_known_optimal() -> None:
    """Design a DAG with unambiguous optimal chains and assert exact output."""
    comparisons: list[ComparisonRow] = [
        # Independent chain of 4: a1 > a2 > a3 > a4
        {"filename_a": "a1", "filename_b": "a2", "winner": "a1"},
        {"filename_a": "a2", "filename_b": "a3", "winner": "a2"},
        {"filename_a": "a3", "filename_b": "a4", "winner": "a3"},
        # Independent chain of 3: b1 > b2 > b3
        {"filename_a": "b1", "filename_b": "b2", "winner": "b1"},
        {"filename_a": "b2", "filename_b": "b3", "winner": "b2"},
    ]

    cm = ChainManager()
    cm.build(comparisons)

    # The current algorithm merges upward and downward chains, so every
    # node on a chain gets the full path from top to bottom.
    assert _main_chain(cm, "a1") == ["a1", "a2", "a3", "a4"]
    assert _main_chain(cm, "a2") == ["a1", "a2", "a3", "a4"]
    assert _main_chain(cm, "a3") == ["a1", "a2", "a3", "a4"]
    assert _main_chain(cm, "a4") == ["a1", "a2", "a3", "a4"]

    assert _main_chain(cm, "b1") == ["b1", "b2", "b3"]
    assert _main_chain(cm, "b2") == ["b1", "b2", "b3"]
    assert _main_chain(cm, "b3") == ["b1", "b2", "b3"]

    # Exactly 2 unique chains
    chain_tuples = {tuple(c) for c in cm.get_chains().values()}
    assert chain_tuples == {("a1", "a2", "a3", "a4"), ("b1", "b2", "b3")}


def test_main_chain_member_count_matches_main_chain_assignment() -> None:
    """Every chain's member count equals the nodes assigned that main chain."""
    logger.debug(
        "Starting test_main_chain_member_count_matches_main_chain_assignment..."
    )

    comparisons: list[ComparisonRow] = [
        {"filename_a": "a1", "filename_b": "a2", "winner": "a1"},
        {"filename_a": "a2", "filename_b": "a3", "winner": "a2"},
        {"filename_a": "b1", "filename_b": "b2", "winner": "b1"},
    ]
    all_filenames = {"a1", "a2", "a3", "b1", "b2", "isolated"}

    cm = _build_manager(comparisons, all_filenames=all_filenames)

    counted_by_chain: dict[int, int] = {}
    for node_id in cm.get_all_filenames():
        main = cm.get_node_main_chain(node_id)
        if main is not None:
            counted_by_chain[main[0]] = counted_by_chain.get(main[0], 0) + 1

    for chain_id in cm.get_chains():
        assert cm.get_main_chain_member_count(chain_id) == counted_by_chain.get(
            chain_id, 0
        )
        chain = cm.get_chains()[chain_id]
        main_nodes = [
            node_id
            for node_id in chain
            if (main := cm.get_node_main_chain(node_id)) is not None
            and main[0] == chain_id
        ]
        assert [
            cm.get_main_chain_node(chain_id, position)
            for position in range(len(main_nodes))
        ] == main_nodes
        assert cm.get_main_chain_node(chain_id, len(main_nodes)) is None

    count_by_nodes = {
        tuple(chain): cm.get_main_chain_member_count(chain_id)
        for chain_id, chain in cm.get_chains().items()
    }
    assert count_by_nodes[("a1", "a2", "a3")] == 3
    assert count_by_nodes[("b1", "b2")] == 2
    assert count_by_nodes[("isolated",)] == 1
    assert cm.get_main_chain_member_count(999) == 0


def test_apply_link_returns_the_record_it_touched() -> None:
    """Re-applying a pair must return that pair's record, not the newest one."""
    cm = ChainManager()
    cm.build([], all_filenames={"a", "b", "c"})

    first = cm.apply_link("a", "b")
    cm.apply_link("b", "c")
    repeat = cm.apply_link("a", "b")

    history = cm.get_link_history()
    assert (repeat.winner, repeat.loser) == ("a", "b")
    assert repeat is history[0]
    assert first is history[0]
    assert len(history) == 2


def test_cascade_range_prefers_disjoint_reachability() -> None:
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "c", "filename_b": "d", "winner": "c"},
        {"filename_a": "x", "filename_b": "y", "winner": "x"},
        {"filename_a": "y", "filename_b": "z", "winner": "y"},
        {"filename_a": "z", "filename_b": "w", "winner": "z"},
    ]

    cm = _build_manager(comparisons, all_filenames={"a", "b", "c", "d", "x", "y", "z", "w"})

    assert min(cm.get_cascade_range("a", "x")) > min(cm.get_cascade_range("b", "c"))


def test_cascade_range_reports_both_outcomes() -> None:
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
    ]
    cm = _build_manager(comparisons, all_filenames={"a", "b", "c"})

    assert min(cm.get_cascade_range("b", "a")) == 0
    assert cm.get_cascade_range("b", "a") == (0, 2)


def test_cascade_range_respects_cap() -> None:
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
    ]
    cm = _build_manager(comparisons, all_filenames={"a", "b", "c"})
    cap = 1

    assert cm.get_cascade_range("b", "a", cap) == (0, 1)
    assert cm.get_cascade_range("b", "a", 0) == (0, 0)
    assert cm.get_cascade_range("b", "a", 100) == (0, 2)
    assert cm.get_cascade_range("b", "a", cap) == (0, 1)


def test_cascade_range_cap_uses_per_image_counts_for_contradiction_group() -> None:
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "c", "filename_b": "a", "winner": "c"},
        {"filename_a": "c", "filename_b": "d", "winner": "c"},
    ]
    cm = _build_manager(comparisons, all_filenames={"a", "b", "c", "d"})

    assert cm.get_cascade_range("d", "a") == (0, 2)
    assert cm.get_cascade_range("d", "a", 1) == (0, 1)


def test_cascade_range_cap_counts_facts_for_under_cap_recipients() -> None:
    chains: list[list[str]] = [
        ["a1", "a2", "a3", "a4", "a5", "a6", "a7", "a8"],
        ["b1", "b2", "b3"],
        ["c1", "c2"],
    ]
    comparisons: list[ComparisonRow] = [
        {"filename_a": better, "filename_b": worse, "winner": better}
        for chain in chains
        for better, worse in zip(chain, chain[1:])
    ]
    cm = _build_manager(
        comparisons, all_filenames={name for chain in chains for name in chain}
    )
    cap = 6

    assert cm.get_cascade_range("a6", "b2") == (3, 6)
    assert cm.get_cascade_range("a6", "b2", cap) == (3, 6)
    assert cm.get_cascade_range("a1", "b2") == (1, 8)
    assert cm.get_cascade_range("a1", "b2", cap) == (0, 7)
    assert cm.get_cascade_range("a1", "a8", cap) == (0, 0)


def test_cascade_range_cap_keeps_min_positive_for_nonextreme_over_cap_node() -> None:
    chain: list[str] = [f"v{index}" for index in range(20)]
    comparisons: list[ComparisonRow] = [
        {"filename_a": better, "filename_b": worse, "winner": better}
        for better, worse in zip(chain, chain[1:])
    ]
    cm = _build_manager(comparisons, all_filenames=set(chain) | {"z0", "z1"})

    assert cm.get_cascade_range("v5", "z0", 11) == (5, 14)


def test_main_chain_positions_are_indexed_once() -> None:
    images = ["a", "b", "c", "d"]
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "c", "filename_b": "d", "winner": "c"},
    ]

    cm = _build_manager(comparisons, all_filenames=set(images))

    assert [cm.get_node_main_position(name) for name in images] == [0, 1, 2, 3]


def test_same_path_uses_full_reachability() -> None:
    images = ["a", "b", "c", "d", "e", "f"]
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "c", "filename_b": "d", "winner": "c"},
        {"filename_a": "d", "filename_b": "e", "winner": "d"},
        {"filename_a": "e", "filename_b": "f", "winner": "e"},
    ]

    cm = _build_manager(comparisons, all_filenames=set(images))

    assert cm.are_in_same_path("a", "f") is True


def test_known_better_worse_counts_follow_transitive_reach() -> None:
    """Counts include implied wins and losses along the whole chain."""
    images = ["a", "b", "c", "d", "e"]
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "c", "filename_b": "d", "winner": "c"},
        {"filename_a": "d", "filename_b": "e", "winner": "d"},
    ]

    cm = _build_manager(comparisons, all_filenames=set(images))

    assert cm.get_node_known_better_count("a") == 0
    assert cm.get_node_known_worse_count("a") == 4
    assert cm.get_node_known_better_count("c") == 2
    assert cm.get_node_known_worse_count("c") == 2
    assert cm.get_node_known_better_count("e") == 4
    assert cm.get_node_known_worse_count("e") == 0


def test_known_counts_treat_contradiction_group_as_one_unit() -> None:
    """Cycle members share counts, never count each other, and each member of
    the group counts individually toward nodes outside the group."""
    images = ["a", "b", "c", "d"]
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "c", "filename_b": "a", "winner": "c"},
        {"filename_a": "c", "filename_b": "d", "winner": "c"},
    ]

    cm = _build_manager(comparisons, all_filenames=set(images))

    for member in ("a", "b", "c"):
        assert cm.get_node_known_better_count(member) == 0
        assert cm.get_node_known_worse_count(member) == 1
    assert cm.get_node_known_better_count("d") == 3
    assert cm.get_node_known_worse_count("d") == 0


def test_capped_known_counts_restrict_sources_to_cap() -> None:
    """Capped counts count only within-cap source groups, for a chosen cap."""
    images = ["a", "b", "c", "d", "e"]
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "c", "filename_b": "d", "winner": "c"},
        {"filename_a": "d", "filename_b": "e", "winner": "d"},
    ]

    cm = _build_manager(comparisons, all_filenames=set(images))

    # cap=2: only c (known 2/2) is within cap, so only facts about c count.
    capped_better, capped_worse = cm.get_capped_known_counts(2)
    assert capped_better == {"a": 0, "b": 0, "c": 0, "d": 1, "e": 1}
    assert capped_worse == {"a": 1, "b": 1, "c": 0, "d": 0, "e": 0}

    # cap covering every group reproduces the total known counts.
    capped_better, capped_worse = cm.get_capped_known_counts(4)
    for name in images:
        assert capped_better[name] == cm.get_node_known_better_count(name)
        assert capped_worse[name] == cm.get_node_known_worse_count(name)

    # cap=0: no source groups within cap; best node has no worse facts.
    capped_better, capped_worse = cm.get_capped_known_counts(0)
    assert capped_worse["a"] == 0
    assert all(value == 0 for value in capped_better.values())
    assert all(value == 0 for value in capped_worse.values())

    # Re-requesting an earlier cap recomputes correctly (single-entry cache).
    capped_better, capped_worse = cm.get_capped_known_counts(2)
    assert capped_worse["a"] == 1
    assert capped_better["e"] == 1


def test_real_data_performance() -> None:
    """Test ChainManager performance on real database data (~30K nodes, ~96K comparisons)."""
    logger.debug("Starting test_real_data_performance...")
    cm = ChainManager()

    comparisons, all_filenames = _load_real_data()
    logger.info(
        f"Loaded {len(comparisons)} comparisons, {len(all_filenames)} images from database"
    )

    start_time = time.perf_counter()
    cm.build(comparisons, all_filenames=all_filenames)
    end_time = time.perf_counter()

    elapsed = end_time - start_time
    logger.info(
        f"ChainManager.build processed {len(comparisons)} comparisons on {len(all_filenames)} nodes in {elapsed:.2f} seconds"
    )
    logger.info(
        f"Built {len(cm.get_chains())} chains, {cm.get_component_count()} components"
    )

    # Log chain stats
    chains = cm.get_chains()
    lengths = [len(c) for c in chains.values()]
    if lengths:
        logger.info(
            f"Chain lengths: min={min(lengths)}, max={max(lengths)}, avg={sum(lengths)/len(lengths):.1f}"
        )


def test_every_node_main_chain_is_longest_containing_chain() -> None:
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "a", "filename_b": "x", "winner": "a"},
        {"filename_a": "x", "filename_b": "c", "winner": "x"},
    ]
    cm = _build_manager(comparisons, all_filenames={"a", "b", "c", "x"})

    chains = list(cm.get_chains().values())
    for node in ("a", "b", "c", "x"):
        main = _main_chain(cm, node)
        longest = max(len(chain) for chain in chains if node in chain)
        assert len(main) == longest


def test_scc_member_main_chain_is_longest_containing_chain() -> None:
    comparisons: list[ComparisonRow] = [
        {"filename_a": "n0", "filename_b": "n1", "winner": "n0"},
        {"filename_a": "n1", "filename_b": "n0", "winner": "n1"},
        {"filename_a": "n2", "filename_b": "n3", "winner": "n2"},
        {"filename_a": "n3", "filename_b": "n0", "winner": "n3"},
    ]
    cm = _build_manager(comparisons, all_filenames={"n0", "n1", "n2", "n3"})

    chains = list(cm.get_chains().values())
    for node in ("n0", "n1", "n2", "n3"):
        main = _main_chain(cm, node)
        longest = max(len(chain) for chain in chains if node in chain)
        assert len(main) == longest


def test_chain_ids_sorted_by_length_descending() -> None:
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a1", "filename_b": "a2", "winner": "a1"},
        {"filename_a": "a2", "filename_b": "a3", "winner": "a2"},
        {"filename_a": "a3", "filename_b": "a4", "winner": "a3"},
        {"filename_a": "b1", "filename_b": "b2", "winner": "b1"},
        {"filename_a": "b2", "filename_b": "b3", "winner": "b2"},
    ]
    cm = _build_manager(comparisons, all_filenames={"a1", "a2", "a3", "a4", "b1", "b2", "b3"})

    chains = cm.get_chains()
    lengths = [len(chains[chain_id]) for chain_id in sorted(chains)]
    assert lengths == sorted(lengths, reverse=True)


def test_reachability_bits_match_are_in_same_path() -> None:
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "c", "filename_b": "d", "winner": "c"},
    ]
    cm = _build_manager(comparisons, all_filenames={"a", "b", "c", "d"})
    groups, better_bits, worse_bits = cm.get_reachability_bits()

    assert set(groups) == {"a", "b", "c", "d"}
    for first, second in (("a", "b"), ("b", "a"), ("a", "d"), ("d", "a")):
        first_group = groups[first]
        second_group = groups[second]
        actual = first_group == second_group or bool(
            better_bits[first_group] & (1 << second_group)
            or worse_bits[first_group] & (1 << second_group)
        )
        assert actual == cm.are_in_same_path(first, second)


def test_reachable_pair_mask_matches_are_in_same_path() -> None:
    comparisons: list[ComparisonRow] = [
        {"filename_a": "a", "filename_b": "b", "winner": "a"},
        {"filename_a": "b", "filename_b": "c", "winner": "b"},
        {"filename_a": "c", "filename_b": "d", "winner": "c"},
    ]
    cm = _build_manager(comparisons, all_filenames={"a", "b", "c", "d", "missing"})
    pairs = [
        ("a", "b"),
        ("b", "a"),
        ("a", "d"),
        ("d", "a"),
        ("a", "missing"),
    ]

    assert cm.reachable_pair_mask(pairs).tolist() == [
        cm.are_in_same_path(first, second) for first, second in pairs
    ]
