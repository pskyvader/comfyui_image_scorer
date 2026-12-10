"""LightGBM hyperparameter grid shared by model training and HPO.

The grid lives here so both the infrastructure trainer and the application
HPO loop can import it without depending on each other.
"""

from __future__ import annotations

import random
from typing import TypedDict, Union
from types import MappingProxyType


class GridCell(TypedDict):
    """One hyperparameter cell: kind, bounds, and mutation controls."""

    type: str
    min: Union[int, float]
    max: Union[int, float]
    step: float
    random: float


# step is relative percentage for float/int types
grid_base: MappingProxyType[str, GridCell] = MappingProxyType({
    "learning_rate": {
        # Purpose: Shrinks the contribution of each tree by learning_rate. Controls how fast the model learns.
        # Speed: Lower values slow down training significantly as more trees (n_estimators) are needed to reach convergence.
        "type": "float",
        "min": 0.001,
        "max": 0.5,
        "step": 0.1,
        "random": 0.01,
    },
    "n_estimators": {
        # Purpose: Number of boosting iterations (trees) to fit.
        # Speed: Training time increases linearly with n_estimators.
        "type": "int",
        "min": 10,
        "max": 2000,
        "step": 0.1,
        "random": 0.01,
    },
    "num_leaves": {
        # Purpose: Maximum number of leaves in one tree. Main parameter to control model complexity.
        # Speed: Higher values decrease training speed and increase memory usage.
        "type": "int",
        "min": 2,
        "max": 1024,
        "step": 0.1,
        "random": 0.01,
    },
    "max_depth": {
        # Purpose: Maximum depth of a tree. Limits the complexity of the model.
        # Speed: Deeper trees take longer to build.
        "type": "int",
        "min": 1,
        "max": 120,
        "step": 0.1,
        "random": 0.01,
    },
    "min_child_samples": {
        # Purpose: Minimum number of data points needed in a leaf. Helps prevent overfitting.
        # Speed: no significant impact.
        "type": "int",
        "min": 1,
        "max": 400,
        "step": 0.1,
        "random": 0.01,
    },
    "reg_alpha": {
        # Purpose: L1 regularization term on weights. Increases sparsity (sets some weights to exactly zero).
        # Speed: No significant impact on speed.
        # Starting at zero: A good first non-zero step is around 0.1 or 0.01.
        "type": "float",
        "min": 0.0,
        "max": 20.0,
        "step": 0.1,
        "random": 0.01,
    },
    "reg_lambda": {
        # Purpose: L2 regularization term on weights. Penalizes large weights to reduce overfitting.
        # Speed: No significant impact on speed.
        # Starting at zero: A good first non-zero step is around 0.1 or 0.01.
        "type": "float",
        "min": 0.0,
        "max": 20.0,
        "step": 0.1,
        "random": 0.01,
    },
    "subsample": {
        # Purpose: Fraction of data samples used for each iteration (tree).
        # Speed: Lower values speed up training since less data is processed per iteration.
        "type": "float",
        "min": 0.1,
        "max": 0.99,
        "step": 0.1,
        "random": 0.01,
    },
    "colsample_bytree": {
        # Purpose: Fraction of features (columns) randomly selected for each iteration (tree). It uses a different random subset of columns for each tree.
        # Speed: Lower values speed up training significantly if there are many features.
        "type": "float",
        "min": 0.1,
        "max": 1.0,
        "step": 0.1,
        "random": 0.01,
    },
    "min_split_gain": {
        # Purpose: Minimum loss reduction required to make a further partition on a leaf node.
        # Speed: Can improve speed by pruning the tree early (similar to max_depth).
        # Starting at zero: A good first non-zero step is around 0.1 or 0.01.
        "type": "float",
        "min": 0.05,
        "max": 0.5,
        "step": 0.1,
        "random": 0.01,
    },
    "early_stopping_rounds": {
        # Purpose: Stops training if the validation score doesn't improve for this many rounds.
        # Speed: Can drastically reduce training time by stopping early when convergence is reached.
        "type": "int",
        "min": 5,
        "max": 200,
        "step": 0.1,
        "random": 0.01,
    },
    "test_size": {
        # Purpose: Minimum loss reduction required to make a further partition on a leaf node.
        # Speed: Can improve speed by pruning the tree early (similar to max_depth).
        # Starting at zero: A good first non-zero step is around 0.1 or 0.01.
        "type": "float",
        "min": 0.001,
        "max": 0.99,
        "step": 0.1,
        "random": 0.01,
    },
})


# Restoration note: the removed random-mutation condition was
# `if random.random() < cell["random"]` (replace v with a random grid value); the
# candidate-set alternatives were `{(higher), (lower)}` and, for floats,
# `{float(higher), float(v), float(lower)}`. The live candidate construction in
# around() always randomizes v and includes the current value, superseding them.
def around(label: str, val: Union[int, float, None]) -> list[Union[int, float]]:
    cell = grid_base[label]
    if cell["type"] not in ("int", "float"):
        raise ValueError(f"Unsupported type for grid search cell: {cell['type']}")
    if val is None:
        raise ValueError(f"Value for grid search cell '{label}' is None")

    # Check base value is within limits and of correct type
    vmin, vmax = cell["min"], cell["max"]
    if cell["type"] == "int":
        v = int(max(vmin, min(vmax, val)))
    else:
        v = float(max(vmin, min(vmax, val)))

    lower = max(v * (1 - cell["step"]), vmin + cell["step"] / 10 if vmin == 0 else vmin)
    higher = min(v * (1 + cell["step"]), vmax)

    if cell["type"] == "int":
        v = int(random.randint(int(vmin), int(vmax)))
    else:
        v = float(random.uniform(vmin, vmax))

    result: list[Union[int, float]] = []
    candidates: set[Union[int, float]] = set()
    if cell["type"] == "int":
        higher = int(higher)
        lower = int(lower)

        v = int(v)
        if v == lower and v > vmin:
            lower -= 1

        if v == higher and v < vmax:
            higher += 1

        # Uniqueness: Use set to dedup, then sort
        candidates = {(higher), (v), (lower)}
    if cell["type"] == "float":
        candidates = {float(higher), float(lower)}
        v_float = v
        v = int(v)
        if v == lower and v > vmin:
            lower -= 1

        if v == higher and v < vmax:
            higher += 1

        # Uniqueness: Use set to dedup, then sort
        candidates = {(higher), (v_float), (lower)}
    result = sorted(list(candidates), reverse=False)
    # Final check
    result = [x for x in result if vmin <= x <= vmax]

    if not result:
        result = [v]

    return result
