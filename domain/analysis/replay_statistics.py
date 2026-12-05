"""Replay aggregation for comparison-order stability analysis."""

from __future__ import annotations

from dataclasses import dataclass
import random

import numpy as np
from tqdm import tqdm

from .trueskill import Rating, public_score_from_rating, replay_ratings, trueskill_score_from_rating
from ..ports.repository import ComparisonRow


@dataclass(frozen=True)
class ReplayStatistics:
    public_scores: np.ndarray
    trueskill_scores: np.ndarray
    sigma_uncertainties: np.ndarray
    default_public_score: np.ndarray
    default_trueskill_score: np.ndarray
    default_sigma_uncertainty: np.ndarray
    per_image_mean_public: np.ndarray
    per_image_mean_trueskill: np.ndarray
    per_image_public_std: np.ndarray
    per_image_range_public: np.ndarray
    per_image_trueskill_std: np.ndarray
    per_image_range_trueskill: np.ndarray
    default_rank_public: np.ndarray
    per_image_uncertainty_mean: np.ndarray
    per_image_uncertainty_std: np.ndarray
    per_image_uncertainty_range: np.ndarray
    default_z_public: np.ndarray


def _rating_for_image(ratings: dict[str, tuple[Rating, int]], filename: str) -> Rating:
    if filename not in ratings:
        return Rating()
    return ratings[filename][0]


def replay_statistics(
    comparison_rows: list[ComparisonRow],
    filenames: list[str],
    replay_count: int,
    seed: int,
) -> ReplayStatistics:
    count = len(filenames)
    public_scores = np.empty((replay_count, count), dtype=np.float32)
    trueskill_scores = np.empty((replay_count, count), dtype=np.float32)
    sigma_uncertainties = np.empty((replay_count, count), dtype=np.float32)

    for replay_index in tqdm(range(replay_count), desc="random replays", unit="replay", delay=3):
        random.seed(seed + replay_index)
        ratings = replay_ratings(comparison_rows, order="random")
        replay_ratings_by_filename = {name: _rating_for_image(ratings, name) for name in filenames}
        public_scores[replay_index] = [public_score_from_rating(replay_ratings_by_filename[name]) for name in filenames]
        trueskill_scores[replay_index] = [trueskill_score_from_rating(replay_ratings_by_filename[name]) for name in filenames]
        sigma_uncertainties[replay_index] = [replay_ratings_by_filename[name].sigma_uncertainty for name in filenames]

    default_ratings = replay_ratings(comparison_rows, order="default")
    default_public_score = np.array([public_score_from_rating(_rating_for_image(default_ratings, name)) for name in filenames], dtype=np.float32)
    default_trueskill_score = np.array([trueskill_score_from_rating(_rating_for_image(default_ratings, name)) for name in filenames], dtype=np.float32)
    default_sigma_uncertainty = np.array([_rating_for_image(default_ratings, name).sigma_uncertainty for name in filenames], dtype=np.float32)

    per_image_mean_public = public_scores.mean(axis=0)
    per_image_mean_trueskill = trueskill_scores.mean(axis=0)
    per_image_public_std = public_scores.std(axis=0, ddof=1)
    per_image_range_public = public_scores.max(axis=0) - public_scores.min(axis=0)
    per_image_trueskill_std = trueskill_scores.std(axis=0, ddof=1)
    per_image_range_trueskill = trueskill_scores.max(axis=0) - trueskill_scores.min(axis=0)

    less_than_default: np.ndarray = np.asarray(
        np.sum(np.less(public_scores, default_public_score), axis=0), dtype=np.float64
    )
    equal_to_default: np.ndarray = np.asarray(
        np.sum(np.equal(public_scores, default_public_score), axis=0), dtype=np.float64
    )
    default_rank_public: np.ndarray = (
        less_than_default + (0.5 * equal_to_default)
    ) / replay_count

    per_image_uncertainty_mean = sigma_uncertainties.mean(axis=0)
    per_image_uncertainty_std = sigma_uncertainties.std(axis=0, ddof=1)
    per_image_uncertainty_range = sigma_uncertainties.max(axis=0) - sigma_uncertainties.min(axis=0)

    safe_public_std = np.where(per_image_public_std > 0.0, per_image_public_std, np.nan)
    default_z_public = (default_public_score - per_image_mean_public) / safe_public_std

    return ReplayStatistics(
        public_scores=public_scores,
        trueskill_scores=trueskill_scores,
        sigma_uncertainties=sigma_uncertainties,
        default_public_score=default_public_score,
        default_trueskill_score=default_trueskill_score,
        default_sigma_uncertainty=default_sigma_uncertainty,
        per_image_mean_public=per_image_mean_public,
        per_image_mean_trueskill=per_image_mean_trueskill,
        per_image_public_std=per_image_public_std,
        per_image_range_public=per_image_range_public,
        per_image_trueskill_std=per_image_trueskill_std,
        per_image_range_trueskill=per_image_range_trueskill,
        default_rank_public=default_rank_public,
        per_image_uncertainty_mean=per_image_uncertainty_mean,
        per_image_uncertainty_std=per_image_uncertainty_std,
        per_image_uncertainty_range=per_image_uncertainty_range,
        default_z_public=default_z_public,
    )
