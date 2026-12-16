#!/usr/bin/env python3
"""Archive and load the current season with ``python3 scripts/import_2026_27.py``."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from typing import Any

from import_match_archive import (
    DOMESTIC_COMPETITIONS,
    IMPORT_COLUMNS,
    domestic_stats,
    normalized_name,
    parse_int,
    parse_match_date,
    parse_time,
    psql_args,
    run_sql,
    source_key,
)


ARCHIVE_ROOT = Path("/Volumes/PortableSSD/football-data")
CURRENT_ROOT = ARCHIVE_ROOT / "2026-27"
DOMESTIC_ROOT = ARCHIVE_ROOT / "football-data.co.uk"
IMPORT_CSV = CURRENT_ROOT / "matches-import.csv"
MANIFEST_PATH = CURRENT_ROOT / "manifest.csv"
WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
WIKIPEDIA_TITLE = "2026–27 UEFA Champions League league phase"
WIKIPEDIA_URL = (
    "https://en.wikipedia.org/wiki/"
    + quote(WIKIPEDIA_TITLE.replace(" ", "_"), safe="_()")
)
SEASON_START = 2026
COMPETITIONS = {
    "E0": {
        "name": DOMESTIC_COMPETITIONS["E0"],
        "football_data_url": "https://www.football-data.co.uk/mmz4281/2627/E0.csv",
        "openfootball_repo": "openfootball/england",
        "openfootball_path": "2026-27/1-premierleague.txt",
    },
    "SP1": {
        "name": DOMESTIC_COMPETITIONS["SP1"],
        "football_data_url": "https://www.football-data.co.uk/mmz4281/2627/SP1.csv",
        "openfootball_repo": "openfootball/espana",
        "openfootball_path": "2026-27/1-liga.txt",
    },
    "I1": {
        "name": DOMESTIC_COMPETITIONS["I1"],
        "football_data_url": "https://www.football-data.co.uk/mmz4281/2627/I1.csv",
        "openfootball_repo": "openfootball/italy",
        "openfootball_path": "2026-27/1-seriea.txt",
    },
    "P1": {
        "name": DOMESTIC_COMPETITIONS["P1"],
        "football_data_url": "https://www.football-data.co.uk/mmz4281/2627/P1.csv",
        "openfootball_repo": "openfootball/europe",
        "openfootball_path": "portugal/2026-27_pt1.txt",
    },
    "F1": {
        "name": DOMESTIC_COMPETITIONS["F1"],
        "football_data_url": "https://www.football-data.co.uk/mmz4281/2627/F1.csv",
        "openfootball_repo": "openfootball/europe",
        "openfootball_path": "france/2026-27_fr1.txt",
    },
}
MANIFEST_FIELDS = (
    "competition_code",
    "competition_name",
    "source_name",
    "source_url",
    "local_path",
    "matches_in_source",
    "bytes",
    "sha256",
    "retrieved_at_utc",
)
DATE_HEADER = re.compile(
    r"^(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+([A-Z][a-z]{2})\s+(\d{1,2})(?:\s+(\d{4}))?$"
)
SCORE = re.compile(r"\b(\d{1,2})\s*-\s*(\d{1,2})\b")
WIKI_SCORE = re.compile(r"(\d{1,2})\s*[–−—-]\s*(\d{1,2})")
KICKOFF = re.compile(r"^(\d{1,2}:\d{2})\s+")
WIKI_MATCH = re.compile(
    r"\{\{#invoke:\s*Football box\|main(.*?)\n\}\}",
    re.IGNORECASE | re.DOTALL,
)
RESULT_TEAM_ALIASES = {
    "SP1": {
        "Athletic Club": "Ath Bilbao",
        "CA Osasuna": "Osasuna",
        "Club Atlético de Madrid": "Ath Madrid",
        "Deportivo Alavés": "Alaves",
        "Elche CF": "Elche",
        "FC Barcelona": "Barcelona",
        "Getafe CF": "Getafe",
        "Levante UD": "Levante",
        "Málaga CF": "Malaga",
        "RC Celta de Vigo": "Celta",
        "RC Deportivo La Coruña": "La Coruna",
        "RCD Espanyol de Barcelona": "Espanol",
        "Rayo Vallecano de Madrid": "Vallecano",
        "Real Betis Balompié": "Betis",
        "Real Madrid CF": "Real Madrid",
        "Real Racing Club de Santander": "Santander",
        "Real Sociedad de Fútbol": "Sociedad",
        "Sevilla FC": "Sevilla",
        "Valencia CF": "Valencia",
        "Villarreal CF": "Villarreal",
    },
    "P1": {
        "Académico de Viseu FC": "Academico Viseu",
        "CD Nacional": "Nacional",
        "CD Santa Clara": "Santa Clara",
        "CF Estrela da Amadora": "Estrela",
        "CS Marítimo": "Maritimo",
        "Casa Pia AC": "Casa Pia",
        "FC Alverca": "Alverca",
        "FC Arouca": "Arouca",
        "FC Famalicão": "Famalicao",
        "FC Porto": "Porto",
        "GD Estoril Praia": "Estoril",
        "Gil Vicente FC": "Gil Vicente",
        "Moreirense FC": "Moreirense",
        "Rio Ave FC": "Rio Ave",
        "Sport Lisboa e Benfica": "Benfica",
        "Sporting Clube de Braga": "Sp Braga",
        "Sporting Clube de Portugal": "Sp Lisbon",
        "Vitória Guimarães": "Guimaraes",
    },
}


def download(url: str, destination: Path) -> tuple[bytes, datetime]:
    request = Request(url, headers={"User-Agent": "football-o-metry-local-archive/1.0"})
    with urlopen(request, timeout=45) as response:
        content = response.read()
    if not content:
        raise ValueError(f"Source returned an empty file: {url}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_bytes(content)
    temporary.replace(destination)
    return content, datetime.now(timezone.utc)


def archive_sources() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    manifests: list[dict[str, Any]] = []
    sources: list[dict[str, Any]] = []

    for code, config in COMPETITIONS.items():
        name = config["name"]
        csv_url = config["football_data_url"]
        csv_path = DOMESTIC_ROOT / "raw/2026-27" / f"{code}.csv"
        csv_data, csv_retrieved = download(csv_url, csv_path)
        try:
            csv_text = csv_data.decode("utf-8-sig")
        except UnicodeDecodeError:
            csv_text = csv_data.decode("latin-1")
        csv_rows = list(csv.DictReader(io.StringIO(csv_text)))
        sources.append(
            {
                "competition_code": code,
                "source_name": "football-data.co.uk",
                "url": csv_url,
                "path": csv_path,
                "retrieved_at": csv_retrieved,
                "content": csv_data,
                "rows": csv_rows,
            }
        )
        manifests.append(
            manifest_row(
                code, name, "football-data.co.uk", csv_url, csv_path,
                len(csv_rows), csv_data, csv_retrieved
            )
        )

        open_url = (
            f"https://raw.githubusercontent.com/{config['openfootball_repo']}"
            f"/master/{config['openfootball_path']}"
        )
        open_path = CURRENT_ROOT / "openfootball/raw" / f"{code}.txt"
        open_data, open_retrieved = download(open_url, open_path)
        open_text = open_data.decode("utf-8-sig")
        header = re.search(r"^#\s*Matches\s+(\d+)\s*$", open_text, re.MULTILINE)
        if not header:
            raise ValueError(f"{open_url}: missing # Matches header")
        sources.append(
            {
                "competition_code": code,
                "source_name": "OpenFootball",
                "url": open_url,
                "path": open_path,
                "retrieved_at": open_retrieved,
                "content": open_data,
                "text": open_text,
                "expected_matches": int(header.group(1)),
            }
        )
        manifests.append(
            manifest_row(
                code, name, "OpenFootball", open_url, open_path,
                int(header.group(1)), open_data, open_retrieved
            )
        )

    wikipedia_source = archive_wikipedia_source()
    sources.append(wikipedia_source)
    manifests.append(
        manifest_row(
            "UCL",
            "UEFA Champions League",
            "Wikipedia",
            wikipedia_source["url"],
            wikipedia_source["path"],
            wikipedia_source["expected_matches"],
            wikipedia_source["content"],
            wikipedia_source["retrieved_at"],
        )
    )

    CURRENT_ROOT.mkdir(parents=True, exist_ok=True)
    with MANIFEST_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        writer.writerows(manifests)
    return sources, manifests


def archive_wikipedia_source() -> dict[str, Any]:
    params = urlencode(
        {
            "action": "query",
            "prop": "revisions",
            "rvprop": "ids|timestamp|content",
            "rvslots": "main",
            "titles": WIKIPEDIA_TITLE,
            "redirects": "1",
            "format": "json",
        }
    )
    request = Request(
        f"{WIKIPEDIA_API}?{params}",
        headers={"User-Agent": "football-o-metry-local-archive/1.0 (personal project)"},
    )
    with urlopen(request, timeout=60) as response:
        payload = json.load(response)
    if "error" in payload:
        raise RuntimeError(payload["error"].get("info", "Wikimedia API error"))
    page = next(iter(payload["query"]["pages"].values()))
    revision = page["revisions"][0]
    slot = revision["slots"]["main"]
    text = slot.get("*", slot.get("content", ""))
    if not text:
        raise ValueError(f"Wikipedia page has no wikitext: {WIKIPEDIA_TITLE}")

    content = text.encode("utf-8")
    path = CURRENT_ROOT / "wikipedia/raw/2026-27_league_phase.wikitext"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(content)
    temporary.replace(path)
    return {
        "competition_code": "UCL",
        "source_name": "Wikipedia",
        "url": WIKIPEDIA_URL,
        "path": path,
        "retrieved_at": datetime.now(timezone.utc),
        "content": content,
        "text": text,
        "page_title": page["title"],
        "revision_id": str(revision["revid"]),
        "expected_matches": len(WIKI_MATCH.findall(text)),
    }


def manifest_row(
    code: str,
    name: str,
    source_name: str,
    url: str,
    path: Path,
    count: int,
    content: bytes,
    retrieved_at: datetime,
) -> dict[str, Any]:
    return {
        "competition_code": code,
        "competition_name": name,
        "source_name": source_name,
        "source_url": url,
        "local_path": str(path),
        "matches_in_source": count,
        "bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
        "retrieved_at_utc": retrieved_at.isoformat(),
    }


def wikipedia_records(source: dict[str, Any]) -> list[dict[str, Any]]:
    heading_matches = list(
        re.finditer(r"^===\s*Matchday\s+(\d+)\s*===\s*$", source["text"], re.MULTILINE)
    )
    records: list[dict[str, Any]] = []

    for match in WIKI_MATCH.finditer(source["text"]):
        fields: dict[str, str] = {}
        for line in match.group(1).splitlines():
            field = re.match(r"\s*\|\s*([^=]+?)\s*=\s*(.*?)\s*$", line)
            if field:
                fields[field.group(1).strip().lower()] = field.group(2).strip()
        required = ("date", "team1", "team2")
        if any(not fields.get(key) for key in required):
            raise ValueError(f"UCL Wikipedia match is missing a required field: {fields}")

        date_match = re.search(
            r"\{\{\s*Start date\s*\|\s*(\d{4})\s*\|\s*(\d{1,2})\s*\|\s*(\d{1,2})",
            fields["date"],
            re.IGNORECASE,
        )
        if not date_match:
            raise ValueError(f"Cannot parse UCL match date: {fields['date']!r}")
        match_date = date(
            *(int(part) for part in date_match.groups())
        ).isoformat()

        def display_team(value: str) -> str:
            link = re.search(r"\[\[([^\]]+)\]\]", value)
            if not link:
                raise ValueError(f"Cannot parse UCL team name: {value!r}")
            display = link.group(1).split("|")[-1]
            return re.sub(r"''+", "", display).strip()

        home = display_team(fields["team1"])
        away = display_team(fields["team2"])
        score_match = WIKI_SCORE.search(fields.get("score", ""))
        matchday = next(
            (
                heading.group(1)
                for heading in reversed(heading_matches)
                if heading.start() < match.start()
            ),
            None,
        )
        if matchday is None:
            raise ValueError(f"Cannot determine matchday for UCL match: {home} v {away}")
        raw_fields = fields.copy()
        raw_fields.update(
            {
                "matchday": matchday,
                "raw_match_block": match.group(0),
                "source_page_title": source["page_title"],
                "source_revision_id": source["revision_id"],
            }
        )
        key = "|".join(
            (
                "UCL",
                str(SEASON_START),
                normalized_name(home),
                normalized_name(away),
            )
        )
        records.append(
            {
                "competition_code": "UCL",
                "competition_name": "UEFA Champions League",
                "season": "2026/27",
                "season_start_year": SEASON_START,
                "match_date": match_date,
                "kickoff_time": parse_time(
                    next(iter(re.findall(r"\b\d{1,2}:\d{2}\b", fields.get("time", ""))), None)
                ),
                "stage": f"league_phase_matchday_{matchday}",
                "status": "finished" if score_match else "scheduled",
                "home_team": home,
                "away_team": away,
                "home_score": int(score_match.group(1)) if score_match else None,
                "away_score": int(score_match.group(2)) if score_match else None,
                "half_time_home_score": None,
                "half_time_away_score": None,
                "penalty_home_score": None,
                "penalty_away_score": None,
                "went_to_extra_time": False,
                "home_stats": {},
                "away_stats": {},
                "raw_payload": raw_fields,
                "source_name": "Wikipedia",
                "source_match_key": key,
                "source_url": source["url"],
                "source_license": "CC BY-SA 4.0",
                "source_revision_id": source["revision_id"],
                "source_retrieved_at": source["retrieved_at"],
            }
        )

    if len(records) != source["expected_matches"]:
        raise ValueError(
            f"Parsed {len(records)} UCL league-phase matches, "
            f"source has {source['expected_matches']} match boxes"
        )
    return records


def domestic_result_records(
    source: dict[str, Any],
) -> list[dict[str, Any]]:
    code = source["competition_code"]
    config = COMPETITIONS[code]
    name = config["name"]
    records: list[dict[str, Any]] = []

    for line_number, row in enumerate(source["rows"], start=2):
        if not row.get("Date") or not row.get("HomeTeam") or not row.get("AwayTeam"):
            continue
        home_score = parse_int(row.get("FTHG"))
        away_score = parse_int(row.get("FTAG"))
        if home_score is None or away_score is None:
            continue
        match_date = parse_match_date(row["Date"])
        home = row["HomeTeam"].strip()
        away = row["AwayTeam"].strip()
        raw = {
            key.strip(): value.strip() if isinstance(value, str) else value
            for key, value in row.items()
            if key is not None and value is not None
        }
        raw.update(
            {
                "archive_path": str(source["path"].relative_to(DOMESTIC_ROOT)),
                "source_line": line_number,
            }
        )
        records.append(
            {
                "competition_code": code,
                "competition_name": name,
                "season": "2026/27",
                "season_start_year": SEASON_START,
                "match_date": match_date,
                "kickoff_time": parse_time(row.get("Time")),
                "stage": None,
                "status": "finished",
                "home_team": home,
                "away_team": away,
                "home_score": home_score,
                "away_score": away_score,
                "half_time_home_score": parse_int(row.get("HTHG")),
                "half_time_away_score": parse_int(row.get("HTAG")),
                "penalty_home_score": None,
                "penalty_away_score": None,
                "went_to_extra_time": False,
                "home_stats": domestic_stats(row, 0),
                "away_stats": domestic_stats(row, 1),
                "raw_payload": raw,
                "source_name": "football-data.co.uk",
                "source_match_key": source_key(
                    code, SEASON_START, match_date, home, away
                ),
                "source_url": source["url"],
                "source_license": "Source terms apply; see provider URL",
                "source_revision_id": None,
                "source_retrieved_at": source["retrieved_at"],
            }
        )
    return records


def openfootball_date(value: str) -> date | None:
    match = DATE_HEADER.match(value.strip())
    if not match:
        return None
    month_text, day_text, explicit_year = match.groups()
    month = datetime.strptime(month_text, "%b").month
    year = int(explicit_year) if explicit_year else SEASON_START + (month < 7)
    return date(year, month, int(day_text))


def openfootball_records(
    source: dict[str, Any],
    today: date,
    played_records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    code = source["competition_code"]
    name = COMPETITIONS[code]["name"]
    records: list[dict[str, Any]] = []
    current_date: date | None = None
    stage: str | None = None
    total_matches = 0
    played_pairs = {
        (normalized_name(record["home_team"]), normalized_name(record["away_team"]))
        for record in played_records
    }

    for line_number, line in enumerate(source["text"].splitlines(), start=1):
        heading = re.match(r"^\s*▪\s*(.*?)\s*$", line)
        if heading:
            stage = heading.group(1).strip()
            continue
        parsed_date = openfootball_date(line)
        if parsed_date:
            current_date = parsed_date
            continue
        if " v " not in line:
            continue
        if current_date is None:
            raise ValueError(f"{source['path']}:{line_number}: match before date header")

        score_match = SCORE.search(line)
        team_text = line[: score_match.start()] if score_match else line
        kickoff_match = KICKOFF.match(team_text.strip())
        kickoff = parse_time(kickoff_match.group(1)) if kickoff_match else None
        if kickoff_match:
            team_text = team_text.strip()[kickoff_match.end() :]
        teams = re.split(r"\s+v\s+", team_text.strip(), maxsplit=1)
        if len(teams) != 2 or not all(team.strip() for team in teams):
            raise ValueError(f"{source['path']}:{line_number}: cannot parse match line")
        total_matches += 1

        if score_match:
            continue
        home = teams[0].strip()
        away = re.sub(r"\s*\[.*$", "", teams[1]).strip()
        aliases = RESULT_TEAM_ALIASES.get(code, {})
        result_home = aliases.get(home, home)
        result_away = aliases.get(away, away)
        if (
            normalized_name(result_home),
            normalized_name(result_away),
        ) in played_pairs:
            continue
        status = "scheduled"
        if current_date < today:
            if not aliases:
                continue
            status = "postponed"
        date_text = current_date.isoformat()
        stable_key = "|".join(
            (
                code,
                str(SEASON_START),
                normalized_name(home),
                normalized_name(away),
            )
        )
        records.append(
            {
                "competition_code": code,
                "competition_name": name,
                "season": "2026/27",
                "season_start_year": SEASON_START,
                "match_date": date_text,
                "kickoff_time": kickoff,
                "stage": stage,
                "status": status,
                "home_team": home,
                "away_team": away,
                "home_score": None,
                "away_score": None,
                "half_time_home_score": None,
                "half_time_away_score": None,
                "penalty_home_score": None,
                "penalty_away_score": None,
                "went_to_extra_time": False,
                "home_stats": {},
                "away_stats": {},
                "raw_payload": {
                    "source_line": line.strip(),
                    "source_file": str(source["path"].relative_to(CURRENT_ROOT)),
                    "source_line_number": line_number,
                    "source_stage": stage,
                },
                "source_name": "OpenFootball",
                "source_match_key": stable_key,
                "source_url": source["url"],
                "source_license": "CC0-1.0",
                "source_revision_id": None,
                "source_retrieved_at": source["retrieved_at"],
            }
        )

    if total_matches != source["expected_matches"]:
        raise ValueError(
            f"{source['path']}: parsed {total_matches}, "
            f"header reports {source['expected_matches']}"
        )
    return records, total_matches


def json_value(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def write_import_csv(records: list[dict[str, Any]]) -> None:
    IMPORT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with IMPORT_CSV.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=IMPORT_COLUMNS)
        writer.writeheader()
        for record in records:
            row = record.copy()
            for key in ("home_stats", "away_stats", "raw_payload"):
                row[key] = json_value(record[key])
            row["source_retrieved_at"] = record["source_retrieved_at"].isoformat()
            writer.writerow(row)


def copy_stage() -> None:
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
        DELETE FROM football.matches AS existing
        WHERE existing.season_start_year = 2026
          AND (
              (
                  existing.source_name = 'OpenFootball'
                  AND existing.competition_code IN ('E0', 'SP1', 'I1', 'P1', 'F1')
              )
              OR (
                  existing.source_name = 'Wikipedia'
                  AND existing.competition_code = 'UCL'
              )
          )
          AND NOT EXISTS (
              SELECT 1
              FROM football.match_import_stage AS incoming
              WHERE incoming.source_name = existing.source_name
                AND incoming.source_match_key = existing.source_match_key
          );
        INSERT INTO football.matches ({columns})
        SELECT {columns} FROM football.match_import_stage
        ON CONFLICT (source_name, source_match_key) DO UPDATE
        SET {updates}, updated_at = now();
        TRUNCATE football.match_import_stage;
        COMMIT;
    """
    run_sql(sql)


def verify(records: list[dict[str, Any]]) -> None:
    expected: dict[str, int] = {}
    for record in records:
        key = f"{record['competition_code']}|{record['source_name']}"
        expected[key] = expected.get(key, 0) + 1
    query = """
        SELECT competition_code || '|' || source_name || '|' || count(*)
        FROM football.matches
        WHERE season_start_year = 2026
          AND competition_code IN ('E0', 'SP1', 'I1', 'P1', 'F1', 'UCL')
        GROUP BY competition_code, source_name
        ORDER BY competition_code, source_name;
    """
    result = run_sql(query, capture=True)
    actual = {
        f"{code}|{source}": int(count)
        for code, source, count in (
            line.split("|", 2) for line in result.splitlines() if line
        )
    }
    if actual != expected:
        raise RuntimeError(f"Database source counts differ: expected {expected}, got {actual}")
    print("Imported season totals:")
    print(run_sql(
        "SELECT competition_code || '|' || status || '|' || count(*) "
        "FROM football.matches WHERE season_start_year = 2026 "
        "AND competition_code IN ('E0', 'SP1', 'I1', 'P1', 'F1', 'UCL') "
        "GROUP BY competition_code, status ORDER BY competition_code, status",
        capture=True,
    ))


def main() -> int:
    sources, _ = archive_sources()
    by_source = {
        (source["competition_code"], source["source_name"]): source
        for source in sources
    }
    records: list[dict[str, Any]] = []
    fixture_total = 0
    expected_total = 0

    for code in COMPETITIONS:
        results = domestic_result_records(by_source[(code, "football-data.co.uk")])
        if not results:
            raise ValueError(f"No played matches found for {code}")
        records.extend(results)
        fixtures, scheduled_total = openfootball_records(
            by_source[(code, "OpenFootball")], date.today(), results
        )
        records.extend(fixtures)
        fixture_total += len(fixtures)
        expected_total += scheduled_total

    if len(records) != expected_total:
        raise ValueError(
            f"Prepared {len(records)} results/fixtures, but source schedules "
            f"contain {expected_total} matches; refusing partial import"
        )
    domestic_total = len(records)
    ucl_records = wikipedia_records(by_source[("UCL", "Wikipedia")])
    records.extend(ucl_records)
    keys = {
        (record["source_name"], record["source_match_key"]) for record in records
    }
    if len(keys) != len(records):
        raise ValueError("Current-season sources contain duplicate import keys")
    if not fixture_total:
        raise ValueError("No future fixtures found; refusing to alter the database")

    print(
        f"Prepared {len(records):,} records: "
        f"{domestic_total - fixture_total:,} domestic results, "
        f"{fixture_total:,} domestic fixtures, and {len(ucl_records):,} "
        f"Champions League matches."
    )
    write_import_csv(records)

    schema_file = Path(__file__).resolve().parents[1] / "db/001_matches.sql"
    with schema_file.open("rb") as file:
        subprocess.run(psql_args(interactive=True), stdin=file, check=True)
    copy_stage()
    merge_stage()
    verify(records)
    print(f"Source manifest: {MANIFEST_PATH}")
    print(f"Archived import CSV: {IMPORT_CSV}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (
        OSError,
        ValueError,
        subprocess.CalledProcessError,
        RuntimeError,
    ) as error:
        print(f"2026/27 import failed: {error}", file=sys.stderr)
        raise SystemExit(1)
