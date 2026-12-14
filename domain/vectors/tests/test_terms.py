import pytest

from ..terms import (
    common_prompt_partials,
    extract_weight_from_paren,
    clean_term,
    filter_terms,
    deduplicate_terms,
    extract_terms,
)

# =================================================================
# ORIGINAL INTEGRATION TESTS
# =================================================================


long_text_test_list: list[tuple[str, list[tuple[str, float, int]]]] = []

long_text_test_list.append(
    ("(a fast car:1.2)", [("a fast car", 1.2, 0)]),
)

long_text_test_list.append(
    ("(red, blue:1.5)", [("red", 1.5, 0), ("blue", 1.5, 1)]),
)


long_text_test_list.append(
    (
        "(a very long phrase with multiple words:0.8)",
        [("a very long phrase with multiple words", 0.8, 0)],
    ),
)

long_text_test_list.append(
    (
        "(  a very long phrase with multiple words  :  0.8  )",
        [("a very long phrase with multiple words", 0.8, 0)],
    ),
)

long_text_test_list.append(
    (
        "a phrase with commas, and (different weights:1.0) in same (sentence)",
        [
            ("a phrase with commas", 1.0, 0),
            ("and", 1.0, 1),
            ("different weights", 1.0, 2),
            ("in same", 1.0, 3),
            ("sentence", 1.1, 4),
        ],
    ),
)

long_text_test_list.append(
    (
        "a very long phrase with multiple words and no parentheses",
        [("a very long phrase with multiple words and no parentheses", 1.0, 0)],
    )
)

long_text_test_list.append(
    (
        "a phrase with connectors and separators but no parenthesis",
        [
            ("a phrase with connectors and separators", 1.0, 0),
            ("no parenthesis", 1.0, 1),
        ],
    )
)

long_text_test_list.append(
    (
        "connectors, separators and no pharentesis but  example and spaces",
        [
            ("connectors", 1.0, 0),
            ("separators and no pharentesis", 1.0, 1),
            ("example and spaces", 1.0, 2),
        ],
    )
)

long_text_test_list.append(
    (
        "(nested (parentheses (with many) weights))",
        [
            ("nested", 1.1, 0),
            ("parentheses", 1.1**2, 1),
            ("with many", 1.1**3, 2),
            ("weights", 1.1**2, 3),
        ],
    )
)

long_text_test_list.append(
    (
        "(nested connectors and conn (and cont) and connector but sep if not)",
        [
            ("nested connectors and conn", 1.1, 0),
            ("and cont", 1.1**2, 1),
            ("and connector", 1.1, 2),
            ("sep if", 1.1, 3),
        ],
    )
)


@pytest.mark.parametrize("input_text, expected_output", long_text_test_list)
def test_extract_terms_variations(
    input_text: str, expected_output: list[tuple[str, float, int]]
):
    assert extract_terms(input_text).terms == expected_output


def test_custom_splitters():
    # removed comma from splitters, now it should be treated like any regular character
    text = "term1, term2 but term3 not term4"
    expected = [("term1, term2", 1.0, 0), ("term3", 1.0, 1), ("term4", 1.0, 2)]
    assert extract_terms(text, splitters=("but", "not")).terms == expected


def test_custom_connectors():
    # added "but" to connectors, now it should be kept as a term
    text = "term1 and term2 but term3 not term4"
    expected = [("term1 and term2 but term3", 1.0, 0), ("term4", 1.0, 1)]
    assert (
        extract_terms(text, connectors=("and", "but"), splitters=("not",)).terms == expected
    )


# =================================================================
# NEW UNIT TESTS FOR INDIVIDUAL FUNCTIONS
# =================================================================


# --- clean_term ---
@pytest.mark.parametrize(
    "input_term, expected",
    [
        ("  Term  ", "term"),
        ("Clean\\ing", "cleaning"),
        ("Weight:1.5", "weight"),
        ("Extra   Spaces", "extra spaces"),
        ("[brackets]!", "brackets"),
        ("|pipe|", "pipe"),
    ],
)
def test_clean_term(input_term: str, expected: str):
    """Verifies that strings are normalized correctly."""
    assert clean_term(input_term) == expected


# --- deduplicate_terms ---
def test_deduplicate_terms_logic():
    """Verifies that the highest weight is kept for duplicate terms."""
    input_data = [("apple", 1.0, 0), ("orange", 1.2, 1), ("apple", 1.5, 2)]
    result, _ = deduplicate_terms(input_data)
    result_dict = {t: w for t, w, _ in result}
    assert result_dict["apple"] == 1.5
    assert result_dict["orange"] == 1.2
    assert len(result_dict) == 2


# --- filter_terms ---
def test_filter_terms_with_connectors():
    """Verifies stop-words are removed unless they are in connectors/splitters."""
    connectors = {"and"}
    splitters = {","}
    input_terms = [("the", 1.0, 0), ("and", 1.0, 1), ("car", 1.0, 2), ("a", 1.0, 3)]

    kept, _ = filter_terms(input_terms, connectors, splitters)
    kept_terms = [t[0] for t in kept]
    assert "and" in kept_terms
    assert "car" in kept_terms
    assert "the" not in kept_terms
    assert "a" not in kept_terms


# --- extract_weight_from_paren ---
@pytest.mark.parametrize(
    "text, expected",
    [
        ("(simple:1.5)", ("simple", 1.5)),
        ("(no_colon)", ("no_colon", 1.1)),
        ("(phrase with spaces:0.8)", ("phrase with spaces", 0.8)),
    ],
)
def test_extract_weight_from_paren(text: str, expected: tuple[str, float]):
    """Verifies weight extraction from parenthetical strings."""
    assert extract_weight_from_paren(text) == expected


# --- common_prompt_partials ---
def _parts_by_name(result: list[tuple[str, float, float]]) -> dict[str, tuple[float, float]]:
    return {part: (low, high) for part, low, high in result}


def test_common_prompt_partials_shared_phrase():
    result = common_prompt_partials(
        [[("woman in red dress", 1.0)], [("woman in red hat", 1.2)]],
        set(),
    )
    parts = _parts_by_name(result)
    assert parts["woman in red"] == (1.0, 1.2)
    assert all(
        part not in longer
        for part, _low, _high in result
        for longer, _l, _h in result
        if longer != part
    )


def test_common_prompt_partials_subword_match():
    result = common_prompt_partials(
        [[("short skirt", 1.0)], [("wearing a miniskirt", 1.0)]],
        set(),
    )
    assert _parts_by_name(result)["skirt"] == (1.0, 1.0)


def test_common_prompt_partials_single_word_and_three_images():
    result = common_prompt_partials(
        [
            [("red dress", 1.0), ("forest", 1.0)],
            [("dark red", 1.1), ("forest path", 1.0)],
            [("red shoes", 0.9), ("deep forest", 1.0)],
        ],
        set(),
    )
    parts = _parts_by_name(result)
    assert parts["red"] == (0.9, 1.1)
    assert parts["forest"] == (1.0, 1.0)


def test_common_prompt_partials_requires_all_images():
    result = common_prompt_partials(
        [
            [("shared phrase here", 1.0)],
            [("shared phrase here", 1.0)],
            [("something else entirely", 1.0)],
        ],
        set(),
    )
    assert "shared phrase" not in _parts_by_name(result)
    assert result == []


def test_common_prompt_partials_excludes_exact_term_fragments():
    result = common_prompt_partials(
        [[("forest", 1.0)], [("forest", 1.2)]],
        {"forest"},
    )
    assert result == []


def test_common_prompt_partials_excludes_stopword_only_fragments():
    result = common_prompt_partials(
        [[("cat in a hat", 1.0)], [("dog in a coat", 1.0)]],
        set(),
    )
    assert result == []


def test_common_prompt_partials_min_length_and_empty_inputs():
    result = common_prompt_partials(
        [[("cat", 1.0)], [("cats", 1.0)]],
        set(),
    )
    assert _parts_by_name(result)["cat"] == (1.0, 1.0)
    assert common_prompt_partials([[("cat", 1.0)]], set()) == []
    assert common_prompt_partials([[], [("cat", 1.0)]], set()) == []
