#!/usr/bin/env python3
"""Download openly licensed team logos from Wikimedia Commons.

By default, the script skips ambiguous or unlicensed results. ``--lenient``
allows additional name terms and historical variants. ``--very-lenient`` also
allows a single distinctive name-token match (unless the title names a
different club designator such as "City" or "Town"), while retaining
football-context and open-license checks. In both modes the best-scoring file
is chosen; ties are skipped as ambiguous.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from import_match_archive import run_sql
from import_team_logos import (
    MAX_LOGO_SIZE,
    apply_schema,
    get_team_names,
    image_mime_type,
    seed_teams,
    store_logos,
    team_name_lookup,
)


API_URL = "https://commons.wikimedia.org/w/api.php"
DEFAULT_OUTPUT_DIR = Path("/Volumes/PortableSSD/football-data/team-logos")
USER_AGENT = "FootballOMetry/1.0 (local team-logo downloader)"
REQUEST_DELAY_SECONDS = 1.0
MANIFEST_FIELDS = (
    "team_name",
    "file_name",
    "source_url",
    "license",
    "attribution",
)
REPORT_FIELDS = ("team_name", "status", "reason", "commons_file")
TOKEN_STOPWORDS = {
    "ac",
    "afc",
    "badge",
    "badges",
    "coat",
    "crest",
    "as",
    "cf",
    "club",
    "de",
    "emblem",
    "emblems",
    "del",
    "fc",
    "file",
    "futbol",
    "football",
    "logo",
    "logos",
    "of",
    "official",
    "representativo",
    "sc",
    "svg",
    "png",
    "the",
}
# Words shared by many clubs; a match on these alone says nothing.
GENERIC_NAME_TOKENS = {"united", "city", "real", "club", "sporting"}
# Words that distinguish clubs sharing a place name. If a title contains one
# the team name lacks, it is almost certainly a different club.
CLUB_DESIGNATORS = GENERIC_NAME_TOKENS | {
    "athletic",
    "atletico",
    "albion",
    "county",
    "rovers",
    "town",
    "wanderers",
    "women",
    "ladies",
    "reserves",
}
LICENSE_RE = re.compile(
    r"^(?:cc0(?:\s|$)|cc by(?:-sa)?(?:\s|$)|public domain(?:\s|$))",
    re.IGNORECASE,
)
HISTORICAL_RE = re.compile(
    r"\b(?:18|19|20)\d{2}\b|art deco|former|historic|historical|retro|old logo",
    re.IGNORECASE,
)
FOOTBALL_CONTEXT_RE = re.compile(
    r"\b(?:football|soccer|f\.?c\.?|a\.?f\.?c\.?|c\.?f\.?|s\.?c\.?|"
    r"club|crest|badge|emblem|coat of arms)\b",
    re.IGNORECASE,
)
MIME_EXTENSIONS = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
    "image/gif": ".gif",
}


class TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def plain_text(value: str) -> str:
    parser = TextExtractor()
    parser.feed(value)
    return " ".join(" ".join(parser.parts).split())


def normalized_tokens(value: str) -> set[str]:
    value = re.sub(r"\([^)]*\)", " ", value)
    value = re.sub(
        r"(?<![A-Za-z])(?:A\.?F\.?C\.?|F\.?C\.?|C\.?F\.?|S\.?C\.?)(?![A-Za-z])",
        " ",
        value,
        flags=re.IGNORECASE,
    )
    normalized = unicodedata.normalize("NFKD", value)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    return {
        token
        for token in re.findall(r"[a-z0-9]+", ascii_text)
        if token not in TOKEN_STOPWORDS and not token.isdigit()
    }


def missing_teams() -> list[tuple[int, str]]:
    result = run_sql(
        """
        SELECT COALESCE(
            json_agg(json_build_array(team_id, team_name) ORDER BY team_name)::text,
            '[]'
        )
        FROM football.teams
        WHERE logo_image IS NULL
        """,
        capture=True,
    )
    rows = json.loads(result)
    if not isinstance(rows, list):
        raise RuntimeError("Database returned an invalid list of teams")
    try:
        return [(int(team_id), str(team_name)) for team_id, team_name in rows]
    except (TypeError, ValueError) as error:
        raise RuntimeError("Database returned invalid team rows") from error


def commons_search(team_name: str, *, lenient: bool = False) -> list[dict]:
    search_expression = (
        f"{team_name} (logo OR crest OR emblem)"
        if lenient
        else f'"{team_name}" (logo OR crest OR emblem)'
    )
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrlimit": "50" if lenient else "20",
        "gsrsearch": search_expression,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": "256",
    }
    request = Request(
        f"{API_URL}?{urlencode(params)}",
        headers={"User-Agent": USER_AGENT},
    )
    with open_commons_request(request, timeout=30) as response:
        payload = json.loads(response.read())

    pages = payload.get("query", {}).get("pages", {})
    return list(pages.values())


def open_commons_request(request: Request, timeout: int):
    try:
        return urlopen(request, timeout=timeout)
    except HTTPError as error:
        if error.code != 429:
            raise
        try:
            delay = max(1, int(error.headers.get("Retry-After", "60")))
        except ValueError:
            delay = 60
        error.close()
        print(f"Wikimedia rate limit: waiting {delay}s before one retry.", flush=True)
        time.sleep(delay)
        return urlopen(request, timeout=timeout)


def sniff_image_mime_type(content: bytes) -> str:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(content) >= 12 and content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        return "image/webp"
    if re.search(
        r"<svg(?:\s|>)",
        content.decode("utf-8-sig", errors="replace"),
        re.IGNORECASE,
    ):
        return "image/svg+xml"
    return ""


def license_name(metadata: dict) -> str | None:
    name = plain_text(metadata.get("LicenseShortName", {}).get("value", "")).strip()
    if not name or not LICENSE_RE.match(name):
        return None
    lowered = name.lower()
    if "noncommercial" in lowered or "no derivatives" in lowered:
        return None
    return name


def eligible_candidates(
    team_name: str,
    pages: list[dict],
    *,
    lenient: bool = False,
    very_lenient: bool = False,
) -> list[dict]:
    team_tokens = normalized_tokens(team_name)
    if not team_tokens:
        return []

    candidates = []
    for page in pages:
        title = page.get("title", "")
        title_tokens = normalized_tokens(title)
        image_info = (page.get("imageinfo") or [{}])[0]
        metadata = image_info.get("extmetadata", {})
        accepted_license = license_name(metadata)
        download_url = image_info.get("thumburl") or image_info.get("url")
        source_url = image_info.get("descriptionurl")
        context = " ".join(
            (
                title,
                plain_text(metadata.get("ImageDescription", {}).get("value", "")),
                plain_text(metadata.get("Categories", {}).get("value", "")),
            )
        )

        if lenient or very_lenient:
            overlap = team_tokens & title_tokens
            if not overlap - GENERIC_NAME_TOKENS:
                continue
            if len(team_tokens) == 1:
                # A single-word name ("Liverpool") must match the title exactly;
                # otherwise "Liverpool Montevideo" would be accepted.
                if title_tokens != team_tokens:
                    continue
            elif len(overlap) < 2:
                # Partial single-word matches are only allowed in very-lenient
                # mode, and never when the title names a different club
                # designator ("Manchester City" for "Manchester United").
                if not very_lenient or (title_tokens - team_tokens) & CLUB_DESIGNATORS:
                    continue
            score = (
                len(overlap) / len(team_tokens),
                -len(title_tokens - team_tokens),
            )
        else:
            if (
                not team_tokens.issubset(title_tokens)
                or title_tokens - team_tokens
                or HISTORICAL_RE.search(title)
            ):
                continue
            score = None
        if not FOOTBALL_CONTEXT_RE.search(context):
            continue
        if not accepted_license or not download_url or not source_url:
            continue
        candidate = {
            "title": title,
            "download_url": download_url,
            "source_url": source_url,
            "license": accepted_license,
            "attribution": plain_text(metadata.get("Artist", {}).get("value", "")),
        }
        if lenient or very_lenient:
            candidate["match_score"] = score
        candidates.append(candidate)

    if (lenient or very_lenient) and candidates:
        best_score = max(candidate["match_score"] for candidate in candidates)
        candidates = [
            candidate
            for candidate in candidates
            if candidate["match_score"] == best_score
        ]
        # Ties are returned as-is so the caller reports them as ambiguous;
        # Commons returns pages keyed by page id, so list order is not rank.
        for candidate in candidates:
            del candidate["match_score"]
    return candidates


def download_image(url: str, destination: Path) -> Path:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with open_commons_request(request, timeout=45) as response:
        content = response.read(MAX_LOGO_SIZE + 1)
        content_type = response.headers.get_content_type().lower()

    if not content:
        raise ValueError("Downloaded file is empty")
    if len(content) > MAX_LOGO_SIZE:
        raise ValueError(f"Image exceeds {MAX_LOGO_SIZE // (1024 * 1024)} MiB")
    if content_type not in MIME_EXTENSIONS:
        suffix = Path(urlparse(url).path).suffix.lower()
        content_type = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
            ".svg": "image/svg+xml",
            ".gif": "image/gif",
        }.get(suffix, "")
    if content_type not in MIME_EXTENSIONS:
        content_type = sniff_image_mime_type(content)
    extension = MIME_EXTENSIONS.get(content_type)
    if extension is None:
        raise ValueError(f"Unsupported image content type: {content_type or 'unknown'}")

    if content_type == "image/gif":
        with tempfile.TemporaryDirectory(prefix="football-logo-gif-") as directory:
            gif_path = Path(directory) / "source.gif"
            png_path = Path(directory) / "converted.png"
            gif_path.write_bytes(content)
            result = subprocess.run(
                [
                    "/usr/bin/sips",
                    "-s",
                    "format",
                    "png",
                    str(gif_path),
                    "--out",
                    str(png_path),
                ],
                capture_output=True,
                text=True,
            )
            if result.returncode:
                raise ValueError(
                    f"Could not convert GIF logo to PNG: {result.stderr.strip()}"
                )
            png_content = png_path.read_bytes()
            image_mime_type(png_path, png_content)
        destination = destination.with_suffix(".png")
        destination.write_bytes(png_content)
        return destination

    destination = destination.with_suffix(extension)
    image_mime_type(destination, content)
    destination.write_bytes(content)
    return destination


def read_existing_manifest(path: Path) -> dict[str, dict[str, str]]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8-sig", newline="") as manifest:
        reader = csv.DictReader(manifest)
        if reader.fieldnames is None or not set(MANIFEST_FIELDS[:4]).issubset(
            reader.fieldnames
        ):
            raise ValueError(
                f"Manifest must contain columns: {', '.join(MANIFEST_FIELDS[:4])}"
            )
        entries = {}
        for row in reader:
            team_name = (row.get("team_name") or "").strip()
            if not team_name:
                continue
            if team_name in entries:
                raise ValueError(f"Duplicate team in logo manifest: {team_name}")
            entries[team_name] = {
                field: (row.get(field) or "")
                for field in MANIFEST_FIELDS
            }
        return entries


def write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"directory for downloaded images (default: {DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--team",
        help="process only this exact team name (useful for a small trial)",
    )
    parser.add_argument(
        "--lenient",
        action="store_true",
        help=(
            "allow extra title words and historical variants (at least two "
            "name words must match; one-word names must match exactly); "
            "open-license and football-context checks still apply"
        ),
    )
    parser.add_argument(
        "--very-lenient",
        action="store_true",
        help=(
            "also allow a single distinctive name-word match; ties are skipped "
            "as ambiguous; open-license and football-context checks still apply"
        ),
    )
    args = parser.parse_args()

    apply_schema()
    seed_teams()
    known_teams = get_team_names()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = args.output_dir / "manifest.csv"
    report_path = args.output_dir / "download-report.csv"
    manifest = read_existing_manifest(manifest_path)
    # Manifest rows may use old spellings; index them by canonical name too.
    lookup = team_name_lookup()
    downloaded = {lookup.get(name, name) for name in manifest}

    teams = missing_teams()
    if args.team:
        if args.team not in known_teams:
            raise ValueError(f"Team not found in football.teams: {args.team}")
        teams = [(team_id, name) for team_id, name in teams if name == args.team]
    missing_team_names = {team_name for _, team_name in teams}

    report: list[dict[str, str]] = []
    added = 0
    try:
        for position, (team_id, team_name) in enumerate(teams, start=1):
            if team_name in downloaded:
                report.append(
                    {
                        "team_name": team_name,
                        "status": "already-downloaded",
                        "reason": "already present in manifest",
                        "commons_file": "",
                    }
                )
                continue

            try:
                search_is_lenient = args.lenient or args.very_lenient
                pages = commons_search(team_name, lenient=search_is_lenient)
                candidates = eligible_candidates(
                    team_name,
                    pages,
                    lenient=args.lenient,
                    very_lenient=args.very_lenient,
                )
                if not candidates:
                    report.append(
                        {
                            "team_name": team_name,
                            "status": "skipped",
                            "reason": "no matching image with an accepted open license",
                            "commons_file": "",
                        }
                    )
                elif len(candidates) != 1:
                    report.append(
                        {
                            "team_name": team_name,
                            "status": "skipped",
                            "reason": f"{len(candidates)} eligible files; ambiguous match",
                            "commons_file": " | ".join(
                                candidate["title"] for candidate in candidates
                            ),
                        }
                    )
                else:
                    candidate = candidates[0]
                    base_name = f"team-{team_id}"
                    destination = args.output_dir / base_name
                    image_path = download_image(candidate["download_url"], destination)
                    entry = {
                        "team_name": team_name,
                        "file_name": image_path.name,
                        "source_url": candidate["source_url"],
                        "license": candidate["license"],
                        "attribution": candidate["attribution"],
                    }
                    manifest[team_name] = entry
                    added += 1
                    report.append(
                        {
                            "team_name": team_name,
                            "status": "downloaded",
                            "reason": candidate["license"],
                            "commons_file": candidate["title"],
                        }
                    )
            except HTTPError as error:
                report.append(
                    {
                        "team_name": team_name,
                        "status": "error",
                        "reason": str(error),
                        "commons_file": "",
                    }
                )
                if error.code == 429:
                    print("Wikimedia rate limit persisted; stopping this batch.", flush=True)
                    break
            except (URLError, TimeoutError, ValueError, json.JSONDecodeError) as error:
                report.append(
                    {
                        "team_name": team_name,
                        "status": "error",
                        "reason": str(error),
                        "commons_file": "",
                    }
                )
            if position % 25 == 0:
                print(f"Checked {position:,} of {len(teams):,} teams.", flush=True)
            time.sleep(REQUEST_DELAY_SECONDS)

        reported_names = {row["team_name"] for row in report}
        for _, team_name in teams:
            if team_name not in reported_names:
                report.append(
                    {
                        "team_name": team_name,
                        "status": "deferred",
                        "reason": "batch stopped after Wikimedia rate limiting",
                        "commons_file": "",
                    }
                )
    finally:
        # Save progress even if the batch is interrupted, so files already
        # downloaded are not fetched again on the next run.
        write_csv(manifest_path, MANIFEST_FIELDS, list(manifest.values()))
        write_csv(report_path, REPORT_FIELDS, report)

    if missing_team_names:
        from import_team_logos import read_logo_manifest

        logos = read_logo_manifest(args.output_dir, manifest_path, team_name_lookup())
        store_logos(
            [logo for logo in logos if logo.team_name in missing_team_names]
        )

    remaining = len(missing_teams())
    print(f"Downloaded {added} logo(s); {remaining} team(s) still have no logo.")
    print(f"Manifest: {manifest_path}")
    print(f"Report: {report_path}")
    if any(row["status"] == "error" for row in report):
        print("Some downloads failed; review the report and rerun to retry.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (
        HTTPError,
        OSError,
        URLError,
        ValueError,
        subprocess.CalledProcessError,
        RuntimeError,
        json.JSONDecodeError,
    ) as error:
        print(f"Team logo download failed: {error}", file=sys.stderr)
        raise SystemExit(1)
