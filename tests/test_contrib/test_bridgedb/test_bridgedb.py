"""Test importing BridgeDB."""

import tempfile
import unittest
from pathlib import Path

from curies import NamableReference
from curies.vocabulary import has_dbxref, manual_mapping_curation, unspecified_matching_process

from sssom_pydantic import MappingSet, SemanticMapping
from sssom_pydantic.contrib.bridgedb import from_bridgedb, to_bridgedb
from sssom_pydantic.testing import (
    assert_semantic_mapping_in,
    assert_semantic_mapping_not_in,
)

HERE = Path(__file__).parent.resolve()
V4_PATH = HERE.joinpath("aminoacids_duckdb_db4.bridge")

subject = NamableReference.from_curie("wikidata:Q100980887", name="ornaline")
obj = NamableReference.from_curie("CHEBI:133921")


class TestImportBridgeDb(unittest.TestCase):
    """Test importing BridgeDB."""

    def test_from_bridgedb(self) -> None:
        """Test importing from BridgeDB v4."""
        mappings, _metadata = from_bridgedb(V4_PATH)

        assert_semantic_mapping_in(
            self,
            SemanticMapping(
                subject=subject,
                predicate=has_dbxref,
                object=obj,
                justification=unspecified_matching_process,
            ),
            mappings,
        )
        assert_semantic_mapping_not_in(
            self,
            SemanticMapping(
                subject=subject,
                predicate=has_dbxref,
                object=NamableReference.from_curie("CHEBI:CHEBI:133921"),
                justification=unspecified_matching_process,
            ),
            mappings,
        )
        assert_semantic_mapping_not_in(
            self,
            SemanticMapping(
                subject=subject,
                predicate=has_dbxref,
                object=subject,
                justification=unspecified_matching_process,
            ),
            mappings,
        )

    def test_round_trip(self) -> None:
        """Test round-trip semantic mapping."""
        expected_metadata = MappingSet(
            id="https://example.org/sssom.tsv", title="test", version="2026-11-30"
        )
        mapping = SemanticMapping.exact(subject, obj, justification=manual_mapping_curation)
        mapping_simplified = SemanticMapping(
            subject=subject,
            predicate=has_dbxref,
            object=obj,
            justification=unspecified_matching_process,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir).joinpath("test.duckdb")
            to_bridgedb([mapping], path, metadata=expected_metadata)

            mappings, metadata = from_bridgedb(path)
            self.assertEqual([mapping_simplified], mappings)
            # TODO ID?
            self.assertEqual(expected_metadata.title, metadata.title)
            self.assertEqual(expected_metadata.version, metadata.version)
