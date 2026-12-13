# /// script
# requires-python = ">=3.14"
# dependencies = [
#     "click>=8.5.1",
#     "sssom-pydantic",
# ]
#
# [tool.uv.sources]
# sssom-pydantic = { path = "../../" }
# ///

"""Discover SSSOM from GitHub."""

import click
import pystow
from pystow.github import search_code
from pystow.utils import write_pydantic_json_list

QUERY = "path:**/*.sssom.tsv -is:fork"  # for some reason, filename search doesn't work
QUERY = '"curie_map:"'


@click.command()
@click.option("--refresh", is_flag=True)
def main(refresh: bool) -> None:
    """Discover SSSOM from GitHub."""
    path = pystow.join("sssom", name="github-search.jsonl")
    click.echo(f"writing to {path}")
    results = search_code(QUERY)
    results = [r for r in results if r.name.endswith(".sssom.tsv")]
    write_pydantic_json_list(results, path, indent=2)


if __name__ == "__main__":
    main()
