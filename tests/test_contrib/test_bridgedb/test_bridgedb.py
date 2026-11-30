"""Test importing BridgeDB."""

import unittest
from pathlib import Path

from curies import NamableReference
from curies.vocabulary import has_dbxref, unspecified_matching_process

from sssom_pydantic import SemanticMapping
from sssom_pydantic.contrib.bridgedb import from_bridgedb
from sssom_pydantic.testing import assert_semantic_mapping_in, assert_semantic_mapping_not_in

HERE = Path(__file__).parent.resolve()
V4_PATH = HERE.joinpath("aminoacids_duckdb_db4.bridge")


class TestImportBridgeDb(unittest.TestCase):
    """Test importing BridgeDB."""

    def test_from_bridgedb(self) -> None:
        """Test importing from BridgeDB v4."""
        mappings, _metadata = from_bridgedb(V4_PATH)

        subject = NamableReference.from_curie("wikidata:Q100980887", name="ornaline")
        obj = NamableReference.from_curie("CHEBI:133921")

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
