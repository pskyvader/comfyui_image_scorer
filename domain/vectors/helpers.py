from __future__ import annotations

import time
from typing import cast

import numpy as np
import numpy.typing as npt


def l2_normalize_batch(vectors: npt.NDArray[np.float32]) -> npt.NDArray[np.float32]:
    _start = time.perf_counter()
    eps: float = 1e-12
    norms = np.linalg.norm(vectors, axis=1, keepdims=True).astype(np.float32)
    norms = np.maximum(norms, eps)
    return (vectors / norms).astype(np.float32)


def flatten_entry(entry: dict[str, object]) -> dict[str, object]:
    """Return companion metadata with custom_text fields and top-level keys merged."""
    flat: dict[str, object] = {}
    custom_text = entry.get("custom_text")
    if isinstance(custom_text, dict):
        flat.update(cast(dict[str, object], custom_text))
    flat.update(entry)
    return flat


def get_value_from_entry(
    entry: dict[str, object], name: str, alias: list[str] | None
) -> object | None:
    _start = time.perf_counter()
    custom_text = flatten_entry(entry)

    result: object | None = None
    if alias is not None and len(alias) > 0:
        for alias_name in alias:
            if alias_name in custom_text:
                result = custom_text[alias_name]
                break
        if result is None and name in custom_text:
            result = custom_text[name]
    elif name in custom_text:
        result = custom_text[name]

    return result
