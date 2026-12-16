#!/usr/bin/env python3
"""Archive football-data.co.uk match CSVs to the portable SSD."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


SOURCE_ROOT = "https://www.football-data.co.uk/mmz4281"
FIRST_SEASON_START = 1996
LAST_SEASON_START = 2025
LEAGUES = {
    "premier_league": "E0",
    "la_liga": "SP1",
    "serie_a": "I1",
    "primeira_liga": "P1",
    "ligue_1": "F1",
}
MANIFEST_FIELDS = (
    "league",
    "league_code",
    "season",
    "season_code",
    "source_url",
    "local_path",
    "status",
    "matches",
    "bytes",
    "sha256",
    "retrieved_at_utc",
    "error",
)


def season_code(start_year: int) -> str:
    return f"{start_year % 100:02d}{(start_year + 1) % 100:02d}"


def season_label(start_year: int) -> str:
    return f"{start_year}/{(start_year + 1) % 100:02d}"


def inspect_csv(data: bytes) -> tuple[int, str]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")

    reader = csv.DictReader(io.StringIO(text))
    headers = {
        (header or "").strip().lstrip("\ufeff")
        for header in (reader.fieldnames or [])
    }
    required = {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"}
    missing = required - headers
    if missing:
        raise ValueError(f"CSV is missing expected columns: {', '.join(sorted(missing))}")

    matches = sum(
        1
        for row in reader
        if row.get("Date") and row.get("HomeTeam") and row.get("AwayTeam")
    )
    if matches == 0:
        raise ValueError("CSV contains no match rows")
    return matches, hashlib.sha256(data).hexdigest()


def fetch(url: str, retries: int = 3) -> bytes:
    request = Request(
        url,
        headers={"User-Agent": "football-o-metry-local-archive/1.0"},
    )
    for attempt in range(retries):
        try:
            with urlopen(request, timeout=30) as response:
                return response.read()
        except HTTPError as error:
            if error.code == 404:
                raise
            if error.code < 500 or attempt == retries - 1:
                raise
        except URLError:
            if attempt == retries - 1:
                raise
        time.sleep(2**attempt)
    raise RuntimeError("Request retries exhausted")


def write_manifest(path: Path, records: list[dict[str, object]]) -> None:
    temporary_path = path.with_suffix(".csv.tmp")
    with temporary_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        writer.writerows(records)
    temporary_path.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("/Volumes/PortableSSD/football-data/football-data.co.uk"),
        help="archive directory on the SSD",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="re-download files already present in the archive",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.25,
        help="minimum delay between requests in seconds (default: 0.25)",
    )
    args = parser.parse_args()
    if args.delay < 0:
        parser.error("--delay must not be negative")

    raw_dir = args.output_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, object]] = []
    counts = {"downloaded": 0, "already_present": 0, "missing": 0, "invalid": 0, "error": 0}
    request_count = 0

    for start_year in range(FIRST_SEASON_START, LAST_SEASON_START + 1):
        code = season_code(start_year)
        label = season_label(start_year)
        folder = f"{start_year}-{(start_year + 1) % 100:02d}"
        for league, league_code in LEAGUES.items():
            url = f"{SOURCE_ROOT}/{code}/{league_code}.csv"
            destination = raw_dir / folder / f"{league_code}.csv"
            destination.parent.mkdir(parents=True, exist_ok=True)
            retrieved_at = datetime.now(timezone.utc).isoformat()
            status = "downloaded"
            error_message = ""

            if destination.exists() and not args.refresh:
                try:
                    data = destination.read_bytes()
                    matches, digest = inspect_csv(data)
                    status = "already_present"
                    counts[status] += 1
                    records.append(
                        {
                            "league": league,
                            "league_code": league_code,
                            "season": label,
                            "season_code": code,
                            "source_url": url,
                            "local_path": str(destination),
                            "status": status,
                            "matches": matches,
                            "bytes": len(data),
                            "sha256": digest,
                            "retrieved_at_utc": retrieved_at,
                            "error": "",
                        }
                    )
                    continue
                except (OSError, ValueError):
                    pass

            if request_count:
                time.sleep(args.delay)
            request_count += 1
            try:
                data = fetch(url)
                matches, digest = inspect_csv(data)
                temporary_path = destination.with_suffix(".csv.tmp")
                temporary_path.write_bytes(data)
                temporary_path.replace(destination)
                counts[status] += 1
            except HTTPError as exception:
                status = "missing" if exception.code == 404 else "error"
                error_message = f"HTTP {exception.code}"
                counts[status] += 1
                matches, digest, data = 0, "", b""
            except (OSError, URLError, ValueError, RuntimeError) as exception:
                status = "invalid" if isinstance(exception, ValueError) else "error"
                error_message = str(exception)
                counts[status] += 1
                matches, digest, data = 0, "", b""

            records.append(
                {
                    "league": league,
                    "league_code": league_code,
                    "season": label,
                    "season_code": code,
                    "source_url": url,
                    "local_path": str(destination) if data else "",
                    "status": status,
                    "matches": matches,
                    "bytes": len(data),
                    "sha256": digest,
                    "retrieved_at_utc": retrieved_at,
                    "error": error_message,
                }
            )
            print(f"{label} {league_code}: {status} ({matches} matches)")

    manifest_path = args.output_dir / "manifest.csv"
    write_manifest(manifest_path, records)
    readme_path = args.output_dir / "README.txt"
    readme_path.write_text(
        "Football match CSV archive\n"
        "Source: https://www.football-data.co.uk/\n"
        "Competitions: Premier League (E0), La Liga (SP1), Serie A (I1), "
        "Primeira Liga (P1), Ligue 1 (F1)\n"
        "Seasons: 1996/97 through 2025/26 (30 completed seasons)\n"
        "Files under raw/ are provider CSVs retained without column rewriting.\n"
        "They contain match-level results and, depending on season, match stats "
        "and odds. They do not contain player event or tracking data.\n"
        "manifest.csv records source URLs, row counts, retrieval times, and SHA-256 hashes.\n"
        "Check the source's terms before publishing or redistributing this data.\n",
        encoding="utf-8",
    )

    print(f"\nArchive: {args.output_dir}")
    print(f"Manifest: {manifest_path}")
    print(f"Status counts: {counts}")
    return 0 if counts["missing"] == 0 and counts["invalid"] == 0 and counts["error"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
