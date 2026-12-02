from __future__ import annotations

import json
from types import SimpleNamespace
from typing import cast

from flask import Flask

from comfyui_image_scorer.adapters.server.deps import ServerDeps
from comfyui_image_scorer.adapters.server.endpoints.gallery import (
    SearchTerm,
    _combine,
    register_gallery_routes,
)


def test_combine_uses_and_precedence() -> None:
    # a and b or c  =>  (a and b) or c
    assert _combine([True, True, False], ["and", "and", "or"])
    assert not _combine([True, False, False], ["and", "and", "or"])
    assert _combine([False, False, True], ["and", "and", "or"])

    # a or b or c and d or e and f  =>  a or b or (c and d) or (e and f)
    matches = [False, False, True, True, False, True]
    connectors = ["or", "or", "and", "or", "and", "or"]
    assert _combine(matches, connectors)
    assert not _combine([False, False, True, False, False, False], connectors)


def test_search_term_validates_weight_range() -> None:
    import pytest

    with pytest.raises(ValueError):
        SearchTerm(kind="prompt", term="x", min_weight=2.0, max_weight=1.0)

    negative = SearchTerm(
        kind="lora", term="x", min_weight=-3.0, max_weight=-0.35
    )
    assert negative.min_weight == -3.0
    assert negative.max_weight == -0.35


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


def test_grouped_search_uses_inner_and_precedence_then_group_or() -> None:
    app = Flask(__name__)
    nodes = [
        SimpleNamespace(
            score=0.5,
            data={"filename": f"{name}.png", "score": 0.5, "comparison_count": 0, "prompt_tags": ""},
        )
        for name in ("a", "b", "c")
    ]
    sets = {
        "person": {"a.png", "b.png"},
        "forest": {"a.png", "c.png"},
        "cyberpunk": {"b.png"},
    }

    def find_images(name: str, kind: str, low: float, high: float) -> set[str]:
        del kind, low, high
        return sets.get(name, set())

    deps = cast(
        ServerDeps,
        SimpleNamespace(
            graph=SimpleNamespace(get_all_nodes=lambda: nodes, find_images_for_parameter=find_images)
        ),
    )
    register_gallery_routes(app, deps)

    filters = {
        "groups": [
            {
                "connector": "and",
                "terms": [
                    {"kind": "prompt", "term": "person", "connector": "and"},
                    {"kind": "prompt", "term": "forest", "connector": "and"},
                ],
            },
            {
                "connector": "or",
                "terms": [{"kind": "prompt", "term": "cyberpunk"}],
            },
        ]
    }
    with app.test_client() as client:
        response = client.get("/api/gallery/images", query_string={"filters": json.dumps(filters)})

    assert response.status_code == 200
    assert [item["filename"] for item in response.get_json()["images"]] == ["a.png", "b.png"]


def test_grouped_search_supports_negated_terms() -> None:
    app = Flask(__name__)
    nodes = [
        SimpleNamespace(
            score=0.5,
            data={"filename": f"{name}.png", "score": 0.5, "comparison_count": 0, "prompt_tags": ""},
        )
        for name in ("a", "b", "c")
    ]
    sets = {
        "person": {"a.png", "b.png"},
        "forest": {"a.png", "c.png"},
        "cyberpunk": {"b.png"},
    }

    def find_images(name: str, kind: str, low: float, high: float) -> set[str]:
        del kind, low, high
        return sets.get(name, set())

    deps = cast(
        ServerDeps,
        SimpleNamespace(
            graph=SimpleNamespace(get_all_nodes=lambda: nodes, find_images_for_parameter=find_images)
        ),
    )
    register_gallery_routes(app, deps)

    filters = {
        "groups": [
            {
                "connector": "and",
                "terms": [
                    {"kind": "prompt", "term": "person", "connector": "and"},
                    {"kind": "prompt", "term": "forest", "connector": "and"},
                    {"kind": "prompt", "term": "cyberpunk", "connector": "and", "negate": True},
                ],
            }
        ]
    }
    with app.test_client() as client:
        response = client.get("/api/gallery/images", query_string={"filters": json.dumps(filters)})

    assert response.status_code == 200
    assert [item["filename"] for item in response.get_json()["images"]] == ["a.png"]


def test_common_properties_endpoint_returns_shared_data() -> None:
    app = Flask(__name__)
    expected = {
        "files": 2,
        "parameters": [{"name": "m1", "type": "model", "min_weight": 1.0, "max_weight": 1.0}],
        "metadata": {"steps": 20},
    }
    deps = cast(
        ServerDeps,
        SimpleNamespace(
            pairing_processor=SimpleNamespace(
                describe_common_properties=lambda _files: expected
            )
        ),
    )
    register_gallery_routes(app, deps)

    with app.test_client() as client:
        response = client.post("/api/gallery/common", json={"files": ["a.png", "b.png"]})

    assert response.status_code == 200
    assert response.get_json() == expected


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
