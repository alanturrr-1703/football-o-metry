#!/usr/bin/env python3
"""Archive available Champions League results from OpenFootball to the SSD."""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


SOURCE_ROOT = "https://raw.githubusercontent.com/openfootball/champions-league/master"
FIRST_SEASON_START = 1996
LAST_SEASON_START = 2025
MANIFEST_FIELDS = (
    "competition",
    "season",
    "source_url",
    "local_path",
    "status",
    "matches",
    "bytes",
    "sha256",
    "retrieved_at_utc",
    "error",
)


def season_label(start_year: int) -> str:
    return f"{start_year}/{(start_year + 1) % 100:02d}"


def season_folder(start_year: int) -> str:
    return f"{start_year}-{(start_year + 1) % 100:02d}"


def inspect_results(data: bytes) -> tuple[int, str]:
    text = data.decode("utf-8-sig")
    if not text.startswith("= UEFA Champions League"):
        raise ValueError("File does not identify itself as UEFA Champions League data")

    match = re.search(r"^#\s*Matches\s+(\d+)\s*$", text, re.MULTILINE)
    if not match:
        raise ValueError("File is missing the OpenFootball match-count header")

    match_count = int(match.group(1))
    if match_count == 0:
        raise ValueError("File reports no matches")
    return match_count, hashlib.sha256(data).hexdigest()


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
            if error.code == 404 or error.code < 500 or attempt == retries - 1:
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
        default=Path("/Volumes/PortableSSD/football-data/champions-league/openfootball"),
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
    counts = {
        "downloaded": 0,
        "already_present": 0,
        "not_available": 0,
        "invalid": 0,
        "error": 0,
    }
    request_count = 0

    for start_year in range(FIRST_SEASON_START, LAST_SEASON_START + 1):
        label = season_label(start_year)
        folder = season_folder(start_year)
        url = f"{SOURCE_ROOT}/{folder}/cl.txt"
        destination = raw_dir / folder / "cl.txt"
        destination.parent.mkdir(parents=True, exist_ok=True)
        retrieved_at = datetime.now(timezone.utc).isoformat()
        status = "downloaded"
        error_message = ""

        if destination.exists() and not args.refresh:
            try:
                data = destination.read_bytes()
                matches, digest = inspect_results(data)
                status = "already_present"
                counts[status] += 1
                records.append(
                    {
                        "competition": "UEFA Champions League (main competition)",
                        "season": label,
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
            matches, digest = inspect_results(data)
            temporary_path = destination.with_suffix(".txt.tmp")
            temporary_path.write_bytes(data)
            temporary_path.replace(destination)
            counts[status] += 1
        except HTTPError as exception:
            status = "not_available" if exception.code == 404 else "error"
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
                "competition": "UEFA Champions League (main competition)",
                "season": label,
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
        print(f"{label}: {status} ({matches} matches)")

    manifest_path = args.output_dir / "manifest.csv"
    write_manifest(manifest_path, records)
    available_seasons = [
        row["season"]
        for row in records
        if row["status"] in {"downloaded", "already_present"}
    ]
    readme_path = args.output_dir / "README.txt"
    readme_path.write_text(
        "UEFA Champions League match archive\n"
        "Source: https://github.com/openfootball/champions-league\n"
        "Repository license: CC0-1.0 (public domain dedication).\n"
        "Scope: main competition results in the source's native text format; "
        "qualifying rounds are not included.\n"
        f"Available seasons in this archive: {', '.join(available_seasons) or 'none'}.\n"
        "This source does not provide player event or tracking data.\n"
        "manifest.csv records the checked season range, source URLs, match counts, "
        "retrieval times, and SHA-256 hashes.\n",
        encoding="utf-8",
    )

    print(f"\nArchive: {args.output_dir}")
    print(f"Manifest: {manifest_path}")
    print(f"Status counts: {counts}")
    return 0 if counts["invalid"] == 0 and counts["error"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
