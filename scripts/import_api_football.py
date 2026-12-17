#!/usr/bin/env python3
"""Per-match player data and home grounds from API-Football (api-sports.io), on a free key.

The free plan allows 100 requests a day, so every call is made to count:

* ``/status`` is checked first; API-Football does not charge for it.
* ``/fixtures?team=T&season=Y`` lists a club's whole season in one call.
* ``/fixtures?ids=a-b-...`` returns line-ups, events and every player's statistics for up to
  20 finished matches in one call.
* ``/teams?league=L&season=Y`` returns every club in a league with its home ground in one call.
* Every successful response is cached on the SSD and never requested again (finished matches do not
  change). Errors are never cached.
* Seasons the plan cannot reach are remembered from the API's own error message, so no call is spent
  on them twice.
* The run stops cleanly when the day's quota falls to ``--reserve``; the next run resumes from the
  cache and the database.

The key is read from ``API_FOOTBALL_KEY`` or from ``~/.config/football-o-metry/api-football.key``
(outside the repository). It is sent only to API-Football and never printed or stored.

    python3 scripts/import_api_football.py status
    python3 scripts/import_api_football.py stadiums
    python3 scripts/import_api_football.py club --team "Real Madrid CF" --api-team 541
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_players as ip  # noqa: E402
from resolve_team_aliases import name_key  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_FILE = ROOT / "db/009_api_football.sql"
API = "https://v3.football.api-sports.io"
KEY_FILE = Path.home() / ".config/football-o-metry/api-football.key"
DEFAULT_CACHE = Path("/Volumes/PortableSSD/football-data/api-football")
USER_AGENT = "football-o-metry/1.0 (local import)"
SOURCE_LICENSE = "API-Football (api-sports.io), personal use under the account's terms"

# Competitions in football.matches and their API-Football league ids.
LEAGUES = {"E0": 39, "SP1": 140, "I1": 135, "F1": 61, "P1": 94, "UCL": 2}
FRIENDLY_LEAGUES = {10, 667}  # international and club friendlies
FINISHED = {"FT", "AET", "PEN"}
SETTLED = FINISHED | {"PST", "CANC", "ABD", "AWD", "WO"}
BATCH = 20


class BudgetExhausted(Exception):
    pass


class PlanRestricted(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        found = re.search(r"from (\d{4}) to (\d{4})", message)
        self.first, self.last = (int(found[1]), int(found[2])) if found else (None, None)


def read_key() -> str:
    key = os.environ.get("API_FOOTBALL_KEY", "").strip()
    if not key and KEY_FILE.exists():
        key = KEY_FILE.read_text(encoding="utf-8").strip()
    if not key:
        raise SystemExit(f"No API key: set API_FOOTBALL_KEY or write it to {KEY_FILE}")
    return key


class Client:
    """Cache-first API-Football client that respects the daily and per-minute limits."""

    def __init__(self, key: str | None, cache: Path, *, reserve: int = 3, per_minute: int = 10,
                 offline: bool = False) -> None:
        self.key = key
        self.cache = cache
        self.reserve = reserve
        self.per_minute = per_minute
        self.offline = offline
        self.remaining: int | None = None
        self.limit: int | None = None
        self.used = 0
        self.cached = 0
        self.recent: deque[float] = deque()
        self.plan_file = cache / "plan.json"
        self.plan = json.loads(self.plan_file.read_text()) if self.plan_file.exists() else {}

    def path(self, endpoint: str, params: dict) -> Path:
        digest = hashlib.sha256(json.dumps([endpoint, sorted(params.items())]).encode()).hexdigest()[:32]
        return self.cache / endpoint.strip("/").replace("/", "_") / f"{digest}.json"

    def url(self, endpoint: str, params: dict) -> str:
        return f"{API}{endpoint}?{urlencode(params)}" if params else f"{API}{endpoint}"

    def _request(self, endpoint: str, params: dict) -> tuple[dict, dict]:
        request = Request(self.url(endpoint, params), headers={
            "x-apisports-key": self.key or "", "User-Agent": USER_AGENT, "Accept": "application/json"})
        for attempt in range(5):
            try:
                with urlopen(request, timeout=60) as response:
                    return json.loads(response.read()), {k.lower(): v for k, v in response.headers.items()}
            except HTTPError as error:
                if error.code in (429, 500, 502, 503, 504) and attempt < 4:
                    time.sleep(int(error.headers.get("Retry-After") or 0) or 15 * (attempt + 1))
                    continue
                raise
            except URLError:
                if attempt < 4:
                    time.sleep(10 * (attempt + 1))
                    continue
                raise
        raise RuntimeError("unreachable")

    def status(self) -> dict:
        """Account status; API-Football does not count this call against the quota."""
        body, _ = self._request("/status", {})
        response = body.get("response") or {}
        requests = response.get("requests") or {}
        self.limit = requests.get("limit_day")
        if self.limit is not None:
            self.remaining = self.limit - (requests.get("current") or 0)
        return response

    def _throttle(self) -> None:
        now = time.monotonic()
        while self.recent and now - self.recent[0] > 60:
            self.recent.popleft()
        if len(self.recent) >= self.per_minute:
            time.sleep(60.5 - (now - self.recent[0]))
        self.recent.append(time.monotonic())

    def get(self, endpoint: str, params: dict, *, keep=lambda body: True) -> dict | None:
        """One API call, or the cached response. ``keep`` decides whether a response is final."""
        path = self.path(endpoint, params)
        if path.exists():
            self.cached += 1
            return json.loads(path.read_text(encoding="utf-8"))
        if self.offline:
            return None
        if self.remaining is not None and self.remaining <= self.reserve:
            raise BudgetExhausted(f"{self.remaining} requests left today; keeping {self.reserve} in reserve")
        for attempt in range(3):
            self._throttle()
            body, headers = self._request(endpoint, params)
            self.used += 1
            if "x-ratelimit-requests-remaining" in headers:
                self.remaining = int(headers["x-ratelimit-requests-remaining"])
            errors = body.get("errors") or {}
            if isinstance(errors, list):
                errors = {str(i): e for i, e in enumerate(errors)}
            if not errors:
                break
            text = " ".join(str(v) for v in errors.values())
            if "ratelimit" in {k.lower() for k in errors} and attempt < 2:
                time.sleep(61)
                continue
            if "plan" in errors:
                raise PlanRestricted(text)
            if {"token", "access", "requests"} & {k.lower() for k in errors}:
                raise SystemExit(f"API-Football refused the request: {text}")
            raise RuntimeError(f"API-Football error for {endpoint}: {text}")
        if keep(body):
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".part")
            temporary.write_text(json.dumps(body), encoding="utf-8")
            temporary.replace(path)
        return body

    def remember_plan(self, error: PlanRestricted) -> None:
        if error.first:
            self.plan = {"first": error.first, "last": error.last, "message": str(error)}
            self.plan_file.parent.mkdir(parents=True, exist_ok=True)
            self.plan_file.write_text(json.dumps(self.plan), encoding="utf-8")

    def allows(self, season: int) -> bool:
        return not self.plan or self.plan["first"] <= season <= self.plan["last"]


# ---------------------------------------------------------------- parsing

def season_label(year: int) -> str:
    return f"{year}/{str(year + 1)[-2:]}"


def number(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).rstrip("%")))
    except ValueError:
        return None


@dataclass
class Fixture:
    fixture_id: int
    season: str
    league_id: int
    league_name: str
    round: str | None
    kickoff: str
    referee: str | None
    venue_id: int | None
    venue_name: str | None
    home_id: int
    away_id: int
    home_name: str
    away_name: str
    home_goals: int | None
    away_goals: int | None
    status: str
    formations: dict[int, str] = field(default_factory=dict)
    players: list[dict] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)


def parse_fixture(item: dict) -> Fixture:
    fixture, league, teams, goals = item["fixture"], item["league"], item["teams"], item.get("goals") or {}
    parsed = Fixture(
        fixture_id=fixture["id"],
        season=season_label(league["season"]),
        league_id=league["id"],
        league_name=league["name"],
        round=league.get("round"),
        kickoff=fixture["date"],
        referee=fixture.get("referee"),
        venue_id=(fixture.get("venue") or {}).get("id"),
        venue_name=(fixture.get("venue") or {}).get("name"),
        home_id=teams["home"]["id"],
        away_id=teams["away"]["id"],
        home_name=teams["home"]["name"],
        away_name=teams["away"]["name"],
        home_goals=goals.get("home"),
        away_goals=goals.get("away"),
        status=(fixture.get("status") or {}).get("short") or "",
    )
    lineup_slots: dict[int, dict] = {}
    for lineup in item.get("lineups") or []:
        team_id = (lineup.get("team") or {}).get("id")
        if lineup.get("formation"):
            parsed.formations[team_id] = lineup["formation"]
        for started, key in ((True, "startXI"), (False, "substitutes")):
            for entry in lineup.get(key) or []:
                player = entry.get("player") or {}
                if player.get("id"):
                    lineup_slots[player["id"]] = {"started": started, "grid": player.get("grid"),
                                                  "pos": player.get("pos"), "number": player.get("number")}
    for side in item.get("players") or []:
        team_id = (side.get("team") or {}).get("id")
        for entry in side.get("players") or []:
            player = entry.get("player") or {}
            if not player.get("id"):
                continue
            stats = (entry.get("statistics") or [{}])[0]
            games = stats.get("games") or {}
            slot = lineup_slots.get(player["id"], {})
            g = stats.get("goals") or {}
            sh, pa, ta = stats.get("shots") or {}, stats.get("passes") or {}, stats.get("tackles") or {}
            du, dr, fo = stats.get("duels") or {}, stats.get("dribbles") or {}, stats.get("fouls") or {}
            ca, pe = stats.get("cards") or {}, stats.get("penalty") or {}
            rating = games.get("rating")
            parsed.players.append({
                "api_player_id": player["id"],
                "api_team_id": team_id,
                "player_name": player.get("name") or "",
                "shirt_number": number(games.get("number") or slot.get("number")),
                "position": games.get("position") or slot.get("pos"),
                "grid": slot.get("grid"),
                "started": slot["started"] if "started" in slot else not games.get("substitute", True),
                "captain": bool(games.get("captain")),
                "minutes": number(games.get("minutes")),
                "rating": float(rating) if rating not in (None, "", "-") else None,
                "goals": number(g.get("total")) or 0,
                "assists": number(g.get("assists")) or 0,
                "goals_conceded": number(g.get("conceded")),
                "saves": number(g.get("saves")),
                "shots_total": number(sh.get("total")),
                "shots_on": number(sh.get("on")),
                "passes_total": number(pa.get("total")),
                "passes_key": number(pa.get("key")),
                "pass_accuracy": number(pa.get("accuracy")),
                "tackles": number(ta.get("total")),
                "blocks": number(ta.get("blocks")),
                "interceptions": number(ta.get("interceptions")),
                "duels_total": number(du.get("total")),
                "duels_won": number(du.get("won")),
                "dribbles_attempts": number(dr.get("attempts")),
                "dribbles_success": number(dr.get("success")),
                "dribbled_past": number(dr.get("past")),
                "fouls_drawn": number(fo.get("drawn")),
                "fouls_committed": number(fo.get("committed")),
                "offsides": number(stats.get("offsides")),
                "yellow_cards": number(ca.get("yellow")) or 0,
                "red_cards": number(ca.get("red")) or 0,
                "penalties_won": number(pe.get("won")),
                "penalties_committed": number(pe.get("commited", pe.get("committed"))),
                "penalties_scored": number(pe.get("scored")),
                "penalties_missed": number(pe.get("missed")),
                "penalties_saved": number(pe.get("saved")),
            })
    for ordinal, event in enumerate(item.get("events") or [], start=1):
        timing = event.get("time") or {}
        parsed.events.append({
            "ordinal": ordinal,
            "elapsed": number(timing.get("elapsed")),
            "extra": number(timing.get("extra")),
            "api_team_id": (event.get("team") or {}).get("id"),
            "api_player_id": (event.get("player") or {}).get("id"),
            "player_name": (event.get("player") or {}).get("name"),
            "assist_api_player_id": (event.get("assist") or {}).get("id"),
            "assist_name": (event.get("assist") or {}).get("name"),
            "event_type": event.get("type") or "",
            "detail": event.get("detail"),
            "comments": event.get("comments"),
        })
    return parsed


def plain(text: str) -> str:
    """Lower-case ASCII words: 'Vinícius Júnior' -> 'vinicius junior'."""
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    return " ".join(re.findall(r"[a-z]+", text.casefold()))


def name_matches(api_name: str, candidate: str) -> bool:
    """'K. Mbappé' or 'Kylian Mbappé' against 'Kylian Mbappé'; 'Rodrygo' against 'Rodrygo'."""
    api, local = plain(api_name).split(), plain(candidate).split()
    if not api or not local:
        return False
    if api == local:
        return True
    initial = re.fullmatch(r"([A-Za-z])\.\s*(.+)", unicodedata.normalize("NFKD", api_name).strip())
    if initial:
        surname = plain(initial[2]).split()
        return (len(local) > len(surname) and local[-len(surname):] == surname
                and local[0][0] == initial[1].lower())
    if len(api) == 1:
        return api[0] == local[-1] or (len(local) == 1 and api[0] == local[0])
    return len(api) >= 2 and local[-len(api):] == api


def match_player(api_name: str, candidates: list[tuple[int, list[str]]]) -> int | None:
    """The single local player any of whose names matches; ambiguity means no match."""
    hits = {pid for pid, names in candidates if any(name_matches(api_name, n) for n in names)}
    return hits.pop() if len(hits) == 1 else None


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:40] or "stadium"


# ---------------------------------------------------------------- database

def rows(sql: str) -> list[list[str]]:
    out = ip.run_sql(sql, capture=True)
    return [line.split("\t") for line in out.splitlines() if line]


def apply_schema() -> None:
    ip.run_script((ROOT / "db/008_stadiums_and_club_seasons.sql").read_text(encoding="utf-8"))
    ip.run_script(SCHEMA_FILE.read_text(encoding="utf-8"))


def local_teams() -> list[tuple[int, str]]:
    return [(int(r[0]), r[1]) for r in rows("SELECT team_id, team_name FROM football.teams")]


def map_team(api_name: str, teams: list[tuple[int, str]], aliases: dict[str, int]) -> tuple[int | None, str | None]:
    if api_name in aliases:
        return aliases[api_name], "alias"
    key = name_key(api_name)
    hits = [tid for tid, name in teams if name_key(name) == key]
    if len(hits) == 1:
        return hits[0], "name key"
    subset = [tid for tid, name in teams if key and key <= name_key(name)]
    if len(subset) == 1:
        return subset[0], "name key subset"
    return None, None


def store_fixtures(fixtures: list[Fixture], team_name: str, team_id: int, retrieved_at: datetime,
                   candidates: list[tuple[int, list[str]]], club_api_id: int) -> tuple[int, int]:
    sql = ip.sql_text
    out = ["BEGIN;"]
    matched = unmatched = 0
    for f in fixtures:
        date = f.kickoff[:10]
        out.append(f"""
INSERT INTO football.api_fixtures (fixture_id, season, league_id, league_name, round, kickoff, referee,
  api_venue_id, venue_name, home_api_team_id, away_api_team_id, home_name, away_name, home_goals, away_goals,
  status, home_formation, away_formation, match_id, source_url, retrieved_at)
VALUES ({f.fixture_id}, {sql(f.season)}, {f.league_id}, {sql(f.league_name)}, {sql(f.round)}, {sql(f.kickoff)},
  {sql(f.referee)}, {sql(f.venue_id)}, {sql(f.venue_name)}, {f.home_id}, {f.away_id}, {sql(f.home_name)},
  {sql(f.away_name)}, {sql(f.home_goals)}, {sql(f.away_goals)}, {sql(f.status)},
  {sql(f.formations.get(f.home_id))}, {sql(f.formations.get(f.away_id))},
  (SELECT match_id FROM football.matches m
    WHERE m.match_date BETWEEN {sql(date)}::date - 1 AND {sql(date)}::date + 1
      AND {sql(team_name)} IN (m.home_team, m.away_team)
    ORDER BY abs(m.match_date - {sql(date)}::date) LIMIT 1),
  {sql(f"{API}/fixtures?id={f.fixture_id}")}, {sql(retrieved_at.isoformat())})
ON CONFLICT (fixture_id) DO UPDATE SET home_goals = EXCLUDED.home_goals, away_goals = EXCLUDED.away_goals,
  status = EXCLUDED.status, home_formation = EXCLUDED.home_formation, away_formation = EXCLUDED.away_formation,
  match_id = EXCLUDED.match_id, retrieved_at = EXCLUDED.retrieved_at;
DELETE FROM football.player_match_stats WHERE fixture_id = {f.fixture_id};
DELETE FROM football.api_match_events WHERE fixture_id = {f.fixture_id};""")
        for p in f.players:
            columns = list(p)
            out.append(f"INSERT INTO football.player_match_stats ({', '.join(columns)}, fixture_id) VALUES ("
                       + ", ".join(sql(p[c]) for c in columns) + f", {f.fixture_id});")
            if p["api_team_id"] == club_api_id:
                player_id = match_player(p["player_name"], candidates)
                matched += player_id is not None
                unmatched += player_id is None
                out.append(f"""INSERT INTO football.api_players (api_player_id, api_name, player_id, matched_by)
VALUES ({p['api_player_id']}, {sql(p['player_name'])}, {sql(player_id)}, {sql('name' if player_id else None)})
ON CONFLICT (api_player_id) DO UPDATE SET api_name = EXCLUDED.api_name,
  player_id = coalesce(football.api_players.player_id, EXCLUDED.player_id),
  matched_by = coalesce(football.api_players.matched_by, EXCLUDED.matched_by), updated_at = now();""")
            else:
                out.append(f"""INSERT INTO football.api_players (api_player_id, api_name) VALUES
({p['api_player_id']}, {sql(p['player_name'])}) ON CONFLICT (api_player_id) DO NOTHING;""")
        for e in f.events:
            columns = list(e)
            out.append(f"INSERT INTO football.api_match_events ({', '.join(columns)}, fixture_id) VALUES ("
                       + ", ".join(sql(e[c]) for c in columns) + f", {f.fixture_id});")
    out.append(f"""INSERT INTO football.api_teams (api_team_id, api_name, team_id, matched_by)
VALUES ({club_api_id}, {sql(team_name)}, {team_id}, 'given') ON CONFLICT (api_team_id) DO UPDATE
SET team_id = EXCLUDED.team_id, matched_by = EXCLUDED.matched_by, updated_at = now();""")
    out.append("COMMIT;")
    ip.run_script("\n".join(out))
    return matched, unmatched


def player_candidates(team_id: int) -> list[tuple[int, list[str]]]:
    found: dict[int, set[str]] = {}
    for pid, name in rows(f"""
        SELECT p.player_id, p.full_name FROM football.players p
        WHERE p.current_team_id = {team_id}
           OR EXISTS (SELECT 1 FROM football.player_career c WHERE c.player_id = p.player_id AND c.team_id = {team_id})
        UNION
        SELECT s.player_id, s.player_name FROM football.player_season_stats s
        WHERE s.team_id = {team_id} AND s.player_id IS NOT NULL"""):
        found.setdefault(int(pid), set()).add(name)
    return [(pid, sorted(names)) for pid, names in sorted(found.items())]


# ---------------------------------------------------------------- commands

def cmd_status(client: Client, _args) -> int:
    info = client.status()
    plan = (info.get("subscription") or {}).get("plan")
    print(f"plan: {plan}; requests today: {client.limit - client.remaining if client.limit else '?'}"
          f" of {client.limit}; remaining {client.remaining}")
    if client.plan:
        print(f"seasons this plan can reach: {client.plan['first']}–{client.plan['last']}")
    return 0


def finished_list(body: dict) -> bool:
    return all((i["fixture"]["status"]["short"] in SETTLED) for i in body.get("response") or [])


def cmd_club(client: Client, args) -> int:
    team_id = int(ip.run_sql(f"SELECT team_id FROM football.teams WHERE team_name = {ip.sql_text(args.team)}",
                             capture=True) or 0)
    if not team_id:
        raise SystemExit(f"No team named {args.team!r} in football.teams")
    first, last = (int(x) for x in args.seasons.split("-"))
    if not args.dry_run:
        apply_schema()
    done = {int(r[0]) for r in rows("SELECT fixture_id FROM football.api_fixtures")} if not args.dry_run else set()
    candidates = player_candidates(team_id)
    total = {"fixtures": 0, "players": 0, "matched": 0, "unmatched": 0}
    try:
        for year in range(last, first - 1, -1):
            if not client.allows(year):
                print(f"{season_label(year)}: outside the plan's seasons, skipped (no call spent)")
                continue
            try:
                listing = client.get("/fixtures", {"team": args.api_team, "season": year}, keep=finished_list)
            except PlanRestricted as error:
                client.remember_plan(error)
                print(f"{season_label(year)}: {error}")
                continue
            if listing is None:
                print(f"{season_label(year)}: not cached (offline)")
                continue
            wanted = [i["fixture"]["id"] for i in listing.get("response") or []
                      if i["fixture"]["status"]["short"] in FINISHED and i["league"]["id"] not in FRIENDLY_LEAGUES]
            todo = [fid for fid in wanted if fid not in done or args.refresh]
            fixtures: list[Fixture] = []
            for start in range(0, len(todo), BATCH):
                chunk = sorted(todo[start:start + BATCH])
                body = client.get("/fixtures", {"ids": "-".join(map(str, chunk))})
                if body is None:
                    continue
                fixtures.extend(parse_fixture(item) for item in body.get("response") or [])
            players = sum(len(f.players) for f in fixtures)
            line = f"{season_label(year)}: {len(wanted)} competitive matches, {len(fixtures)} fetched, {players} player rows"
            if fixtures and not args.dry_run:
                matched, unmatched = store_fixtures(fixtures, args.team, team_id, datetime.now(timezone.utc),
                                                    candidates, args.api_team)
                total["matched"] += matched
                total["unmatched"] += unmatched
                line += f"; {args.team} rows linked to player pages {matched}/{matched + unmatched}"
            total["fixtures"] += len(fixtures)
            total["players"] += players
            print(line)
    except BudgetExhausted as reason:
        print(f"stopped: {reason}. Run again tomorrow to continue; everything so far is cached and stored.")
    print(f"calls spent {client.used}, served from cache {client.cached}, remaining today {client.remaining}")
    return 0


def cmd_stadiums(client: Client, args) -> int:
    if not args.dry_run:
        apply_schema()
    teams = local_teams()
    aliases = {r[0]: int(r[1]) for r in rows("SELECT alias, team_id FROM football.team_aliases")}
    year = args.season
    if year is None:
        year = client.plan.get("last") if client.plan else datetime.now().year - 1
    venues: dict[int, dict] = {}
    mapped: list[tuple[int, str, int | None, str | None, int | None]] = []
    try:
        for code, league in LEAGUES.items():
            try:
                body = client.get("/teams", {"league": league, "season": year})
            except PlanRestricted as error:
                client.remember_plan(error)
                print(f"season {year}: {error}")
                return 1
            if body is None:
                continue
            for item in body.get("response") or []:
                team, venue = item.get("team") or {}, item.get("venue") or {}
                team_id, how = map_team(team.get("name", ""), teams, aliases)
                mapped.append((team["id"], team["name"], team_id, how, venue.get("id")))
                if venue.get("id"):
                    venues.setdefault(venue["id"], {**venue, "teams": []})["teams"].append(team_id)
            print(f"{code}: {len(body.get('response') or [])} clubs")
    except BudgetExhausted as reason:
        print(f"stopped: {reason}")
    unmapped = [m[1] for m in mapped if m[2] is None]
    print(f"{len(mapped)} clubs, {len(mapped) - len(unmapped)} matched to football.teams; {len(venues)} grounds")
    if unmapped:
        print("not matched: " + ", ".join(sorted(set(unmapped))))
    if args.dry_run:
        return 0
    existing = {int(r[0]): r[1] for r in rows("SELECT team_id, slug FROM football.stadiums WHERE team_id IS NOT NULL")}
    slugs = {r[0] for r in rows("SELECT slug FROM football.stadiums")}
    sql = ip.sql_text
    out = ["BEGIN;"]
    for api_id, api_name, team_id, how, venue_id in mapped:
        out.append(f"""INSERT INTO football.api_teams (api_team_id, api_name, team_id, matched_by, api_venue_id)
VALUES ({api_id}, {sql(api_name)}, {sql(team_id)}, {sql(how)}, {sql(venue_id)}) ON CONFLICT (api_team_id) DO UPDATE
SET api_name = EXCLUDED.api_name, team_id = coalesce(EXCLUDED.team_id, football.api_teams.team_id),
    matched_by = coalesce(EXCLUDED.matched_by, football.api_teams.matched_by),
    api_venue_id = EXCLUDED.api_venue_id, updated_at = now();""")
    now = datetime.now(timezone.utc).isoformat()
    for venue_id, venue in sorted(venues.items()):
        tenants = sorted(t for t in venue["teams"] if t)
        owner = tenants[0] if tenants else None
        values = (f"name = {sql(venue.get('name'))}, city = {sql(venue.get('city'))}, "
                  f"capacity = {sql(number(venue.get('capacity')))}, address = {sql(venue.get('address'))}, "
                  f"surface = {sql(venue.get('surface'))}, api_venue_id = {venue_id}, "
                  f"source_url = coalesce(source_url, {sql(f'{API}/venues?id={venue_id}')}), "
                  f"source_license = coalesce(source_license, {sql(SOURCE_LICENSE)}), "
                  f"source_retrieved_at = {sql(now)}")
        slug = next((existing[t] for t in tenants if t in existing), None)
        if slug:
            # Keep curated facts (the Bernabéu's Wikipedia figures) and only fill gaps.
            out.append(f"""UPDATE football.stadiums SET api_venue_id = {venue_id},
  address = coalesce(address, {sql(venue.get('address'))}), surface = coalesce(surface, {sql(venue.get('surface'))}),
  city = coalesce(city, {sql(venue.get('city'))}), capacity = coalesce(capacity, {sql(number(venue.get('capacity')))})
WHERE slug = {sql(slug)};""")
            continue
        base = slugify(venue.get("name") or f"venue-{venue_id}")
        slug, n = base, 2
        while slug in slugs:
            slug, n = f"{base[:36]}-{n}", n + 1
        slugs.add(slug)
        out.append(f"""INSERT INTO football.stadiums (slug, name, team_id, api_venue_id) VALUES
({sql(slug)}, {sql(venue.get('name') or slug)}, {sql(owner)}, {venue_id})
ON CONFLICT (api_venue_id) DO UPDATE SET team_id = coalesce(football.stadiums.team_id, EXCLUDED.team_id);
UPDATE football.stadiums SET {values} WHERE api_venue_id = {venue_id};""")
    out.append("COMMIT;")
    ip.run_script("\n".join(out))
    print(f"stored; calls spent {client.used}, from cache {client.cached}, remaining today {client.remaining}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--reserve", type=int, default=3, help="requests to leave unspent each day")
    parser.add_argument("--per-minute", type=int, default=10, help="request rate ceiling")
    parser.add_argument("--offline", action="store_true", help="use only cached responses")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="show the plan and today's remaining requests (free call)")
    club = commands.add_parser("club", help="per-match player statistics for one club")
    club.add_argument("--team", default="Real Madrid CF", help="team name in football.teams")
    club.add_argument("--api-team", type=int, default=541, help="API-Football team id (Real Madrid: 541)")
    club.add_argument("--seasons", default="2010-2026", help="first-last season start years")
    club.add_argument("--refresh", action="store_true", help="re-store fixtures already in the database")
    club.add_argument("--dry-run", action="store_true")
    stadiums = commands.add_parser("stadiums", help="home grounds of every club in the tracked leagues")
    stadiums.add_argument("--season", type=int, help="season start year (default: latest the plan allows)")
    stadiums.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    client = Client(None if args.offline else read_key(), args.cache, reserve=args.reserve,
                    per_minute=args.per_minute, offline=args.offline)
    if not args.offline:
        client.status()
    return {"status": cmd_status, "club": cmd_club, "stadiums": cmd_stadiums}[args.command](client, args)


if __name__ == "__main__":
    raise SystemExit(main())
