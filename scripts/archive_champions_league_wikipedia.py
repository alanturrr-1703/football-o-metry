#!/usr/bin/env python3
"""Archive missing historical Champions League main-stage results via MediaWiki API."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import time
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


API_URL = "https://en.wikipedia.org/w/api.php"
FIRST_SEASON_START = 1996
LAST_SEASON_START = 2010
EXPECTED_MATCHES = {
    1996: 61,
    1997: 85,
    1998: 85,
    1999: 157,
    2000: 157,
    2001: 157,
    2002: 157,
    **{year: 125 for year in range(2003, 2011)},
}
BOX_PATTERN = re.compile(r"\{\{\s*Football box\b(.*?)\n\}\}", re.IGNORECASE | re.DOTALL)
FIELD_PATTERN = re.compile(r"^\s*\|\s*([^=]+?)\s*=\s*(.*)$", re.MULTILINE)
START_DATE_PATTERN = re.compile(
    r"\{\{\s*Start date\s*\|\s*(\d{4})\s*\|\s*(\d{1,2})\s*\|\s*(\d{1,2})",
    re.IGNORECASE,
)
SCORE_PATTERN = re.compile(r"(\d+)\s*[–−—-]\s*(\d+)")
MANIFEST_FIELDS = (
    "season",
    "expected_matches",
    "parsed_matches",
    "status",
    "source_page_titles",
    "revision_ids",
    "source_urls",
    "raw_pages_sha256",
    "retrieved_at_utc",
    "error",
)
MATCH_FIELDS = (
    "season",
    "match_date",
    "kickoff_time",
    "stage",
    "home_team",
    "away_team",
    "home_score",
    "away_score",
    "score_text",
    "venue",
    "source_page_title",
    "source_revision_id",
    "source_url",
    "source_license",
)
COVERAGE_FIELDS = (
    "season",
    "competition",
    "match_count",
    "source",
    "license",
    "data_path",
    "source_manifest",
)


def season_label(start_year: int) -> str:
    if start_year == 1999:
        return "1999–2000"
    return f"{start_year}–{str(start_year + 1)[-2:]}"


def season_folder(start_year: int) -> str:
    return f"{start_year}-{(start_year + 1) % 100:02d}"


def requested_pages(start_year: int) -> list[tuple[str, str]]:
    label = season_label(start_year)
    pages = [
        ("group_stage", f"{label} UEFA Champions League group stage"),
    ]
    if 1999 <= start_year <= 2002:
        pages.append(
            ("second_group_stage", f"{label} UEFA Champions League second group stage")
        )
    pages.extend(
        [
            ("knockout_stage", f"{label} UEFA Champions League knockout stage"),
            ("final", f"{start_year + 1} UEFA Champions League final"),
        ]
    )
    return pages


def fetch_pages(titles: list[str], retries: int = 3) -> tuple[dict[str, dict], dict[str, str]]:
    params = urlencode(
        {
            "action": "query",
            "prop": "revisions",
            "rvprop": "ids|timestamp|content",
            "rvslots": "main",
            "titles": "|".join(titles),
            "redirects": "1",
            "maxlag": "5",
            "format": "json",
        }
    )
    request = Request(
        f"{API_URL}?{params}",
        headers={"User-Agent": "football-o-metry-local-archive/1.0 (personal project)"},
    )
    for attempt in range(retries):
        try:
            with urlopen(request, timeout=60) as response:
                payload = json.load(response)
            if "error" in payload:
                raise RuntimeError(payload["error"].get("info", "MediaWiki API error"))
            pages = {page["title"]: page for page in payload["query"]["pages"].values()}
            redirects = {
                item["from"]: item["to"]
                for item in payload["query"].get("redirects", [])
            }
            redirects.update(
                {
                    item["from"]: item["to"]
                    for item in payload["query"].get("normalized", [])
                }
            )
            return pages, redirects
        except HTTPError as error:
            if error.code < 500 or attempt == retries - 1:
                raise
        except (URLError, json.JSONDecodeError, KeyError, RuntimeError):
            if attempt == retries - 1:
                raise
        time.sleep(2**attempt)
    raise RuntimeError("MediaWiki API retries exhausted")


def resolve_title(title: str, redirects: dict[str, str]) -> str:
    seen = set()
    while title in redirects and title not in seen:
        seen.add(title)
        title = redirects[title]
    return title


def template_fields(block: str) -> dict[str, str]:
    return {
        key.strip().lower(): value.strip()
        for key, value in FIELD_PATTERN.findall(block)
    }


def clean_text(value: str) -> str:
    value = re.sub(r"<ref\b[^>]*>.*?</ref>", "", value, flags=re.IGNORECASE | re.DOTALL)
    value = re.sub(r"<ref\b[^>]*/\s*>", "", value, flags=re.IGNORECASE)
    value = re.sub(r"\{\{[^{}]*\}\}", "", value)
    value = re.sub(
        r"\[\[([^\]|]+)\|([^\]]+)\]\]|\[\[([^\]]+)\]\]",
        lambda match: match.group(2) or match.group(3),
        value,
    )
    value = re.sub(r"<[^>]*>", "", value)
    value = value.replace("'''", "").replace("''", "")
    return html.unescape(value).strip()


def team_name(value: str) -> str:
    links = re.findall(r"\[\[([^\]]+)\]\]", value)
    if links:
        return clean_text(links[0].split("|")[-1])
    return clean_text(value)


def parse_date(value: str) -> str:
    match = START_DATE_PATTERN.search(value)
    if match:
        return date(*(int(part) for part in match.groups())).isoformat()

    plain = clean_text(value)
    for date_format in ("%d %B %Y", "%B %d, %Y", "%d %b %Y"):
        try:
            return datetime.strptime(plain, date_format).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"Unrecognized match date: {value!r}")


def parse_match_boxes(
    text: str,
    season: str,
    stage: str,
    page_title: str,
    revision_id: int,
    source_url: str,
) -> list[dict[str, str]]:
    matches = []
    for block in BOX_PATTERN.findall(text):
        fields = template_fields(block)
        required = ("date", "team1", "team2", "score")
        missing = [field for field in required if not fields.get(field)]
        if missing:
            raise ValueError(
                f"{page_title}: a football box is missing {', '.join(missing)}"
            )

        score_text = clean_text(fields["score"])
        score = SCORE_PATTERN.search(score_text)
        if not score:
            raise ValueError(f"{page_title}: cannot parse score {score_text!r}")

        home_team = team_name(fields["team1"])
        away_team = team_name(fields["team2"])
        if not home_team or not away_team:
            raise ValueError(f"{page_title}: could not resolve both team names")

        time_match = re.search(r"\b\d{1,2}:\d{2}\b", clean_text(fields.get("time", "")))
        venue = clean_text(fields.get("stadium", ""))
        matches.append(
            {
                "season": season,
                "match_date": parse_date(fields["date"]),
                "kickoff_time": time_match.group(0) if time_match else "",
                "stage": stage,
                "home_team": home_team,
                "away_team": away_team,
                "home_score": score.group(1),
                "away_score": score.group(2),
                "score_text": score_text,
                "venue": venue,
                "source_page_title": page_title,
                "source_revision_id": str(revision_id),
                "source_url": source_url,
                "source_license": "CC BY-SA 4.0",
            }
        )
    return matches


def wiki_url(title: str) -> str:
    return f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'), safe='()_')}"


def write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, object]]) -> None:
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    with temporary_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    temporary_path.replace(path)


def write_combined_coverage(
    wikipedia_manifest: list[dict[str, object]], wikipedia_dir: Path
) -> None:
    champions_league_dir = wikipedia_dir.parent
    openfootball_manifest_path = champions_league_dir / "openfootball" / "manifest.csv"
    if not openfootball_manifest_path.is_file():
        return

    with openfootball_manifest_path.open(newline="", encoding="utf-8") as file:
        openfootball_rows = {
            int(row["season"][:4]): row for row in csv.DictReader(file)
        }
    wikipedia_rows = {
        int(str(row["season"])[:4]): row for row in wikipedia_manifest
    }

    coverage = []
    for start_year in range(FIRST_SEASON_START, 2026):
        source_row = wikipedia_rows.get(start_year)
        if source_row:
            source = "English Wikipedia (MediaWiki API)"
            license_name = "CC BY-SA 4.0"
            match_count = source_row["parsed_matches"]
            data_path = "wikipedia/matches.csv"
            manifest_path = "wikipedia/manifest.csv"
        else:
            source_row = openfootball_rows.get(start_year)
            if not source_row or source_row["status"] not in {"downloaded", "already_present"}:
                raise ValueError(f"No verified Champions League data for season {start_year}")
            source = "OpenFootball"
            license_name = "CC0-1.0"
            match_count = source_row["matches"]
            folder = f"{start_year}-{(start_year + 1) % 100:02d}"
            data_path = f"openfootball/raw/{folder}/cl.txt"
            manifest_path = "openfootball/manifest.csv"

        coverage.append(
            {
                "season": f"{start_year}/{(start_year + 1) % 100:02d}",
                "competition": "UEFA Champions League (main competition)",
                "match_count": match_count,
                "source": source,
                "license": license_name,
                "data_path": data_path,
                "source_manifest": manifest_path,
            }
        )

    if len(coverage) != 30:
        raise ValueError(f"Expected 30 seasons in combined coverage, got {len(coverage)}")

    write_csv(champions_league_dir / "coverage.csv", COVERAGE_FIELDS, coverage)
    (champions_league_dir / "README.txt").write_text(
        "UEFA Champions League main-competition archive\n"
        "Coverage: 30 completed seasons, 1996/97–2025/26.\n"
        "Qualifying rounds are excluded.\n"
        "1996/97–2010/11: match rows extracted from English Wikipedia article "
        "revisions (CC BY-SA 4.0); revision IDs and source URLs are in "
        "wikipedia/manifest.csv. Parsed rows are in wikipedia/matches.csv.\n"
        "2011/12–2025/26: OpenFootball raw results (CC0-1.0) under "
        "openfootball/raw/.\n"
        "coverage.csv indexes all seasons, match counts, source licenses, and paths. "
        "The sources use different native formats; this is not yet a unified "
        "all-seasons match CSV or a PostgreSQL import.\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("/Volumes/PortableSSD/football-data/champions-league/wikipedia"),
        help="archive directory on the SSD",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="minimum delay between API requests in seconds (default: 1.0)",
    )
    args = parser.parse_args()
    if args.delay < 0:
        parser.error("--delay must not be negative")

    raw_dir = args.output_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    all_matches: list[dict[str, str]] = []
    manifest: list[dict[str, object]] = []

    for season_index, start_year in enumerate(
        range(FIRST_SEASON_START, LAST_SEASON_START + 1)
    ):
        label = season_label(start_year)
        pages_to_fetch = requested_pages(start_year)
        requested_titles = [title for _, title in pages_to_fetch]
        pages, redirects = fetch_pages(requested_titles)
        season_matches: list[dict[str, str]] = []
        page_titles: list[str] = []
        revision_ids: list[str] = []
        source_urls: list[str] = []
        page_hashes: list[str] = []
        error_message = ""

        try:
            for stage, requested_title in pages_to_fetch:
                actual_title = resolve_title(requested_title, redirects)
                page = pages.get(actual_title)
                if not page or page.get("missing"):
                    raise ValueError(f"Missing Wikipedia page: {requested_title}")
                revision = page["revisions"][0]
                text = revision["slots"]["main"]["*"]
                revision_id = int(revision["revid"])
                source_url = wiki_url(actual_title)

                raw_page_path = raw_dir / season_folder(start_year) / f"{stage}.wikitext"
                raw_page_path.parent.mkdir(parents=True, exist_ok=True)
                raw_page_path.write_text(text, encoding="utf-8")
                page_hashes.append(hashlib.sha256(text.encode("utf-8")).hexdigest())
                page_titles.append(actual_title)
                revision_ids.append(str(revision_id))
                source_urls.append(source_url)
                season_matches.extend(
                    parse_match_boxes(
                        text,
                        label,
                        stage,
                        actual_title,
                        revision_id,
                        source_url,
                    )
                )

            expected = EXPECTED_MATCHES[start_year]
            if len(season_matches) != expected:
                raise ValueError(
                    f"{label}: expected {expected} main-competition matches, "
                    f"parsed {len(season_matches)}"
                )
            all_matches.extend(season_matches)
            status = "downloaded"
        except (KeyError, OSError, ValueError, IndexError) as exception:
            status = "error"
            error_message = str(exception)

        raw_digest = hashlib.sha256("|".join(page_hashes).encode("ascii")).hexdigest()
        manifest.append(
            {
                "season": label,
                "expected_matches": EXPECTED_MATCHES[start_year],
                "parsed_matches": len(season_matches),
                "status": status,
                "source_page_titles": json.dumps(page_titles, ensure_ascii=False),
                "revision_ids": json.dumps(revision_ids),
                "source_urls": json.dumps(source_urls, ensure_ascii=False),
                "raw_pages_sha256": raw_digest,
                "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                "error": error_message,
            }
        )
        print(f"{label}: {status} ({len(season_matches)} matches)")
        if status == "error":
            print(f"  {error_message}")
        if season_index < LAST_SEASON_START - FIRST_SEASON_START:
            time.sleep(args.delay)

    matches_path = args.output_dir / "matches.csv"
    manifest_path = args.output_dir / "manifest.csv"
    write_csv(matches_path, MATCH_FIELDS, all_matches)
    write_csv(manifest_path, MANIFEST_FIELDS, manifest)
    (args.output_dir / "README.txt").write_text(
        "Historical UEFA Champions League main-competition results\n"
        "Source: English Wikipedia pages retrieved using the MediaWiki API.\n"
        "Content license: CC BY-SA 4.0. Attribution, article URLs, revision IDs, "
        "and retrieval timestamps are recorded in manifest.csv.\n"
        "Scope: 1996/97–2010/11 group and knockout matches plus finals; "
        "qualifying rounds are excluded to match the OpenFootball archive scope.\n"
        "Raw revision wikitext is stored under raw/. matches.csv is an extraction "
        "of date, teams, score, stage, and available venue text.\n"
        "Review the source revisions and license requirements before redistributing "
        "or combining this data with other sources.\n",
        encoding="utf-8",
    )
    if not any(row["status"] != "downloaded" for row in manifest):
        write_combined_coverage(manifest, args.output_dir)
    failures = sum(row["status"] != "downloaded" for row in manifest)
    print(f"\nMatches: {len(all_matches)}")
    print(f"CSV: {matches_path}")
    print(f"Manifest: {manifest_path}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
