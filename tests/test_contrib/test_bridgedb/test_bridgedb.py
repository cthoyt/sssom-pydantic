"""Test importing BridgeDB."""

import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import duckdb
from bioregistry import NormalizedNamableReference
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

subject = NormalizedNamableReference.from_curie("wikidata:Q100980887", name="ornaline")
obj = NormalizedNamableReference.from_curie("chebi:133921")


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
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir).joinpath("test.duckdb")
            to_bridgedb([mapping], path, metadata=expected_metadata)

            with closing(duckdb.connect(path, read_only=True)) as con:
                self.assertEqual(
                    [("attribute",), ("datanode",), ("info",), ("link",)],
                    con.sql("SHOW TABLES").fetchall(),
                )

            mappings, metadata = from_bridgedb(path)
            self.assertEqual(1, len(mappings))
            mapping = mappings[0]
            self.assertEqual("wikidata", mapping.subject.prefix)
            self.assertEqual("Q100980887", mapping.subject.identifier)
            self.assertEqual("ornaline", mapping.subject.name, msg="name isn't propagated")
            self.assertEqual("chebi", mapping.object.prefix)
            self.assertEqual("133921", mapping.object.identifier)
            self.assertIsNone(mapping.object.name)

            self.assertEqual(has_dbxref.curie, mapping.predicate.curie)
            self.assertEqual(unspecified_matching_process.curie, mapping.justification.curie)

            # TODO ID?
            self.assertEqual(expected_metadata.title, metadata.title)
            self.assertEqual(expected_metadata.version, metadata.version)
