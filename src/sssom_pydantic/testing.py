"""Utilities for testing."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from typing import TYPE_CHECKING, Any

import curies

from sssom_pydantic import SemanticMapping
from sssom_pydantic.api import mapping_to_sexpr_str

if TYPE_CHECKING:
    import unittest

__all__ = [
    "assert_semantic_mapping_equal",
    "assert_semantic_mapping_in",
    "assert_semantic_mapping_not_in",
    "assert_semantic_mappings_equal",
]


def assert_semantic_mapping_equal(
    test_case: unittest.TestCase,
    expected: SemanticMapping,
    actual: SemanticMapping | None,
    *,
    converter: curies.Converter | None = None,
    msg: str | None = None,
) -> None:
    """Assert two models are equal."""
    if actual is None:
        raise test_case.fail()

    if converter is not None:
        test_case.assertEqual(
            mapping_to_sexpr_str(expected, converter, _debug=True),
            mapping_to_sexpr_str(actual, converter, _debug=True),
        )

    parameters: dict[str, Any] = {
        "exclude_none": True,
        "exclude_unset": True,
        "exclude_defaults": True,
    }
    test_case.assertEqual(
        expected.predicate.curie, actual.predicate.curie, msg="predicate mismatch"
    )
    test_case.assertEqual(
        expected.subject_name,
        actual.subject_name,
        msg=f"subject name mismatch in {actual.predicate.curie} relation",
    )
    test_case.assertEqual(
        expected.predicate_name,
        actual.predicate_name,
        msg=f"predicate name mismatch in {actual.predicate.curie} relation",
    )
    test_case.assertEqual(
        expected.object_name,
        actual.object_name,
        msg=f"object name mismatch in {actual.predicate.curie} relation",
    )
    test_case.assertEqual(
        expected.model_dump(**parameters), actual.model_dump(**parameters), msg=msg
    )


def assert_semantic_mappings_equal(
    test_case: unittest.TestCase,
    expected: Sequence[SemanticMapping],
    actual: Iterable[SemanticMapping] | None,
) -> None:
    """Assert two lists of mappings are equal."""
    if actual is None:
        raise test_case.fail(msg="no mappings were given")
    test_case.assertEqual(list(expected), list(actual))


def assert_semantic_mapping_in(
    test_case: unittest.TestCase,
    mapping: SemanticMapping,
    mappings: Collection[SemanticMapping],
    *,
    converter: curies.Converter | None = None,
) -> None:
    """Assert the mapping is in the collection by s/o pair, triple, and optionally by hash."""
    test_case.assertIn((mapping.subject, mapping.object), {(m.subject, m.object) for m in mappings})
    test_case.assertIn(
        (mapping.subject, mapping.predicate, mapping.object),
        {(m.subject, m.predicate, m.object) for m in mappings},
    )
    if converter is not None:
        test_case.assertIn(
            mapping_to_sexpr_str(mapping, converter, _debug=True),
            {mapping_to_sexpr_str(m, converter, _debug=True) for m in mappings},
        )


def assert_semantic_mapping_not_in(
    test_case: unittest.TestCase,
    mapping: SemanticMapping,
    mappings: Collection[SemanticMapping],
    *,
    converter: curies.Converter | None = None,
) -> None:
    """Assert the mapping is not in the collection by s/o pair, triple, and optionally by hash."""
    so = mapping.subject, mapping.object
    test_case.assertNotIn(so, {(m.subject, m.object) for m in mappings})
    test_case.assertNotIn(
        (mapping.subject, mapping.predicate, mapping.object),
        {(m.subject, m.predicate, m.object) for m in mappings},
    )
    if converter is not None:
        test_case.assertNotIn(
            mapping_to_sexpr_str(mapping, converter, _debug=True),
            {mapping_to_sexpr_str(m, converter, _debug=True) for m in mappings},
        )
