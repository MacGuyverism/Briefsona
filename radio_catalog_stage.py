"""Validate and stage an immutable schema-v2 or schema-v3 research catalog commit in PostgreSQL."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile

from radio_catalog import read_snapshot


def snapshot(repository, revision):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repository), *args])

    commit = git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").decode().strip()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for relative in ("briefsona_sources.sqlite3", "exports/fact-gathering.csv"):
            file = root / relative
            file.parent.mkdir(exist_ok=True)
            file.write_bytes(git("show", f"{commit}:research/source-catalog/{relative}"))

        with closing(sqlite3.connect((root / "briefsona_sources.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
            version = db.execute("pragma user_version").fetchone()[0]
            if version == 3:
                relative = "exports/endpoint-reporting-decisions.csv"
                (root / relative).write_bytes(git("show", f"{commit}:research/source-catalog/{relative}"))
            endpoints = read_snapshot(root, version=version)
            db.row_factory = sqlite3.Row
            if db.execute("pragma foreign_key_check").fetchone():
                raise ValueError("Broken catalog references")
            sources = [dict(row) for row in db.execute("select * from sources order by source_id")]
            tags = {}
            for row in db.execute("""select source_id, lower(category_name) as tag
                from source_categories join categories using (category_id)
                order by category_name"""):
                tags.setdefault(row["source_id"], []).append(row["tag"])
            for source in sources:
                source["category_tags"] = tags.get(source["source_id"], [])
            coverage = [dict(row) for row in db.execute("select * from geographic_coverage order by coverage_id")]
            all_ids = {row[0] for row in db.execute("select endpoint_id from source_endpoints")}
            if set(endpoints) != all_ids:
                raise ValueError("Fact-gathering inventory does not cover every endpoint")
    return commit, {"schema_version": version, "sources": sources, "endpoints": list(endpoints.values()), "coverage": coverage}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    parser.add_argument("revision")
    parser.add_argument("--stage", action="store_true", help="Write to the catalog database using CATALOG_DATABASE_URL")
    parser.add_argument("--apply-preview-reviews", metavar="ACTIVE_REVISION",
                        help="Apply documented reviews to matching routes in the active preview revision")
    parser.add_argument("--apply-picker-tags", metavar="ACTIVE_REVISION",
                        help="Attach category tags for matching sources without replacing the active snapshot")
    args = parser.parse_args()
    commit, data = snapshot(args.repository, args.revision)
    if args.stage:
        import psycopg
        with psycopg.connect(os.environ["CATALOG_DATABASE_URL"]) as conn:
            conn.execute("select briefsona_research.stage_snapshot(%s,%s::jsonb)", (commit, json.dumps(data)))
    if args.apply_picker_tags:
        import psycopg
        with psycopg.connect(os.environ["CATALOG_DATABASE_URL"]) as conn:
            count = conn.execute("""
                insert into briefsona_research.source_picker_category_tags (source_commit,source_id,tags)
                select s.source_commit, s.source_id, row->'category_tags'
                from jsonb_array_elements(%s::jsonb) row
                join briefsona_research.source_versions s on s.source_id=(row->>'source_id')::uuid
                join briefsona_research.production_catalog c using (source_commit)
                where s.source_commit=%s and s.record->>'slug'=row->>'slug'
                  and s.record->>'canonical_domain'=row->>'canonical_domain'
                on conflict (source_commit,source_id) do update set tags=excluded.tags
                """, (json.dumps(data["sources"]), args.apply_picker_tags)).rowcount
            if not count:
                raise ValueError("No source identities matched in the active revision")
            print("Ranked picker category tags updated:", count)
    if args.apply_preview_reviews:
        import psycopg
        with psycopg.connect(os.environ["CATALOG_DATABASE_URL"]) as conn:
            for endpoint in data["endpoints"]:
                reviews = endpoint.get("preview_reviews", [])
                if not reviews:
                    continue
                review = reviews[-1].copy()
                scope = review.pop("scope")
                conn.execute(
                    "select briefsona_research.apply_preview_endpoint_review(%s,%s,%s,%s::jsonb,%s::jsonb)",
                    (args.apply_preview_reviews, endpoint["endpoint_id"], endpoint["endpoint_url"],
                     json.dumps(review | {"review_catalog_revision": commit}),
                     json.dumps(scope) if scope is not None else None),
                )
    print(commit, "staged" if args.stage else "validated", {key: len(rows) for key, rows in data.items() if isinstance(rows, list)})


if __name__ == "__main__":
    main()
