"""BridgeDb.

`BridgeDb <https://www.bridgedb.org>`_ [bridgedb2010]_ is a framework for semantic
mappings between biomedical entities including genes, proteins, protein complexes,
metabolites, reactions, diseases, and publications.

Compared to SSSOM, BridgeDb has a relatively simple model for semantic mappings that
only includes the identity of the subject and object. Therefore, conversion from SSSOM
to BridgeDb is lossy, and conversion from BridgeDb to SSSOM assigns the least precise
mapping type ``oboInOwl:hasDbXref`` and unknown mapping justification
``semapv:UnspecifiedMatching``.

BridgeDb uses a `void <https://semantic.farm/void>`_-based data model for describing the
datasets from which its mappings were derived (e.g., Wikidata), but this does not yet
map cleanly onto SSSOM's notion of `mapping source
<https://w3id.org/sssom/mapping_source>`_ nor `mapping set
<https://w3id.org/sssom/MappingSet>`_ metadata.

BridgeDb is currently in the process of updating its schema from using Apache Derby to
using a SQL database (distributed as DuckDB), where it can hopefully converge towards
using more SSSOM-like fields (see also :mod:`sssom_pydantic.database.sql_database`).
Despite it's currently limitations, SSSOM Pydantic implements lossy export to BridgeDB
and import from BridgeDb, demonstrated below. Further discussion can be found here:
https://github.com/cthoyt/sssom-pydantic/issues/180.

Export to BridgeDb
------------------

To construct a BridgeDb-compatible from a SSSOM file, such as `Biomappings
<https://github.com/biopragmatics/biomappings>`_, use:

.. code-block:: python

    import sssom_pydantic
    from sssom_pydantic.contrib.bridgedb import to_bridgedb

    url = "https://w3id.org/biopragmatics/biomappings/sssom/biomappings.sssom.tsv"
    mappings, _converter, metadata = sssom_pydantic.read(url)
    to_bridgedb(mappings, "biomappings.bridge.duckdb", metadata=metadata)

To construct a BridgeDb-compatible database of semantic mappings imported from Wikidata,
use :func:`to_bridgedb`:

.. code-block:: python

    from sssom_pydantic.contrib.wikidata import get_mappings_by_prefix
    from sssom_pydantic.contrib.bridgedb import to_bridgedb

    mappings = get_mappings_by_prefix("chebi")
    to_bridgedb(mappings, "wikidata-chebi.bridge.duckdb")

Import from BridgeDb
--------------------

To import mappings from a BridgeDb file, such as the example amino acids mapping
database used in the SSSOM Pydantic testing suite, use :func:`from_bridgedb`:

.. code-block:: python

    import bioregistry
    from sssom_pydantic import SemanticMapping
    from sssom_pydantic.contrib.bridgedb import from_bridgedb

    # Internally, BridgeDb uses the Bioregistry default prefixes
    converter = bioregistry.get_preferred_converter()

    bridgedb_url = "https://raw.githubusercontent.com/cthoyt/sssom-pydantic/refs/heads/main/tests/test_contrib/test_bridgedb/aminoacids_duckdb_db4.bridge"
    mappings, metadata = from_bridgedb(bridgedb_url)
    sssom_pydantic.write(
        mappings,
        "aminoacids.sssom.tsv",
        metadata=metadata,
        converter=converter,
    )

.. note::

    By default, mappings are assigned ``oboInOwl:hasDbXref`` as a mapping predicate and
    ``semapv:UnspecifiedMatching`` as a mapping justification.

.. [bridgedb2010] `The BridgeDb framework: standardized access to gene, protein and
    metabolite identifier mapping services <https://doi.org/10.1186/1471-2105-11-5>`_
"""

from __future__ import annotations

import datetime
from collections.abc import Collection
from contextlib import closing
from pathlib import Path
from textwrap import dedent
from typing import TYPE_CHECKING

import bioregistry
import pystow
from curies import NamableReference, Reference
from curies.vocabulary import has_dbxref, unspecified_matching_process

from sssom_pydantic import MappingSet, SemanticMapping
from sssom_pydantic.process import remove_redundant_internal

if TYPE_CHECKING:
    import duckdb

__all__ = [
    "from_bridgedb",
    "to_bridgedb",
]

#: A URL for the BridgeDB datasource to Bioregistry prefix table
DATASOURCES_URL = "https://bridgedb.github.io/datasources/datasources.tsv"

# bridge code (link.bridge) doesn't do anything
GET_MAPPINGS_SQL = dedent("""\
    SELECT
        link.codeLeft,
        link.idLeft,
        left_attribute.attrvalue as source_label,
        link.codeRight,
        link.idRight,
        right_attribute.attrvalue as object_label
    FROM link
    LEFT JOIN attribute left_attribute
        ON left_attribute.id = idLeft
        AND left_attribute.code = codeLeft
        AND left_attribute.attrname = 'Symbol'
    LEFT JOIN attribute right_attribute
        ON right_attribute.id = idRight
        AND right_attribute.code = codeRight
        AND right_attribute.attrname = 'Symbol'
""")

GET_METADATA_SQL = dedent("""\
    SELECT
        schemaversion,
        BUILDDATE,
        DATASOURCENAME,
        DATASOURCEVERSION
    FROM info
""")

DATE_FMT = "%Y%m%d"


def from_bridgedb(
    path: str | Path, *, predicate: Reference | None = None, uri: str | None = None
) -> tuple[list[SemanticMapping], MappingSet]:
    """Load a BridgeDB file encoded in DuckDB schema v4.

    :param path: Path to BridgeDB file. See https://data.bridgedb.org/gene_database/ for
        first-party BridgeDB files
    :param predicate: The predicate to use for mappings. If not specified, defaults to
        :data:`curies.vocabulary.has_dbxref`
    :param uri: The URI for the mapping set ID, otherwise is autogenerated from the name
        + version

    :returns: A list of semantic mapping objects
    """
    import duckdb

    if predicate is None:
        predicate = has_dbxref.without_name()
    with closing(duckdb.connect(path, read_only=True)) as con:
        return (
            _get_mappings(con, predicate=predicate),
            _get_metadata(con, uri=uri),
        )


def _get_mappings(
    connection: duckdb.DuckDBPyConnection, *, predicate: Reference | None = None
) -> list[SemanticMapping]:
    """Load a BridgeDB file (DuckDB schema v4) that's been opened with :func:`duckdb.connect`."""
    if predicate is None:
        predicate = has_dbxref.without_name()
    code_to_prefix = get_bridgedb_code_to_prefix()
    mappings = []
    for (
        subject_code,
        subject_id,
        subject_label,
        object_code,
        object_id,
        object_label,
    ) in connection.sql(GET_MAPPINGS_SQL).fetchall():
        subject = bioregistry.StandardNamableReference(
            prefix=code_to_prefix[subject_code],
            identifier=subject_id,
            name=subject_label,
        )
        obj = bioregistry.StandardNamableReference(
            prefix=code_to_prefix[object_code],
            identifier=object_id,
            name=object_label,
        )
        if subject.curie == obj.curie:
            continue
        mapping = SemanticMapping(
            subject=subject,
            predicate=predicate,
            object=obj,
            justification=unspecified_matching_process,
        )
        mappings.append(mapping)

    # needed since the source has bananas first (e.g., CHEBI:CHEBI:1234)
    mappings = remove_redundant_internal(mappings)
    return mappings


def _get_metadata(connection: duckdb.DuckDBPyConnection, *, uri: str | None = None) -> MappingSet:
    _schema, date, title, version = connection.sql(GET_METADATA_SQL).fetchall()[0]
    if uri is None:
        uri = f"https://bridgedb.org/{title.replace(' ', '_')}-{version}.sssom.tsv"
    return MappingSet(
        id=uri,
        title=title,
        version=version,
        publication_date=datetime.date.strptime(date, DATE_FMT),
    )


def get_bridgedb_code_to_prefix(*, refresh: bool = False) -> dict[str, str]:
    """Get the BridgeDB code to Semantic Farm prefix mapping."""
    datasources_df = pystow.ensure_csv("bridgedb", url=DATASOURCES_URL, force=refresh)
    code_column = datasources_df.columns[1]
    semantic_farm_column = datasources_df.columns[12]
    datasources_df = datasources_df[
        datasources_df[code_column].notna() & datasources_df[semantic_farm_column].notna()
    ]
    code_to_prefix = dict(datasources_df[[code_column, semantic_farm_column]].values)
    return code_to_prefix


def to_bridgedb(
    mappings: Collection[SemanticMapping], path: str | Path, *, metadata: MappingSet
) -> None:
    """Create a BridgeDB file encoded in DuckDB schema v4.

    :param mappings: A collection of semantic mapping objects
    :param path: The path to write the BridgeDb file to. By convention, use the
        ``*.bridge`` file extension
    :param metadata: Optional metadata to write to the ``info`` table
    """
    import duckdb

    with closing(duckdb.connect(path, read_only=False)) as connection:
        _mappings_to_bridgedb(mappings, connection)
        _metadata_to_bridgedb(metadata, connection)


DATANODE_COLUMNS = ["id", "code", "isPrimary"]
LINK_COLUMNS = ["idLeft", "codeLeft", "idRight", "codeRight", "bridge"]
ATTRIBUTE_COLUMNS = ["id", "code", "isPrimary", "attrname", "attrvalue"]


def _get_not_primary(mappings: list[SemanticMapping]) -> set[Reference]:
    return set()


def _mappings_to_bridgedb(
    mappings: Collection[SemanticMapping], connection: duckdb.DuckDBPyConnection
) -> None:
    import pandas as pd

    prefix_to_code = {code: prefix for prefix, code in get_bridgedb_code_to_prefix().items()}

    references: set[Reference] = {
        reference
        for mapping in mappings
        for reference in mapping.get_references()
        # for now, throw away anything that's not already mapped
        if reference.prefix in prefix_to_code
    }

    # TODO precalculate isPrimary
    not_primary: set[Reference] = set()

    datanode_rows = [
        (prefix_to_code[reference.prefix], reference.identifier, reference not in not_primary)
        for reference in references
    ]
    datanode_df = pd.DataFrame(datanode_rows, columns=DATANODE_COLUMNS)

    attribute_rows = [
        (
            prefix_to_code[reference.prefix],
            reference.identifier,
            reference not in not_primary,
            "Symbol",
            reference.name,
        )
        for reference in references
        if isinstance(reference, NamableReference) and reference.name is not None
    ]
    attribute_df = pd.DataFrame(attribute_rows, columns=ATTRIBUTE_COLUMNS)

    link_rows = [
        (
            prefix_to_code[mapping.subject.prefix],
            mapping.subject.identifier,
            prefix_to_code[mapping.object.prefix],
            mapping.object.identifier,
            None,  # TODO what should go in bridge spot?
        )
        for mapping in mappings
        if mapping.subject.prefix in prefix_to_code and mapping.object.prefix in prefix_to_code
    ]
    link_df = pd.DataFrame(link_rows, columns=LINK_COLUMNS)

    connection.register("datanode_df", datanode_df)
    connection.execute("CREATE TABLE datanode AS SELECT * FROM datanode_df")

    connection.register("attribute_df", attribute_df)
    connection.execute("CREATE TABLE attribute AS SELECT * FROM attribute_df")

    connection.register("link_df", link_df)
    connection.execute("CREATE TABLE link AS SELECT * FROM link_df")


def _metadata_to_bridgedb(metadata: MappingSet, connection: duckdb.DuckDBPyConnection) -> None:
    import pandas as pd

    if metadata.title is None or metadata.version is None:
        raise ValueError("BridgeDb export requires title and version")

    row = {
        "schemaversion": 4,
        "BUILDDATE": metadata.publication_date
        if metadata.publication_date is not None
        else datetime.date.today().strftime(DATE_FMT),
        "DATASOURCENAME": metadata.title,
        "DATASOURCEVERSION": metadata.version,
    }
    info_df = pd.DataFrame([row])
    connection.register("info_df", info_df)
    connection.execute("CREATE TABLE info AS SELECT * FROM info_df")


def _main() -> None:
    import sssom_pydantic

    mappings, metadata = from_bridgedb(
        "/Users/cthoyt/dev/sssom-pydantic/tests/test_contrib/test_bridgedb/aminoacids_duckdb_db4.bridge",
    )
    sssom_pydantic.write(
        mappings,
        "/Users/cthoyt/dev/sssom-pydantic/tests/test_contrib/test_bridgedb/aminoacids_duckdb_db4.sssom.tsv",
        metadata=metadata,
        converter=bioregistry.get_preferred_converter(),
    )

    mappings, _converter, metadata = sssom_pydantic.read(
        "/Users/cthoyt/dev/biomappings/src/biomappings/resources/positive.sssom.tsv"
    )
    to_bridgedb(mappings, "/Users/cthoyt/Desktop/biomappings.bridge.duckdb", metadata=metadata)


if __name__ == "__main__":
    _main()
