from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from textwrap import wrap

import numpy as np
from tqdm import tqdm

from comfyui_image_scorer.domain.comparison.comparison_recorder import (
    update_scores_after_comparison,
)
from comfyui_image_scorer.domain.graph.chain_manager import ChainManager
from comfyui_image_scorer.domain.graph.node_proxy import NodeProxy
from comfyui_image_scorer.domain.ports.repository import ImageRow
from comfyui_image_scorer.infrastructure.persistence.comparisons_repository import (
    add_comparison,
)
from comfyui_image_scorer.infrastructure.persistence.images_repository import (
    update_image_rating_state,
)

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


def drop_reachable_pairs(
    pairs: Sequence[tuple[NodeProxy, NodeProxy]],
    chain: ChainManager,
) -> tuple[list[tuple[NodeProxy, NodeProxy]], int]:
    group_of, better_bits, worse_bits = chain.get_reachability_bits()
    group_count = len(better_bits)
    byte_width = (group_count + 7) // 8
    packed = np.zeros((group_count, byte_width), dtype=np.uint8)
    with tqdm(
        range(group_count), desc="Packing reachability", unit="group", delay=3
    ) as bar:
        for group in bar:
            bits = better_bits[group] | worse_bits[group]
            packed[group] = np.frombuffer(
                bits.to_bytes(byte_width, "little"), dtype=np.uint8
            )

    indices = np.fromiter(
        (group_of.get(node.filename, -1) for pair in pairs for node in pair),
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
            (packed[first[known], words] & masks) != 0
        )
    remaining = [pair for pair, blocked in zip(pairs, reachable) if not blocked]
    return remaining, int(reachable.sum())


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
        titles.append(f"WINNER\n{wrapped_winner}\nscore {winner.score:.3f}")
        titles.append(f"LOSER\n{wrapped_loser}\nscore {loser.score:.3f}")
    return titles


def add_pairs(
    pairs: Sequence[tuple[NodeProxy, NodeProxy]],
    preview: bool,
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
            identifier = add_comparison(
                filename_a=loser.filename,
                filename_b=winner.filename,
                winner=winner.filename,
                timestamp=timestamp,
            )
            if identifier:
                winner_row: ImageRow = winner.data
                loser_row: ImageRow = loser.data
                winner_row, loser_row = update_scores_after_comparison(
                    winner_row, loser_row
                )
                update_image_rating_state(
                    filename=winner.filename,
                    score=float(winner_row["score"]),
                    rating_mu=float(winner_row["rating_mu"]),
                    rating_sigma=float(winner_row["rating_sigma"]),
                    comparison_count=int(winner_row["comparison_count"]),
                    touch_timestamp=True,
                )
                update_image_rating_state(
                    filename=loser.filename,
                    score=float(loser_row["score"]),
                    rating_mu=float(loser_row["rating_mu"]),
                    rating_sigma=float(loser_row["rating_sigma"]),
                    comparison_count=int(loser_row["comparison_count"]),
                    touch_timestamp=True,
                )
                added += 1
            bar.update(1)
    return added if not preview else 0
