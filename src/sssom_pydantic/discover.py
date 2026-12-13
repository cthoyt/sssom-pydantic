# /// script
# requires-python = ">=3.14"
# dependencies = [
#     "click>=8.5.1",
#     "pystow[ratelimit]>=0.10.5",
#     "sssom-pydantic>=0.6.11",
# ]
# ///

"""Discover SSSOM from GitHub."""

import click
import pystow
from pystow.github import search_code

QUERY = "path:**/*.sssom.tsv -is:fork"
QUERY = '"curie_map:"'


@click.command()
@click.option("--refresh", is_flag=True)
def main(refresh: bool) -> None:
    """Discover SSSOM from GitHub."""
    path = pystow.join("sssom", name="github-search.jsonl")
    click.echo(f"writing to {path}")
    results = search_code(QUERY, page_limit=3)
    for _result in results:
        pass


if __name__ == "__main__":
    main()
