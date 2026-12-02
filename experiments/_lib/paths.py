from collections.abc import Mapping

from comfyui_image_scorer.infrastructure.persistence.path_handler import (
    resolve_image_path,
)


def image_path_for(filename: str, scores: Mapping[str, float]) -> str | None:
    path = resolve_image_path(filename, scores.get(filename))
    return str(path) if path is not None else None
