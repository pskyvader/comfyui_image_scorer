from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from ...core.io.serialization import extract_prompt_tags
from ...domain.analysis.trueskill import public_score_from_rating, replay_ratings
from ...domain.ports.loading import TrainingLoader
from ...domain.ports.repository import ComparisonRow
from .row_fields import as_weight_map, strongest


@dataclass(frozen=True)
class ExperimentContext:
    """One scored image set with the sidecar values the analyses share."""

    scores: dict[str, float]
    comparison_counts: dict[str, int]
    rule_scores: dict[str, float]
    prompt_tags: dict[str, str]
    negative_prompts: dict[str, str]
    model_of: dict[str, str]
    comparison_rows: list[ComparisonRow]


def load_experiment_context(
    loader: TrainingLoader,
    text_rows: Callable[[], Iterator[dict[str, Any]]],
    min_comparisons: int,
) -> ExperimentContext:
    comparison_rows = loader.load_comparison_rows()
    replayed = replay_ratings(comparison_rows, order="default")
    scores = {
        filename: public_score_from_rating(rating)
        for filename, (rating, _count) in replayed.items()
    }
    counts = {
        filename: count for filename, (_rating, count) in replayed.items()
    }
    rule = loader.load_comparison_rule(min_comparisons)
    rule_scores = (
        {filename: value for filename, (value, _count) in rule.items()}
        if rule
        else {}
    )

    prompt_tags: dict[str, str] = {}
    negative_prompts: dict[str, str] = {}
    model_of: dict[str, str] = {}
    for row in text_rows():
        filename, payload = next(iter(row.items()))
        name = str(filename)
        if name not in scores:
            continue
        prompt = extract_prompt_tags(payload)
        if prompt:
            prompt_tags[name] = prompt
        negative = payload.get("negative_prompt")
        if isinstance(negative, str) and negative:
            negative_prompts[name] = negative
        weights = payload.get("model")
        if isinstance(weights, (str, dict)):
            model, _strength = strongest(as_weight_map(weights))
            if model:
                model_of[name] = model

    return ExperimentContext(
        scores=scores,
        comparison_counts=counts,
        rule_scores=rule_scores,
        prompt_tags=prompt_tags,
        negative_prompts=negative_prompts,
        model_of=model_of,
        comparison_rows=comparison_rows,
    )
