#!/usr/bin/env python3
"""Load archived results with ``python3 scripts/import_match_archive.py``.

Creates ``football.matches`` and retains source rows, URLs, licenses, and
revision identifiers; the generated import CSV stays on the external SSD.
"""

from __future__ import annotations

import csv
import io
import json
import re
import subprocess
import sys
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


ARCHIVE_ROOT = Path("/Volumes/PortableSSD/football-data")
DOMESTIC_ROOT = ARCHIVE_ROOT / "football-data.co.uk"
WIKIPEDIA_ROOT = ARCHIVE_ROOT / "champions-league/wikipedia"
OPENFOOTBALL_ROOT = ARCHIVE_ROOT / "champions-league/openfootball"
IMPORT_CSV = ARCHIVE_ROOT / "matches-import.csv"
CONTAINER = "football-db"
DATABASE = "football"
DB_USER = "football"
EXPECTED_COUNTS = {
    "football-data.co.uk": 53_049,
    "Wikipedia": 1_859,
    "OpenFootball": 1_997,
}
TOTAL_EXPECTED = sum(EXPECTED_COUNTS.values())

IMPORT_COLUMNS = (
    "competition_code",
    "competition_name",
    "season",
    "season_start_year",
    "match_date",
    "kickoff_time",
    "stage",
    "status",
    "home_team",
    "away_team",
    "home_score",
    "away_score",
    "half_time_home_score",
    "half_time_away_score",
    "penalty_home_score",
    "penalty_away_score",
    "went_to_extra_time",
    "home_stats",
    "away_stats",
    "raw_payload",
    "source_name",
    "source_match_key",
    "source_url",
    "source_license",
    "source_revision_id",
    "source_retrieved_at",
)

DOMESTIC_COMPETITIONS = {
    "E0": "Premier League",
    "SP1": "La Liga",
    "I1": "Serie A",
    "P1": "Primeira Liga",
    "F1": "Ligue 1",
}
STAT_PAIRS = {
    "shots": ("HS", "AS"),
    "shots_on_target": ("HST", "AST"),
    "fouls": ("HF", "AF"),
    "corners": ("HC", "AC"),
    "yellow_cards": ("HY", "AY"),
    "red_cards": ("HR", "AR"),
    "offsides": ("HO", "AO"),
}
DATE_HEADER = re.compile(
    r"^(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+([A-Z][a-z]{2})\s+(\d{1,2})(?:\s+(\d{4}))?$"
)
SCORE = re.compile(r"\b(\d{1,2})\s*-\s*(\d{1,2})\b")
TIME = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?$")


def parse_int(value: Any) -> int | None:
    if value is None:
        return None
    text = str(value).strip()
    return int(text) if re.fullmatch(r"\d+", text) else None


def parse_match_date(value: str) -> str:
    text = value.strip()
    for date_format in ("%d/%m/%y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, date_format).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"Unrecognized match date: {value!r}")


def parse_time(value: str | None) -> str | None:
    if not value:
        return None
    text = value.strip()
    if not TIME.fullmatch(text):
        return None
    return text if text.count(":") == 2 else f"{text}:00"


def parse_source_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def normalized_name(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def season_label(start_year: int) -> str:
    return f"{start_year}/{(start_year + 1) % 100:02d}"


def start_year(value: str) -> int:
    match = re.match(r"\s*(\d{4})", value)
    if not match:
        raise ValueError(f"Cannot determine season start year from {value!r}")
    return int(match.group(1))


def csv_rows(path: Path) -> list[dict[str, str]]:
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    return list(csv.DictReader(io.StringIO(text)))


def source_row(row: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    extras = row.get(None)
    for key, value in row.items():
        if key is not None and value is not None:
            result[key.strip()] = value.strip() if isinstance(value, str) else value
    if extras:
        result["_extra_columns"] = extras
    return result


def domestic_stats(row: dict[str, str], side: int) -> dict[str, int | float]:
    result: dict[str, int | float] = {}
    for name, pair in STAT_PAIRS.items():
        value = (row.get(pair[side]) or "").strip()
        if not value:
            continue
        try:
            number = float(value)
        except ValueError:
            continue
        result[name] = int(number) if number.is_integer() else number
    return result


def source_key(
    competition_code: str,
    season_start_year: int,
    match_date: str,
    home_team: str,
    away_team: str,
) -> str:
    return "|".join(
        (
            competition_code,
            str(season_start_year),
            match_date,
            normalized_name(home_team),
            normalized_name(away_team),
        )
    )


def domestic_matches() -> list[dict[str, Any]]:
    manifest_path = DOMESTIC_ROOT / "manifest.csv"
    with manifest_path.open(encoding="utf-8-sig", newline="") as file:
        manifest = list(csv.DictReader(file))
    records: list[dict[str, Any]] = []

    for entry in manifest:
        if entry["status"] not in {"downloaded", "already_present"}:
            continue
        code = entry["league_code"]
        if code not in DOMESTIC_COMPETITIONS:
            raise ValueError(f"Unrecognized domestic league code: {code}")
        path = Path(entry["local_path"])
        if not path.is_file():
            raise FileNotFoundError(f"Archived CSV is missing: {path}")
        retrieved_at = parse_source_time(entry["retrieved_at_utc"])
        year = start_year(entry["season"])
        season = season_label(year)
        rows = csv_rows(path)
        file_count = 0

        for line_number, row in enumerate(rows, start=2):
            if not row.get("Date") or not row.get("HomeTeam") or not row.get("AwayTeam"):
                continue
            match_date = parse_match_date(row["Date"])
            home = row["HomeTeam"].strip()
            away = row["AwayTeam"].strip()
            home_score = parse_int(row.get("FTHG"))
            away_score = parse_int(row.get("FTAG"))
            half_home = parse_int(row.get("HTHG"))
            half_away = parse_int(row.get("HTAG"))
            raw = source_row(row)
            raw.update(
                {
                    "archive_path": str(path.relative_to(DOMESTIC_ROOT)),
                    "source_line": line_number,
                }
            )
            records.append(
                {
                    "competition_code": code,
                    "competition_name": DOMESTIC_COMPETITIONS[code],
                    "season": season,
                    "season_start_year": year,
                    "match_date": match_date,
                    "kickoff_time": parse_time(row.get("Time")),
                    "stage": None,
                    "status": "finished" if home_score is not None and away_score is not None else "unknown",
                    "home_team": home,
                    "away_team": away,
                    "home_score": home_score,
                    "away_score": away_score,
                    "half_time_home_score": half_home,
                    "half_time_away_score": half_away,
                    "penalty_home_score": None,
                    "penalty_away_score": None,
                    "went_to_extra_time": False,
                    "home_stats": domestic_stats(row, 0),
                    "away_stats": domestic_stats(row, 1),
                    "raw_payload": raw,
                    "source_name": "football-data.co.uk",
                    "source_match_key": source_key(
                        code, year, match_date, home, away
                    ),
                    "source_url": entry["source_url"],
                    "source_license": "Source terms apply; see provider URL",
                    "source_revision_id": None,
                    "source_retrieved_at": retrieved_at,
                }
            )
            file_count += 1

        if file_count != int(entry["matches"]):
            raise ValueError(
                f"{path}: parsed {file_count} rows, manifest reports {entry['matches']}"
            )

    if len(records) != EXPECTED_COUNTS["football-data.co.uk"]:
        raise ValueError(f"Domestic archive parsed {len(records)} matches, expected 53049")
    return records


def wikipedia_matches() -> list[dict[str, Any]]:
    manifest_path = WIKIPEDIA_ROOT / "manifest.csv"
    with manifest_path.open(encoding="utf-8-sig", newline="") as file:
        manifest = {
            start_year(row["season"]): row for row in csv.DictReader(file)
        }

    records: list[dict[str, Any]] = []
    path = WIKIPEDIA_ROOT / "matches.csv"
    for row in csv_rows(path):
        year = start_year(row["season"])
        season_manifest = manifest[year]
        match_date = date.fromisoformat(row["match_date"]).isoformat()
        home = row["home_team"].strip()
        away = row["away_team"].strip()
        home_score = parse_int(row["home_score"])
        away_score = parse_int(row["away_score"])
        records.append(
            {
                "competition_code": "UCL",
                "competition_name": "UEFA Champions League",
                "season": season_label(year),
                "season_start_year": year,
                "match_date": match_date,
                "kickoff_time": parse_time(row.get("kickoff_time")),
                "stage": row.get("stage") or None,
                "status": "finished",
                "home_team": home,
                "away_team": away,
                "home_score": home_score,
                "away_score": away_score,
                "half_time_home_score": None,
                "half_time_away_score": None,
                "penalty_home_score": None,
                "penalty_away_score": None,
                "went_to_extra_time": "a.e.t" in row.get("score_text", "").casefold(),
                "home_stats": {},
                "away_stats": {},
                "raw_payload": source_row(row),
                "source_name": "Wikipedia",
                "source_match_key": source_key(
                    "UCL", year, match_date, home, away
                ),
                "source_url": row["source_url"],
                "source_license": row["source_license"],
                "source_revision_id": row["source_revision_id"],
                "source_retrieved_at": parse_source_time(
                    season_manifest["retrieved_at_utc"]
                ),
            }
        )

    if len(records) != EXPECTED_COUNTS["Wikipedia"]:
        raise ValueError(f"Wikipedia archive parsed {len(records)} matches, expected 1859")
    return records


def openfootball_stage_heading(line: str) -> str | None:
    heading = re.match(r"^\s*▪\s*(.*?)\s*$", line)
    return heading.group(1).strip() if heading else None


def openfootball_date(line: str, year: int) -> date | None:
    match = DATE_HEADER.match(line.strip())
    if not match:
        return None
    month_text, day_text, explicit_year = match.groups()
    month = datetime.strptime(month_text, "%b").month
    match_year = int(explicit_year) if explicit_year else year + (month < 7)
    return date(match_year, month, int(day_text))


def parse_openfootball_line(
    line: str,
) -> (
    tuple[
        str | None,
        str,
        str,
        int,
        int,
        int | None,
        int | None,
        bool,
        tuple[int, int] | None,
    ]
    | None
):
    score_match = SCORE.search(line)
    if not score_match:
        return None
    prefix = line[: score_match.start()].strip()
    kickoff = None
    time_match = re.match(r"^(\d{1,2}:\d{2})\s+", prefix)
    if time_match:
        kickoff = parse_time(time_match.group(1))
        prefix = prefix[time_match.end() :].strip()
    teams = re.split(r"\s+v\s+", prefix, maxsplit=1)
    if len(teams) != 2 or not all(team.strip() for team in teams):
        return None

    result_text = line[score_match.start() :]
    pairs = [(int(home), int(away)) for home, away in SCORE.findall(result_text)]
    if not pairs:
        return None
    lowered = result_text.casefold()
    actual_score = pairs[0]
    penalty_score = None
    if "pen." in lowered:
        before, after = lowered.split("pen.", 1)
        before_pairs = [
            (int(home), int(away)) for home, away in SCORE.findall(before)
        ]
        after_pairs = [
            (int(home), int(away)) for home, away in SCORE.findall(after)
        ]
        if "a.e.t." in after and before_pairs and after_pairs:
            penalty_score = before_pairs[-1]
            actual_score = after_pairs[0]
        elif before_pairs and after_pairs:
            actual_score = before_pairs[-1]
            penalty_score = after_pairs[0]

    half_score = None
    if "a.e.t." not in lowered:
        parenthetical = re.search(r"\(([^()]*)\)", result_text)
        if parenthetical:
            half_pairs = SCORE.findall(parenthetical.group(1))
            if len(half_pairs) == 1:
                half_score = tuple(map(int, half_pairs[0]))

    return (
        kickoff,
        teams[0].strip(),
        teams[1].strip(),
        actual_score[0],
        actual_score[1],
        penalty_score[0] if penalty_score else None,
        penalty_score[1] if penalty_score else None,
        "a.e.t." in lowered,
        half_score,
    )


def openfootball_matches() -> list[dict[str, Any]]:
    manifest_path = OPENFOOTBALL_ROOT / "manifest.csv"
    with manifest_path.open(encoding="utf-8-sig", newline="") as file:
        manifest = {
            start_year(row["season"]): row
            for row in csv.DictReader(file)
            if row["status"] in {"downloaded", "already_present"}
        }

    records: list[dict[str, Any]] = []
    raw_dir = OPENFOOTBALL_ROOT / "raw"
    for path in sorted(raw_dir.glob("????-??/cl.txt")):
        year = int(path.parent.name[:4])
        season_manifest = manifest[year]
        retrieved_at = parse_source_time(season_manifest["retrieved_at_utc"])
        match_date: date | None = None
        stage: str | None = None
        season_records = 0

        for line_number, line in enumerate(
            path.read_text(encoding="utf-8-sig").splitlines(), start=1
        ):
            heading = openfootball_stage_heading(line)
            if heading:
                stage = heading
                continue
            parsed_date = openfootball_date(line, year)
            if parsed_date:
                match_date = parsed_date
                continue
            parsed = parse_openfootball_line(line)
            if not parsed:
                continue
            if match_date is None:
                raise ValueError(f"{path}:{line_number}: match encountered before date")
            (
                kickoff,
                home,
                away,
                home_score,
                away_score,
                penalty_home,
                penalty_away,
                extra_time,
                half_score,
            ) = parsed
            date_text = match_date.isoformat()
            records.append(
                {
                    "competition_code": "UCL",
                    "competition_name": "UEFA Champions League",
                    "season": season_label(year),
                    "season_start_year": year,
                    "match_date": date_text,
                    "kickoff_time": kickoff,
                    "stage": stage,
                    "status": "finished",
                    "home_team": home,
                    "away_team": away,
                    "home_score": home_score,
                    "away_score": away_score,
                    "half_time_home_score": half_score[0] if half_score else None,
                    "half_time_away_score": half_score[1] if half_score else None,
                    "penalty_home_score": penalty_home,
                    "penalty_away_score": penalty_away,
                    "went_to_extra_time": extra_time,
                    "home_stats": {},
                    "away_stats": {},
                    "raw_payload": {
                        "source_line": line.strip(),
                        "source_file": str(path.relative_to(OPENFOOTBALL_ROOT)),
                        "source_line_number": line_number,
                        "source_stage": stage,
                    },
                    "source_name": "OpenFootball",
                    "source_match_key": source_key(
                        "UCL", year, date_text, home, away
                    ),
                    "source_url": season_manifest["source_url"],
                    "source_license": "CC0-1.0",
                    "source_revision_id": None,
                    "source_retrieved_at": retrieved_at,
                }
            )
            season_records += 1

        expected = int(season_manifest["matches"])
        if season_records != expected:
            raise ValueError(
                f"{path}: parsed {season_records} matches, manifest reports {expected}"
            )

    if len(records) != EXPECTED_COUNTS["OpenFootball"]:
        raise ValueError(f"OpenFootball parsed {len(records)} matches, expected 1997")
    return records


def json_value(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def write_import_csv(records: list[dict[str, Any]]) -> None:
    IMPORT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with IMPORT_CSV.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=IMPORT_COLUMNS)
        writer.writeheader()
        for record in records:
            serialized = record.copy()
            for key in ("home_stats", "away_stats", "raw_payload"):
                serialized[key] = json_value(record[key])
            serialized["source_retrieved_at"] = record[
                "source_retrieved_at"
            ].isoformat()
            writer.writerow(serialized)


def psql_args(*, interactive: bool = False) -> list[str]:
    args = [
        "docker",
        "exec",
    ]
    if interactive:
        args.append("-i")
    args.extend(
        [
            CONTAINER,
            "psql",
            "-X",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            DB_USER,
            "-d",
            DATABASE,
        ]
    )
    return args


def run_sql(sql: str, *, capture: bool = False) -> str:
    result = subprocess.run(
        [*psql_args(), "-At", "-c", sql],
        text=True,
        capture_output=True,
    )
    if result.returncode:
        if result.stderr:
            print(result.stderr, file=sys.stderr, end="")
        raise subprocess.CalledProcessError(result.returncode, result.args)
    if not capture and result.stdout:
        print(result.stdout, end="")
    return result.stdout.strip() if capture else ""


def apply_schema() -> None:
    schema_file = Path(__file__).resolve().parents[1] / "db/001_matches.sql"
    with schema_file.open("rb") as file:
        subprocess.run(
            psql_args(interactive=True),
            stdin=file,
            check=True,
        )


def stage_csv() -> None:
    run_sql("TRUNCATE football.match_import_stage")
    columns = ", ".join(IMPORT_COLUMNS)
    command = (
        f"\\copy football.match_import_stage ({columns}) "
        "FROM STDIN WITH (FORMAT csv, HEADER true)"
    )
    with IMPORT_CSV.open("rb") as file:
        subprocess.run(
            [*psql_args(interactive=True), "-c", command],
            stdin=file,
            check=True,
        )


def merge_stage() -> None:
    columns = ", ".join(IMPORT_COLUMNS)
    updates = ", ".join(
        f"{column} = EXCLUDED.{column}"
        for column in IMPORT_COLUMNS
        if column not in {"source_name", "source_match_key"}
    )
    sql = f"""
        BEGIN;
        INSERT INTO football.matches ({columns})
        SELECT {columns} FROM football.match_import_stage
        ON CONFLICT (source_name, source_match_key) DO UPDATE
        SET {updates}, updated_at = now();
        TRUNCATE football.match_import_stage;
        COMMIT;
    """
    run_sql(sql)


def verify_database() -> dict[str, int]:
    query = """
        SELECT source_name || '|' || count(*)
        FROM football.matches
        WHERE source_name IN ('football-data.co.uk', 'Wikipedia', 'OpenFootball')
        GROUP BY source_name
        ORDER BY source_name;
    """
    output = run_sql(query, capture=True)
    counts: dict[str, int] = {}
    for line in output.splitlines():
        if not line:
            continue
        name, count = line.rsplit("|", 1)
        counts[name] = int(count)
    if counts != EXPECTED_COUNTS:
        raise RuntimeError(
            f"Database source counts do not match archive: {counts!r}"
        )
    total = sum(counts.values())
    if total != TOTAL_EXPECTED:
        raise RuntimeError(f"Database has {total} source rows, expected {TOTAL_EXPECTED}")
    return counts


def main() -> int:
    records = domestic_matches()
    records.extend(wikipedia_matches())
    records.extend(openfootball_matches())
    unique_keys = {
        (record["source_name"], record["source_match_key"]) for record in records
    }
    if len(unique_keys) != len(records):
        raise ValueError("Archive contains duplicate source match keys")

    print(f"Prepared {len(records):,} records; writing {IMPORT_CSV}")
    write_import_csv(records)
    apply_schema()
    stage_csv()
    merge_stage()
    counts = verify_database()
    for source_name, count in counts.items():
        print(f"{source_name}: {count:,}")
    print(f"Imported and verified {sum(counts.values()):,} matches.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.CalledProcessError, RuntimeError) as error:
        print(f"Import failed: {error}", file=sys.stderr)
        raise SystemExit(1)
