from __future__ import annotations

from comfyui_image_scorer.domain.vectors.helpers import (
    flatten_entry,
    get_value_from_entry,
)


def test_flatten_entry_merges_custom_text_with_top_level_override() -> None:
    entry: dict[str, object] = {
        "custom_text": {"model": "inner-model", "steps": 20},
        "positive_prompt": "a prompt",
        "model": "outer-model",
    }

    flat = flatten_entry(entry)

    assert flat["model"] == "outer-model"
    assert flat["steps"] == 20
    assert flat["positive_prompt"] == "a prompt"


def test_get_value_from_entry_uses_alias_order_after_flattening() -> None:
    entry: dict[str, object] = {
        "custom_text": {"model": "inner-model", "lora": "inner-lora"},
        "positive_prompt": "a prompt",
    }

    assert get_value_from_entry(entry, "model", ["model_name", "model"]) == "inner-model"
    assert get_value_from_entry(entry, "lora", ["lora_name", "lora"]) == "inner-lora"
