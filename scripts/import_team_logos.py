#!/usr/bin/env python3
"""Seed football.teams and optionally store locally supplied team logos.

Seed team names:
    python3 scripts/import_team_logos.py

Import logo files described by a CSV manifest:
    python3 scripts/import_team_logos.py --logo-dir /path/to/logos --manifest /path/to/logos.csv

The manifest columns are team_name,file_name,source_url,license,attribution.
Image files are read locally; this script does not download logo artwork.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from import_match_archive import psql_args, run_sql


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_FILE = ROOT / "db/002_teams.sql"
ALIAS_SCHEMA_FILE = ROOT / "db/003_team_aliases.sql"
MAX_LOGO_SIZE = 5 * 1024 * 1024
MANIFEST_COLUMNS = ("team_name", "file_name", "source_url", "license")
IMAGE_MIME_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}


@dataclass(frozen=True)
class TeamLogo:
    team_name: str
    file_name: str
    mime_type: str
    content: bytes
    source_url: str | None
    license: str | None
    attribution: str | None
    sha256: str


def apply_schema() -> None:
    for schema_file in (SCHEMA_FILE, ALIAS_SCHEMA_FILE):
        with schema_file.open("rb") as schema:
            subprocess.run(psql_args(interactive=True), stdin=schema, check=True)


def seed_teams() -> None:
    sql = """
        INSERT INTO football.teams (team_name)
        SELECT DISTINCT team_name
        FROM (
            SELECT home_team AS team_name FROM football.matches
            UNION ALL
            SELECT away_team AS team_name FROM football.matches
        ) AS match_teams
        WHERE team_name IS NOT NULL
          AND btrim(team_name) <> ''
        ON CONFLICT (team_name) DO NOTHING;
    """
    run_sql(sql)


def get_team_names() -> set[str]:
    result = run_sql(
        "SELECT COALESCE(json_agg(team_name ORDER BY team_name)::text, '[]') "
        "FROM football.teams",
        capture=True,
    )
    names = json.loads(result)
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise RuntimeError("Database returned an invalid team-name list")
    return set(names)


def team_name_lookup() -> dict[str, str]:
    """Map every known team name and alias to the team's canonical name."""
    result = run_sql(
        """
        SELECT COALESCE(json_object_agg(name, canonical)::text, '{}')
        FROM (
            SELECT team_name AS name, team_name AS canonical FROM football.teams
            UNION
            SELECT a.alias, t.team_name
            FROM football.team_aliases AS a
            JOIN football.teams AS t USING (team_id)
        ) AS names
        """,
        capture=True,
    )
    lookup = json.loads(result)
    if not isinstance(lookup, dict):
        raise RuntimeError("Database returned an invalid team-name lookup")
    return lookup


def image_mime_type(path: Path, content: bytes) -> str:
    mime_type = IMAGE_MIME_TYPES.get(path.suffix.lower())
    if mime_type is None:
        raise ValueError(f"Unsupported logo file extension: {path.name}")

    valid_content = {
        "image/png": content.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/jpeg": content.startswith(b"\xff\xd8\xff"),
        "image/webp": (
            len(content) >= 12
            and content.startswith(b"RIFF")
            and content[8:12] == b"WEBP"
        ),
        "image/svg+xml": re.search(
            r"<svg(?:\s|>)",
            content.decode("utf-8-sig", errors="replace"),
            re.IGNORECASE,
        )
        is not None,
    }[mime_type]
    if not valid_content:
        raise ValueError(f"File contents do not match the image type: {path.name}")
    return mime_type


def read_logo_manifest(
    logo_dir: Path,
    manifest_path: Path,
    known_teams: set[str] | dict[str, str],
) -> list[TeamLogo]:
    """Read logos; manifest names may be aliases (``known_teams`` as a dict
    maps alias -> canonical). Later rows for an already-seen club are skipped."""
    if not isinstance(known_teams, dict):
        known_teams = {name: name for name in known_teams}
    root = logo_dir.resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"Logo path is not a directory: {logo_dir}")

    logos: list[TeamLogo] = []
    seen_teams: set[str] = set()
    with manifest_path.open("r", encoding="utf-8-sig", newline="") as manifest:
        reader = csv.DictReader(manifest)
        if reader.fieldnames is None or not set(MANIFEST_COLUMNS).issubset(reader.fieldnames):
            raise ValueError(
                "Logo manifest must have columns: " + ", ".join(MANIFEST_COLUMNS)
            )

        for line_number, row in enumerate(reader, start=2):
            team_name = (row.get("team_name") or "").strip()
            file_name = (row.get("file_name") or "").strip()
            if not team_name or not file_name:
                raise ValueError(
                    f"Logo manifest line {line_number} needs team_name and file_name"
                )
            if team_name not in known_teams:
                raise ValueError(
                    f"Team is not present in football.teams: {team_name}"
                )
            team_name = known_teams[team_name]
            if team_name in seen_teams:
                print(
                    f"Skipping manifest line {line_number}: {team_name} already has a logo row",
                    file=sys.stderr,
                )
                continue

            relative_path = Path(file_name)
            if relative_path.is_absolute() or len(relative_path.parts) != 1:
                raise ValueError(
                    f"Manifest file_name must be a plain filename: {file_name}"
                )
            image_path = (root / relative_path).resolve(strict=True)
            if image_path.parent != root or not image_path.is_file():
                raise ValueError(f"Logo file must be inside {root}: {file_name}")

            content = image_path.read_bytes()
            if not content:
                raise ValueError(f"Logo file is empty: {file_name}")
            if len(content) > MAX_LOGO_SIZE:
                raise ValueError(
                    f"Logo is larger than {MAX_LOGO_SIZE // (1024 * 1024)} MiB: "
                    f"{file_name}"
                )

            mime_type = image_mime_type(image_path, content)
            source_url = (row.get("source_url") or "").strip() or None
            license_name = (row.get("license") or "").strip() or None
            attribution = (row.get("attribution") or "").strip() or None
            logos.append(
                TeamLogo(
                    team_name=team_name,
                    file_name=file_name,
                    mime_type=mime_type,
                    content=content,
                    source_url=source_url,
                    license=license_name,
                    attribution=attribution,
                    sha256=hashlib.sha256(content).hexdigest(),
                )
            )
            seen_teams.add(team_name)

    return logos


def sql_text(value: str | None) -> str:
    if value is None:
        return "NULL"
    return "'" + value.replace("'", "''") + "'"


def store_logos(logos: list[TeamLogo]) -> None:
    if not logos:
        return

    values = []
    for logo in logos:
        image_hex = logo.content.hex()
        values.append(
            "("
            + ", ".join(
                (
                    sql_text(logo.team_name),
                    f"decode('{image_hex}', 'hex')",
                    sql_text(logo.mime_type),
                    sql_text(logo.file_name),
                    sql_text(logo.source_url),
                    sql_text(logo.license),
                    sql_text(logo.attribution),
                    sql_text(logo.sha256),
                )
            )
            + ")"
        )

    sql = f"""
        BEGIN;
        UPDATE football.teams AS team
        SET logo_image = logo.logo_image,
            logo_mime_type = logo.logo_mime_type,
            logo_filename = logo.logo_filename,
            logo_source_url = logo.logo_source_url,
            logo_license = logo.logo_license,
            logo_attribution = logo.logo_attribution,
            logo_sha256 = logo.logo_sha256,
            updated_at = now()
        FROM (
            VALUES
                {", ".join(values)}
        ) AS logo(
            team_name,
            logo_image,
            logo_mime_type,
            logo_filename,
            logo_source_url,
            logo_license,
            logo_attribution,
            logo_sha256
        )
        WHERE team.team_name = logo.team_name;
        COMMIT;
    """
    subprocess.run(
        psql_args(interactive=True),
        input=sql.encode("utf-8"),
        check=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logo-dir", type=Path, help="directory containing local images")
    parser.add_argument("--manifest", type=Path, help="CSV mapping teams to logo files")
    args = parser.parse_args()
    if bool(args.logo_dir) != bool(args.manifest):
        parser.error("--logo-dir and --manifest must be used together")

    apply_schema()
    seed_teams()
    team_names = get_team_names()
    print(f"Found {len(team_names):,} distinct teams from football.matches.")

    if args.manifest:
        logos = read_logo_manifest(args.logo_dir, args.manifest, team_name_lookup())
        store_logos(logos)
        print(f"Stored logos for {len(logos):,} teams.")
    else:
        print("No images imported; supply a logo directory and manifest to add logos.")

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError, RuntimeError) as error:
        print(f"Team logo import failed: {error}", file=sys.stderr)
        raise SystemExit(1)
