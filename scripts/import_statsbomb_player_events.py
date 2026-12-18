#!/usr/bin/env python3
"""Per-player, per-match touch data for a club, from StatsBomb Open Data.

For every match of the club in StatsBomb Open Data (men's competitions), this
reads the event and lineup files and stores one row per player of that club
in football.player_match_events:

* minutes, starting or not, positions played;
* touches, with their average position, a 12 x 8 grid of counts, the split
  by the position he was playing at the time, and every touch's location;
* passes (completed), key passes, shots, goals, dribbles (completed),
  carries, ball recoveries, interceptions, tackles, clearances, fouls won.

A "touch" is an on-ball event: a pass, a received ball, a shot, a dribble, a
ball recovery, a clearance, an interception, a block, a miscontrol, a
goalkeeper action, a tackle, a 50/50 or being dispossessed. Carries are
counted separately, because a carry joins two touches.

Players are linked to football.players by name (StatsBomb nickname first),
among players with a career spell at the club or currently there.

StatsBomb's licence allows research use with credit and forbids
redistributing the data; the raw files stay in the SSD cache.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))

from import_match_archive import psql_args, run_sql  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_FILE = ROOT / "db/007_player_match_events.sql"
RAW_URL = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
SOURCE_PAGE = "https://github.com/statsbomb/open-data"
DEFAULT_CACHE = Path("/Volumes/PortableSSD/football-data/statsbomb-open-data")
SOURCE_LICENSE = (
    "StatsBomb Public Data User Agreement (research use; no redistribution or "
    "commercial use; credit StatsBomb when publishing)"
)
USER_AGENT = "football-o-metry/1.0 (local statistics import)"
REQUEST_DELAY_SECONDS = 0.5

TOUCH_TYPES = {
    "Pass", "Ball Receipt*", "Shot", "Dribble", "Ball Recovery", "Clearance",
    "Interception", "Block", "Miscontrol", "Goal Keeper", "50/50", "Dispossessed",
}
GRID_COLUMNS, GRID_ROWS = 12, 8


def fetch_json(relative: str, cache: Path) -> object:
    path = cache / relative
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(5):
            try:
                request = Request(f"{RAW_URL}/{relative}", headers={"User-Agent": USER_AGENT})
                with urlopen(request, timeout=120) as response:
                    content = response.read()
                break
            except OSError:
                if attempt == 4:
                    raise
                time.sleep(10 * (attempt + 1))
        temporary = path.with_suffix(".part")
        temporary.write_bytes(content)
        temporary.replace(path)
        time.sleep(REQUEST_DELAY_SECONDS)
    return json.loads(path.read_text(encoding="utf-8"))


def plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z ]", "", text.lower().replace("-", " ")).strip()


def clock(text: str | None) -> float | None:
    if not text:
        return None
    minutes, seconds = text.split(":")[:2]
    return int(minutes) + int(seconds) / 60


def is_touch(event: dict) -> bool:
    kind = event["type"]["name"]
    if kind not in TOUCH_TYPES or "location" not in event:
        return False
    if kind == "Ball Receipt*":
        return "outcome" not in event.get("ball_receipt", {})  # failed receipts are not touches
    if kind == "Goal Keeper":
        return event.get("goalkeeper", {}).get("type", {}).get("name") not in ("Shot Faced", "Goal Conceded")
    return True


def empty_stats() -> dict:
    return {
        "touches": 0, "passes": 0, "passes_completed": 0, "shots": 0, "goals": 0, "key_passes": 0,
        "dribbles": 0, "dribbles_completed": 0, "carries": 0, "ball_recoveries": 0,
        "interceptions": 0, "tackles": 0, "clearances": 0, "fouls_won": 0,
        "points": [], "grid": [0] * (GRID_COLUMNS * GRID_ROWS), "by_position": defaultdict(list),
    }


def player_stats(events: list[dict], team: str) -> dict[int, dict]:
    """Aggregate the team's events per player."""
    stats: dict[int, dict] = defaultdict(empty_stats)
    for event in events:
        player = event.get("player")
        if not player or event.get("team", {}).get("name") != team:
            continue
        s = stats[player["id"]]
        kind = event["type"]["name"]
        if kind == "Pass":
            s["passes"] += 1
            details = event.get("pass", {})
            if "outcome" not in details:
                s["passes_completed"] += 1
            if details.get("shot_assist") or details.get("goal_assist"):
                s["key_passes"] += 1
        elif kind == "Shot":
            s["shots"] += 1
            if event.get("shot", {}).get("outcome", {}).get("name") == "Goal":
                s["goals"] += 1
        elif kind == "Dribble":
            s["dribbles"] += 1
            if event.get("dribble", {}).get("outcome", {}).get("name") == "Complete":
                s["dribbles_completed"] += 1
        elif kind == "Carry":
            s["carries"] += 1
        elif kind == "Ball Recovery" and not event.get("ball_recovery", {}).get("recovery_failure"):
            s["ball_recoveries"] += 1
        elif kind == "Interception":
            s["interceptions"] += 1
        elif kind == "Duel" and event.get("duel", {}).get("type", {}).get("name") == "Tackle":
            s["tackles"] += 1
        elif kind == "Clearance":
            s["clearances"] += 1
        elif kind == "Foul Won":
            s["fouls_won"] += 1

        touch = is_touch(event) or (kind == "Duel" and event.get("duel", {}).get("type", {}).get("name") == "Tackle"
                                    and "location" in event)
        if touch:
            x = min(max(float(event["location"][0]), 0.0), 120.0)
            y = min(max(float(event["location"][1]), 0.0), 80.0)
            s["touches"] += 1
            s["points"].append([round(x, 1), round(y, 1)])
            column = min(int(x // 10), GRID_COLUMNS - 1)
            row = min(int(y // 10), GRID_ROWS - 1)
            s["grid"][row * GRID_COLUMNS + column] += 1
            s["by_position"][event.get("position", {}).get("name", "Unknown")].append((x, y))
    return stats


def minutes_played(positions: list[dict], match_end: float) -> int:
    total = 0.0
    for spell in positions:
        start = clock(spell.get("from")) or 0.0
        end = clock(spell.get("to"))
        total += max((match_end if end is None else end) - start, 0.0)
    return round(total)


BORN: dict[int, str | None] = {}
NAME_OF: dict[int, str] = {}


def link_players(club_team_name: str) -> dict[str, int]:
    """Normalised name -> player_id for everyone linked to the club."""
    rows = run_sql(f"""
        SELECT DISTINCT p.player_id, p.full_name, coalesce(p.date_of_birth::text, '')
        FROM football.players p
        LEFT JOIN football.player_career c ON c.player_id = p.player_id
        LEFT JOIN football.teams t ON t.team_id = c.team_id OR t.team_id = p.current_team_id
        WHERE t.team_name = '{club_team_name.replace("'", "''")}';
    """, capture=True)
    names: dict[str, int] = {}
    ambiguous: set[str] = set()
    for line in rows.splitlines():
        player_id, name, born = line.split("|", 2)
        BORN[int(player_id)] = born or None
        NAME_OF[int(player_id)] = name
        key = plain(name)
        if key in names and names[key] != int(player_id):
            ambiguous.add(key)
        names[key] = int(player_id)
    for key in ambiguous:
        del names[key]
    # Last resort: a surname (5+ letters) that only one club player has,
    # e.g. "Daniel Carvajal" -> "Dani Carvajal".
    surname_owner: dict[str, set[int]] = defaultdict(set)
    for key, player_id in names.items():
        for word in key.split()[1:]:
            if len(word) >= 5:
                surname_owner[word].add(player_id)
    for word, owners in surname_owner.items():
        if len(owners) == 1:
            names.setdefault(f"surname:{word}", next(iter(owners)))
    return names


def plausible(player_id: int, first_word: str, our_name: str, match_date: str) -> bool:
    """Guard for surname-only links: same first initial and a playing age."""
    if not our_name or plain(our_name)[:1] != first_word[:1]:
        return False
    born = BORN.get(player_id)
    if born is None:
        return False
    age = int(match_date[:4]) - int(born[:4])
    return 15 <= age <= 45


def match_player(lineup_entry: dict, names: dict[str, int], match_date: str = "2015-01-01") -> int | None:
    candidates = []
    if lineup_entry.get("player_nickname"):
        candidates.append(lineup_entry["player_nickname"])
    full = lineup_entry["player_name"]
    candidates.append(full)
    words = plain(full).split()
    if len(words) >= 3:
        candidates += [" ".join(words[:2]), f"{words[0]} {words[-1]}", " ".join(words[:-1])]
    for candidate in candidates:
        player_id = names.get(plain(candidate))
        if player_id:
            return player_id
    for word in words[1:]:
        player_id = names.get(f"surname:{word}")
        if player_id and plausible(player_id, words[0], NAME_OF.get(player_id, ""), match_date):
            return player_id
    return None


def sql(value: object) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--team", default="Real Madrid", help="team name as StatsBomb writes it")
    parser.add_argument("--club", default="Real Madrid CF", help="our football.teams name for linking")
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not args.cache.parent.exists():
        parser.error(f"cache parent {args.cache.parent} is missing (is the SSD mounted?)")
    retrieved_at = datetime.now(timezone.utc)

    names = link_players(args.club)
    rows: list[str] = []
    unmatched: dict[str, int] = defaultdict(int)
    matches = 0
    for competition in fetch_json("competitions.json", args.cache):
        if competition.get("competition_gender") != "male":
            continue
        for match in fetch_json(f"matches/{competition['competition_id']}/{competition['season_id']}.json", args.cache):
            home_name = match["home_team"]["home_team_name"]
            away_name = match["away_team"]["away_team_name"]
            if args.team not in (home_name, away_name):
                continue
            matches += 1
            home = home_name == args.team
            match_id = match["match_id"]
            events = fetch_json(f"events/{match_id}.json", args.cache)
            lineups = fetch_json(f"lineups/{match_id}.json", args.cache)
            match_end = max((e["minute"] + e["second"] / 60 for e in events), default=90.0)
            stats = player_stats(events, args.team)
            lineup = next((t["lineup"] for t in lineups if t["team_name"] == args.team), [])
            for entry in lineup:
                positions = entry.get("positions") or []
                if not positions:
                    continue  # unused substitute
                s = stats.get(entry["player_id"], empty_stats())
                player_id = match_player(entry, names, match["match_date"])
                display = entry.get("player_nickname") or entry["player_name"]
                if player_id is None:
                    unmatched[display] += 1
                points = s["points"]
                avg_x = round(sum(p[0] for p in points) / len(points), 1) if points else None
                avg_y = round(sum(p[1] for p in points) / len(points), 1) if points else None
                by_position = {
                    name: {
                        "touches": len(spots),
                        "avg_x": round(sum(p[0] for p in spots) / len(spots), 1),
                        "avg_y": round(sum(p[1] for p in spots) / len(spots), 1),
                    }
                    for name, spots in s["by_position"].items()
                }
                played = list(dict.fromkeys(spell["position"] for spell in positions))
                rows.append("(" + ", ".join([
                    str(match_id), str(entry["player_id"]), sql(player_id), sql(display), sql(args.team),
                    sql(away_name if home else home_name), sql(competition["competition_name"]),
                    sql(competition["season_name"]), sql(match["match_date"]) + "::date", sql(home),
                    sql(match["home_score"] if home else match["away_score"]),
                    sql(match["away_score"] if home else match["home_score"]),
                    sql(any(spell.get("start_reason") == "Starting XI" for spell in positions)),
                    str(minutes_played(positions, match_end)),
                    "ARRAY[" + ", ".join(sql(p) for p in played) + "]::text[]",
                    *(str(s[k]) for k in ("touches", "passes", "passes_completed", "shots", "goals",
                                          "key_passes", "dribbles", "dribbles_completed", "carries",
                                          "ball_recoveries", "interceptions", "tackles", "clearances",
                                          "fouls_won")),
                    sql(avg_x), sql(avg_y),
                    "ARRAY[" + ", ".join(map(str, s["grid"])) + "]::smallint[]",
                    sql(json.dumps(by_position, ensure_ascii=False)) + "::jsonb",
                    sql(json.dumps(points)) + "::jsonb",
                    sql(f"{SOURCE_PAGE}/blob/master/data/events/{match_id}.json"),
                    sql(SOURCE_LICENSE), sql(retrieved_at.isoformat()) + "::timestamptz",
                ]) + ")")
            print(f"  {match['match_date']} {home_name} {match['home_score']}-{match['away_score']} {away_name}",
                  file=sys.stderr)

    linked = len(rows) - sum(unmatched.values())
    print(f"{matches} matches, {len(rows)} player rows, {linked} linked to football.players", file=sys.stderr)
    if unmatched:
        print("not linked: " + ", ".join(f"{k} ({v})" for k, v in sorted(unmatched.items())), file=sys.stderr)
    if args.dry_run or not rows:
        return 0

    columns = ("statsbomb_match_id, statsbomb_player_id, player_id, player_name, team_name, opponent_name, "
               "competition_name, season_name, match_date, home, team_score, opponent_score, started, "
               "minutes, positions, touches, passes, passes_completed, shots, goals, key_passes, dribbles, "
               "dribbles_completed, carries, ball_recoveries, interceptions, tackles, clearances, fouls_won, "
               "avg_x, avg_y, touch_grid, touches_by_position, touch_points, source_url, source_license, "
               "source_retrieved_at")
    statements = [SCHEMA_FILE.read_text(encoding="utf-8"), "BEGIN;",
                  f"DELETE FROM football.player_match_events WHERE team_name = {sql(args.team)};"]
    for start in range(0, len(rows), 200):
        statements.append(f"INSERT INTO football.player_match_events ({columns}) VALUES\n"
                          + ",\n".join(rows[start:start + 200]) + ";")
    statements.append("COMMIT;")
    subprocess.run(psql_args(interactive=True), input="\n".join(statements).encode("utf-8"), check=True)
    print("stored", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
