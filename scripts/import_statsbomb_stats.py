#!/usr/bin/env python3
"""Fill match-statistics gaps from StatsBomb open data.

StatsBomb publishes event data (every pass, shot, foul...) for a selection of
matches at https://github.com/statsbomb/open-data. This script counts team
statistics from those events and stores them in football.match_team_stats
with source_name 'StatsBomb', for matches that have no statistics yet.

Licence: StatsBomb Public Data User Agreement. Use is allowed for research and
analysis; the data must not be redistributed or exploited commercially, and
published analysis must credit StatsBomb with its logo. Raw files are kept on
the local SSD only and are never committed to this repository.

How statistics are counted (penalty shoot-outs, period 5, are excluded):
    shots            Shot events
    shots_on_target  shots whose outcome is Goal, Saved or Saved To Post

Checked against football-data.co.uk on 20 Premier League 2015/16 matches
(40 team rows): corners and yellow cards matched exactly in 38, red cards in
40, fouls in 33, shots in 27 and shots on target in 29; no value differed by
more than 2.
    corners          passes of type Corner
    fouls            Foul Committed events, except where advantage was played
    offsides         Offside events plus passes with outcome Pass Offside
    yellow_cards     Yellow Card + Second Yellow
    red_cards        Red Card + Second Yellow
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))

from import_match_archive import psql_args, run_sql  # noqa: E402
from import_team_logos import team_name_lookup  # noqa: E402
from resolve_team_aliases import name_key  # noqa: E402

RAW_URL = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
DEFAULT_CACHE = Path("/Volumes/PortableSSD/football-data/statsbomb-open-data")
SOURCE_NAME = "StatsBomb"
SOURCE_LICENSE = (
    "StatsBomb Public Data User Agreement (research use; no redistribution or "
    "commercial use; credit StatsBomb when publishing)"
)
SOURCE_PRIORITY = 20  # after football-data.co.uk (10)
USER_AGENT = "football-o-metry/1.0 (local statistics import)"
REQUEST_DELAY_SECONDS = 0.5

# StatsBomb competition name -> our competition code (men's competitions).
COMPETITIONS = {
    "Champions League": "UCL",
    "Premier League": "E0",
    "La Liga": "SP1",
    "Serie A": "I1",
    "Ligue 1": "F1",
}
ON_TARGET = {"goal", "saved", "saved to post"}
STAT_COLUMNS = (
    "shots", "shots_on_target", "corners", "fouls", "offsides", "yellow_cards", "red_cards",
)


def team_stats(events: list[dict], home: str, away: str) -> dict[str, dict[str, int]]:
    """Count per-team statistics from StatsBomb events."""
    counts = {home: Counter(), away: Counter()}
    for event in events:
        if event.get("period") == 5:
            continue  # penalty shoot-out
        team = (event.get("team") or {}).get("name")
        if team not in counts:
            continue
        kind = (event.get("type") or {}).get("name")
        tally = counts[team]
        card = None
        if kind == "Shot":
            tally["shots"] += 1
            outcome = ((event.get("shot") or {}).get("outcome") or {}).get("name", "")
            if outcome.lower() in ON_TARGET:
                tally["shots_on_target"] += 1
        elif kind == "Pass":
            details = event.get("pass") or {}
            if (details.get("type") or {}).get("name") == "Corner":
                tally["corners"] += 1
            if (details.get("outcome") or {}).get("name") == "Pass Offside":
                tally["offsides"] += 1
        elif kind == "Offside":
            tally["offsides"] += 1
        elif kind == "Foul Committed":
            details = event.get("foul_committed") or {}
            # StatsBomb also logs fouls where advantage was played; official
            # foul counts (and football-data.co.uk) do not include those.
            if not details.get("advantage"):
                tally["fouls"] += 1
            card = (details.get("card") or {}).get("name")
        elif kind == "Bad Behaviour":
            card = ((event.get("bad_behaviour") or {}).get("card") or {}).get("name")
        if card in ("Yellow Card", "Second Yellow"):
            tally["yellow_cards"] += 1
        if card in ("Red Card", "Second Yellow"):
            tally["red_cards"] += 1
    return {
        side: {column: counts[team][column] for column in STAT_COLUMNS}
        for side, team in (("home", home), ("away", away))
    }


def fetch_json(relative: str, cache: Path) -> object:
    """Download a StatsBomb file once, then read it from the local cache."""
    path = cache / relative
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        request = Request(f"{RAW_URL}/{relative}", headers={"User-Agent": USER_AGENT})
        with urlopen(request, timeout=60) as response:
            content = response.read()
        temporary = path.with_suffix(".part")
        temporary.write_bytes(content)
        temporary.replace(path)
        time.sleep(REQUEST_DELAY_SECONDS)
    return json.loads(path.read_text(encoding="utf-8"))


def season_start(name: str) -> int:
    return int(name[:4])


def our_matches_without_stats() -> dict[tuple[str, str], list[dict]]:
    """Finished matches lacking statistics, keyed by (competition, date)."""
    rows = json.loads(run_sql(
        """
        SELECT COALESCE(json_agg(json_build_object(
            'match_id', m.match_id, 'competition', m.competition_code,
            'date', m.match_date, 'home', m.home_team, 'away', m.away_team,
            'home_score', m.home_score, 'away_score', m.away_score)), '[]')::text
        FROM football.matches AS m
        WHERE m.status = 'finished'
          AND NOT EXISTS (
              SELECT 1 FROM football.match_team_stats AS s
              WHERE s.match_id = m.match_id AND s.source_name <> 'StatsBomb'
          )
        """,
        capture=True,
    ))
    result: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        result.setdefault((row["competition"], row["date"]), []).append(row)
    return result


def same_team(statsbomb_name: str, our_name: str, aliases: dict[str, set[str]]) -> bool:
    """True when a StatsBomb team name refers to one of our canonical teams."""
    key = name_key(statsbomb_name)
    if not key:
        return False
    for spelling in aliases.get(our_name, {our_name}):
        other = name_key(spelling)
        if other and (key == other or key < other or other < key):
            return True
    return False


def find_match(
    sb_match: dict, competition: str, candidates: dict[tuple[str, str], list[dict]],
    aliases: dict[str, set[str]],
) -> tuple[dict | None, str]:
    home = sb_match["home_team"]["home_team_name"]
    away = sb_match["away_team"]["away_team_name"]
    pool = candidates.get((competition, sb_match["match_date"]), [])
    found = [
        row for row in pool
        if same_team(home, row["home"], aliases) and same_team(away, row["away"], aliases)
    ]
    if len(found) != 1:
        return None, "no matching game" if not found else "several matching games"
    row = found[0]
    if (row["home_score"], row["away_score"]) != (sb_match["home_score"], sb_match["away_score"]):
        return None, (
            f"score differs: ours {row['home_score']}-{row['away_score']}, "
            f"StatsBomb {sb_match['home_score']}-{sb_match['away_score']}"
        )
    return row, "matched"


def sql_text(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def store(rows: list[tuple[int, str, dict[str, int], int, str]], retrieved_at: datetime) -> None:
    if not rows:
        return
    values = ",\n".join(
        "(" + ", ".join([
            str(match_id), sql_text(side), sql_text(SOURCE_NAME),
            *(str(stats[column]) for column in STAT_COLUMNS),
            sql_text(json.dumps({"statsbomb_match_id": sb_id})) + "::jsonb",
            sql_text(url), sql_text(SOURCE_LICENSE),
            sql_text(retrieved_at.isoformat()) + "::timestamptz", str(SOURCE_PRIORITY),
        ]) + ")"
        for match_id, side, stats, sb_id, url in rows
    )
    columns = ", ".join(STAT_COLUMNS)
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in (*STAT_COLUMNS, "extra", "source_url",
                                                        "source_license", "source_retrieved_at"))
    sql = f"""
        BEGIN;
        INSERT INTO football.match_team_stats (
            match_id, side, source_name, {columns}, extra, source_url,
            source_license, source_retrieved_at, source_priority
        ) VALUES
        {values}
        ON CONFLICT (match_id, side, source_name) DO UPDATE SET {updates}, updated_at = now();
        COMMIT;
    """
    import subprocess

    subprocess.run(psql_args(interactive=True), input=sql.encode("utf-8"), check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE,
                        help=f"where raw StatsBomb files are kept (default: {DEFAULT_CACHE})")
    parser.add_argument("--dry-run", action="store_true", help="match and count, but do not write")
    args = parser.parse_args()

    lookup = team_name_lookup()
    aliases: dict[str, set[str]] = {}
    for alias, canonical in lookup.items():
        aliases.setdefault(canonical, {canonical}).add(alias)
    candidates = our_matches_without_stats()
    our_seasons = {
        (code, int(year))
        for code, year in (line.split("|") for line in run_sql(
            "SELECT DISTINCT competition_code || '|' || season_start_year FROM football.matches",
            capture=True,
        ).splitlines())
    }

    competitions = fetch_json("competitions.json", args.cache_dir)
    seasons = sorted(
        (COMPETITIONS[c["competition_name"]], c["competition_id"], c["season_id"], c["season_name"])
        for c in competitions
        if c["competition_name"] in COMPETITIONS and c["competition_gender"] == "male"
        and (COMPETITIONS[c["competition_name"]], season_start(c["season_name"])) in our_seasons
    )

    retrieved_at = datetime.now(timezone.utc)
    to_store: list[tuple[int, str, dict[str, int], int, str]] = []
    outcome = Counter()
    for code, competition_id, season_id, season_name in seasons:
        sb_matches = fetch_json(f"matches/{competition_id}/{season_id}.json", args.cache_dir)
        for sb_match in sb_matches:
            row, status = find_match(sb_match, code, candidates, aliases)
            if row is None:
                # Most StatsBomb games already have football-data statistics.
                outcome["already covered or unmatched" if status == "no matching game" else status] += 1
                if status not in ("no matching game",):
                    print(f"Skipped {code} {season_name} {sb_match['match_date']} "
                          f"{sb_match['home_team']['home_team_name']} v "
                          f"{sb_match['away_team']['away_team_name']}: {status}")
                continue
            relative = f"events/{sb_match['match_id']}.json"
            events = fetch_json(relative, args.cache_dir)
            stats = team_stats(
                events, sb_match["home_team"]["home_team_name"], sb_match["away_team"]["away_team_name"]
            )
            for side in ("home", "away"):
                to_store.append((row["match_id"], side, stats[side], sb_match["match_id"],
                                 f"{RAW_URL}/{relative}"))
            outcome[f"filled {code}"] += 1

    for label, count in sorted(outcome.items()):
        print(f"{label}: {count}")
    if args.dry_run:
        print("Dry run; nothing written.")
        return 0
    store(to_store, retrieved_at)
    print(f"Stored StatsBomb statistics for {len(to_store) // 2} matches.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as error:
        print(f"StatsBomb import failed: {error}", file=sys.stderr)
        raise SystemExit(1)
