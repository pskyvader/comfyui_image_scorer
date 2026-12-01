from __future__ import annotations

from collections import deque
from threading import Lock
from types import SimpleNamespace
from typing import cast

from flask import Flask

from comfyui_image_scorer.adapters.server.deps import ServerDeps
from comfyui_image_scorer.adapters.server.endpoints.comparison import (
    register_ranking_routes,
)


def _app_with_recent(files: list[str]) -> Flask:
    app = Flask(__name__)
    register_ranking_routes(app, cast(ServerDeps, SimpleNamespace()))
    app.extensions["pairing_processor"] = SimpleNamespace(
        recent_lock=Lock(),
        recent_images=deque(files),
    )
    return app


def _recent(app: Flask) -> list[str]:
    return list(app.extensions["pairing_processor"].recent_images)


def test_skip_keeps_named_image_and_frees_its_pair() -> None:
    app = _app_with_recent(["left.png", "right.png", "third.png"])

    with app.test_client() as client:
        response = client.post(
            "/api/ranking/skip",
            json={"filename": "left.png", "free_filename": "right.png"},
        )

    assert response.status_code == 200
    assert _recent(app) == ["left.png", "third.png"]


def test_skip_without_free_filename_keeps_legacy_behavior() -> None:
    app = _app_with_recent(["left.png", "third.png"])

    with app.test_client() as client:
        response = client.post(
            "/api/ranking/skip",
            json={"filename": "right.png"},
        )

    assert response.status_code == 200
    assert _recent(app) == ["left.png", "third.png", "right.png"]
