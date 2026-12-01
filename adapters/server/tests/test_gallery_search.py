from __future__ import annotations

import json
from types import SimpleNamespace
from typing import cast

from flask import Flask

from comfyui_image_scorer.adapters.server.deps import ServerDeps
from comfyui_image_scorer.adapters.server.endpoints.gallery import (
    SearchTerm,
    _expression_matches,
    register_gallery_routes,
)


def test_expression_uses_and_precedence_and_forced_model_or() -> None:
    terms = [
        SearchTerm(kind="prompt", term="person", min_weight=0.9, max_weight=1.1),
        SearchTerm(kind="prompt", term="forest", min_weight=1.0, max_weight=1.0),
        SearchTerm(kind="prompt", term="cyberpunk", min_weight=0.0, max_weight=2.0, connector="or"),
        SearchTerm(kind="model", term="model1", min_weight=0.0, max_weight=2.0, connector="and"),
        SearchTerm(kind="model", term="model2", min_weight=0.0, max_weight=2.0, connector="and"),
    ]

    assert _expression_matches([True, True, False, False, True], terms)
    assert not _expression_matches([False, True, False, False, False], terms)
    assert _expression_matches([False, True, True, False, False], terms)
    assert not _expression_matches([False, False, False, False, False], terms)


def test_search_term_validates_weight_range() -> None:
    import pytest

    with pytest.raises(ValueError):
        SearchTerm(kind="prompt", term="x", min_weight=2.0, max_weight=1.0)


def test_list_images_uses_normalized_parameter_lookup() -> None:
    app = Flask(__name__)
    nodes = [
        SimpleNamespace(
            score=0.9,
            data={
                "filename": "match.png",
                "score": 0.9,
                "comparison_count": 4,
                "prompt_tags": "person, forest",
            },
        ),
        SimpleNamespace(
            score=0.4,
            data={
                "filename": "miss.png",
                "score": 0.4,
                "comparison_count": 1,
                "prompt_tags": "forest",
            },
        ),
    ]

    def find_images(name: str, kind: str, low: float, high: float) -> set[str]:
        if name == "person" and kind == "prompt" and low <= 1.0 <= high:
            return {"match.png"}
        return set()

    def no_parameters(kind: str, prefix: str) -> list[dict[str, object]]:
        del kind, prefix
        return []

    deps = cast(
        ServerDeps,
        SimpleNamespace(
            graph=SimpleNamespace(
                get_all_nodes=lambda: nodes,
                find_images_for_parameter=find_images,
                list_parameters=no_parameters,
            )
        ),
    )
    register_gallery_routes(app, deps)

    filters = {
        "terms": [
            {"kind": "prompt", "term": "person", "min_weight": 0.9, "max_weight": 1.1}
        ]
    }
    with app.test_client() as client:
        response = client.get(
            "/api/gallery/images",
            query_string={"filters": json.dumps(filters)},
        )

    assert response.status_code == 200
    assert [item["filename"] for item in response.get_json()["images"]] == ["match.png"]


def test_prompt_search_falls_back_to_prompt_tags_before_rebuild() -> None:
    app = Flask(__name__)
    nodes = [
        SimpleNamespace(
            score=0.8,
            data={
                "filename": "tagged.png",
                "score": 0.8,
                "comparison_count": 2,
                "prompt_tags": "person, forest",
            },
        )
    ]

    def empty_sets(name: str, kind: str, low: float, high: float) -> set[str]:
        del name, kind, low, high
        return set()

    def empty_parameters(kind: str, prefix: str) -> list[dict[str, object]]:
        del kind, prefix
        return []

    deps = cast(
        ServerDeps,
        SimpleNamespace(
            graph=SimpleNamespace(
                get_all_nodes=lambda: nodes,
                find_images_for_parameter=empty_sets,
                list_parameters=empty_parameters,
            )
        ),
    )
    register_gallery_routes(app, deps)

    filters = {"terms": [{"kind": "prompt", "term": "forest"}]}
    with app.test_client() as client:
        response = client.get(
            "/api/gallery/images",
            query_string={"filters": json.dumps(filters)},
        )

    assert response.status_code == 200
    assert [item["filename"] for item in response.get_json()["images"]] == ["tagged.png"]


def test_options_endpoint_reads_parameter_table() -> None:
    app = Flask(__name__)

    def options(kind: str, prefix: str) -> list[dict[str, object]]:
        del prefix
        return [
            {"id": 1, "name": "modelA", "type": kind},
            {"id": 2, "name": "modelB", "type": kind},
        ]

    deps = cast(
        ServerDeps,
        SimpleNamespace(graph=SimpleNamespace(list_parameters=options)),
    )
    register_gallery_routes(app, deps)

    with app.test_client() as client:
        response = client.get("/api/gallery/options?kind=model&prefix=mod")

    assert response.status_code == 200
    assert response.get_json()["options"] == ["modelA", "modelB"]
