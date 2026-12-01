"""Normalized parameter repository behavior over a throwaway database."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest

from comfyui_image_scorer.domain.ports.repository import ParameterLink
from comfyui_image_scorer.infrastructure.persistence import (
    database,
    images_repository,
    parameters_repository,
)


@pytest.fixture
def temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    db_file = tmp_path / "cache.db"
    monkeypatch.setattr(database, "cache_file", str(db_file))
    database.init_database()
    yield db_file


def _seed(filename: str) -> None:
    images_repository.add_image(
        filename=filename,
        score=0.5,
        comparison_count=0,
        prompt_tags=None,
        rating_mu=0.0,
        rating_sigma=0.0,
        added_at=100.0,
    )


@pytest.mark.usefixtures("temp_db")
def test_set_image_parameters_is_idempotent_and_searchable() -> None:
    _seed("a.png")
    links: list[ParameterLink] = [
        ("person", "prompt", 1.0),
        ("forest", "prompt", 1.2),
        ("model1", "model", 1.0),
        ("lora1", "lora", 0.8),
    ]

    assert parameters_repository.set_image_parameters("a.png", links)
    assert parameters_repository.set_image_parameters("a.png", links)
    assert len(parameters_repository.list_image_parameters("a.png")) == 4

    assert parameters_repository.find_images_for_parameter(
        "pers", "prompt", 0.9, 1.1
    ) == {"a.png"}
    assert (
        parameters_repository.find_images_for_parameter("pers", "prompt", 1.1, 1.5)
        == set()
    )
    assert parameters_repository.find_images_for_parameter(
        "model1", "model", 0.0, 2.0
    ) == {"a.png"}


@pytest.mark.usefixtures("temp_db")
def test_replacing_parameters_removes_old_links() -> None:
    _seed("b.png")
    parameters_repository.set_image_parameters("b.png", [("old", "prompt", 1.0)])
    parameters_repository.set_image_parameters("b.png", [("new", "prompt", 1.0)])

    assert parameters_repository.find_images_for_parameter(
        "old", "prompt", 0.0, 2.0
    ) == set()
    assert parameters_repository.find_images_for_parameter(
        "new", "prompt", 0.0, 2.0
    ) == {"b.png"}


@pytest.mark.usefixtures("temp_db")
def test_options_can_be_filtered_by_type_and_prefix() -> None:
    _seed("c.png")
    parameters_repository.set_image_parameters(
        "c.png",
        [
            ("portrait", "prompt", 1.0),
            ("modelA", "model", 1.0),
            ("modelB", "model", 1.0),
            ("loraA", "lora", 0.5),
        ],
    )

    assert [row["name"] for row in parameters_repository.list_parameters("model")] == [
        "modelA",
        "modelB",
    ]
    assert [
        row["name"] for row in parameters_repository.list_parameters("model", "modE")
    ] == ["modelA", "modelB"]
