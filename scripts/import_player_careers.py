#!/usr/bin/env python3
"""Import former players of this season's clubs, and every player's career.

* Former players: men with an English Wikipedia article who played for one of
  the clubs in the latest season from 1996 on (the start of the match
  archive). Spells without dates count when the player was born in 1966 or
  later. Players already in a current squad keep their squad data.
* Careers: every club spell on Wikidata (CC0) for current and former
  players, national teams left out, loans marked when Wikidata says so.
* Current club of a former player: his open-ended spell that started most
  recently, if it started in 2015 or later; otherwise none on record.
* Clubs link to the app only when they are in football.teams. Teams that
  football.team_sources does not know yet are matched to Wikidata first,
  the same way import_players.py does it.
* Photos come from Wikimedia Commons with licence and author, as for squads.

Wikimedia throttles scripts without contact details, so pass --contact.
Use --dry-run first; it writes scripts/output/career-import-*.csv.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent))

import import_players as ip  # noqa: E402
from import_match_archive import run_sql  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_FILE = ROOT / "db/006_player_careers.sql"
SPARQL_URL = "https://query.wikidata.org/sparql"
SINCE_YEAR = 1996
BORN_SINCE = 1966
CURRENT_SPELL_SINCE = 2015
CAREER_LICENSE = "CC0 (Wikidata)"
BATCH = 150
UK_NATIONS = {"Q21": "ENG", "Q22": "SCO", "Q25": "WAL", "Q26": "NIR"}
POSITION_WORDS = (
    ("GK", ("goalkeeper",)),
    ("DF", ("defender", "back", "sweeper", "libero")),
    ("MF", ("midfielder", "playmaker", "winger")),
    ("FW", ("forward", "striker", "centre forward")),
)


def sparql(query: str, cache: Path) -> list[dict]:
    url = f"{SPARQL_URL}?{urlencode({'query': query, 'format': 'json'})}"
    return json.loads(ip.fetch(url, cache / "sparql"))["results"]["bindings"]


def value(row: dict, key: str) -> str:
    return row.get(key, {}).get("value", "")


def qid(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def year(text: str) -> int | None:
    match = re.match(r"-?(\d{4})", text)
    return int(match.group(1)) if match else None


def position_code(labels: str) -> str | None:
    text = labels.lower()
    for code, words in POSITION_WORDS:
        if any(word in text for word in words):
            return code
    return None


# ---------------------------------------------------------------- clubs

def map_all_teams(cache: Path) -> dict[str, int]:
    """Wikidata id -> team_id for every team in the database we can match."""
    rows = run_sql("""
        WITH t AS (
            SELECT home_team AS name, competition_code FROM football.matches
            UNION SELECT away_team, competition_code FROM football.matches
        )
        SELECT tm.team_id, tm.team_name, string_agg(DISTINCT t.competition_code, ','),
               coalesce(s.wikidata_id, ''), coalesce(s.wikipedia_title, ''),
               coalesce((SELECT string_agg(a.alias, '|') FROM football.team_aliases a
                         WHERE a.team_id = tm.team_id), '')
        FROM t JOIN football.teams tm ON tm.team_name = t.name
        LEFT JOIN football.team_sources s ON s.team_id = tm.team_id
        GROUP BY tm.team_id, tm.team_name, s.wikidata_id, s.wikipedia_title;
    """, capture=True)
    overrides = ip.read_overrides()
    mapping: dict[str, int] = {}
    new_sources: list[ip.Club] = []
    for line in rows.splitlines():
        team_id, name, competitions, wikidata_id, title, aliases = line.split("|", 5)
        if wikidata_id:
            mapping[wikidata_id] = int(team_id)
            continue
        club = ip.Club(int(team_id), name, competitions.split(","), [a for a in aliases.split("|") if a])
        for code in club.competitions:
            club.countries |= ip.COUNTRY_BY_COMPETITION.get(code, set())
        if not club.countries:
            for alias in [name, *club.aliases]:
                code = re.search(r"\(([A-Z]{3})\)\s*$", alias)
                if code:
                    club.countries |= ip.COUNTRY_BY_CODE.get(code.group(1), set())
        if name in overrides:
            club.title, club.matched_by = overrides[name], "override"
        else:
            ip.match_club(club, cache)
        if club.title:
            new_sources.append(club)
    resolved = ip.resolve_titles([c.title for c in new_sources], cache)
    taken = set(mapping)
    for club in new_sources:
        final = resolved.get(club.title)
        if not final:
            continue
        club.title, item = final
        club.wikidata_id = club.wikidata_id or item
        if club.wikidata_id and club.wikidata_id not in taken:
            taken.add(club.wikidata_id)
            mapping[club.wikidata_id] = club.team_id
        else:
            club.title = None
    store_sources([c for c in new_sources if c.title])
    print(f"teams linked to Wikidata: {len(mapping)} ({len(new_sources)} newly matched)", file=sys.stderr)
    return mapping


def store_sources(clubs: list[ip.Club]) -> None:
    if not clubs or DRY_RUN:
        return
    ip.run_script("BEGIN;\n" + "".join(
        f"""INSERT INTO football.team_sources (team_id, wikipedia_title, wikidata_id, matched_by)
            VALUES ({c.team_id}, {ip.sql_text(c.title)}, {ip.sql_text(c.wikidata_id)}, {ip.sql_text(c.matched_by)})
            ON CONFLICT DO NOTHING;\n"""
        for c in clubs
    ) + "COMMIT;\n")


# ---------------------------------------------------------------- players

def former_players(club_items: list[str], cache: Path) -> dict[str, str]:
    """Wikidata id -> English Wikipedia title of everyone who played for the clubs."""
    found: dict[str, str] = {}
    for done, item in enumerate(club_items, start=1):
        rows = sparql(f"""
            SELECT DISTINCT ?p ?article WHERE {{
              ?p p:P54 ?st . ?st ps:P54 wd:{item} .
              ?p wdt:P106 wd:Q937857 ; wdt:P21 wd:Q6581097 .
              OPTIONAL {{ ?st pq:P580 ?s }} OPTIONAL {{ ?st pq:P582 ?e }} OPTIONAL {{ ?p wdt:P569 ?dob }}
              ?article schema:about ?p ; schema:isPartOf <https://en.wikipedia.org/> .
              FILTER( (BOUND(?e) && YEAR(?e) >= {SINCE_YEAR}) || (BOUND(?s) && YEAR(?s) >= {SINCE_YEAR})
                      || (!BOUND(?s) && !BOUND(?e) && BOUND(?dob) && YEAR(?dob) >= {BORN_SINCE}) )
            }}""", cache)
        for row in rows:
            title = unquote(value(row, "article").rsplit("/wiki/", 1)[-1]).replace("_", " ")
            found.setdefault(qid(value(row, "p")), title)
        if done % 20 == 0:
            print(f"  clubs scanned {done}/{len(club_items)}, players {len(found)}", file=sys.stderr)
    return found


def player_details(items: list[str], cache: Path) -> dict[str, dict]:
    details: dict[str, dict] = {}
    for batch in ip.chunks(sorted(items), BATCH):
        values = " ".join(f"wd:{item}" for item in batch)
        rows = sparql(f"""
            SELECT ?p (SAMPLE(?dob) AS ?born) (SAMPLE(?img) AS ?image)
                   (GROUP_CONCAT(DISTINCT ?posLabel; separator="|") AS ?positions)
                   (SAMPLE(?nation) AS ?nat) (SAMPLE(?iso) AS ?code) WHERE {{
              VALUES ?p {{ {values} }}
              OPTIONAL {{ ?p wdt:P569 ?dob }}
              OPTIONAL {{ ?p wdt:P18 ?img }}
              OPTIONAL {{ ?p wdt:P413 ?pos . ?pos rdfs:label ?posLabel FILTER(lang(?posLabel) = "en") }}
              OPTIONAL {{ ?p wdt:P1532 ?nation . OPTIONAL {{ ?nation wdt:P298 ?iso }} }}
            }} GROUP BY ?p""", cache)
        for row in rows:
            nation = qid(value(row, "nat")) if value(row, "nat") else ""
            born = value(row, "born")[:10]
            details[qid(value(row, "p"))] = {
                "born": born if re.match(r"\d{4}-\d{2}-\d{2}$", born) else None,
                "image": unquote(value(row, "image").rsplit("/", 1)[-1]).replace("_", " ") or None,
                "position": position_code(value(row, "positions")),
                "nationality": UK_NATIONS.get(nation) or (value(row, "code") or None),
            }
    return details


def careers(items: list[str], cache: Path) -> dict[str, list[dict]]:
    result: dict[str, list[dict]] = {}
    for done, batch in enumerate(ip.chunks(sorted(items), BATCH), start=1):
        values = " ".join(f"wd:{item}" for item in batch)
        rows = sparql(f"""
            SELECT ?p ?team ?teamLabel ?s ?e ?how
                   (GROUP_CONCAT(DISTINCT ?typeLabel; separator="|") AS ?types) WHERE {{
              VALUES ?p {{ {values} }}
              ?p p:P54 ?st . ?st ps:P54 ?team .
              ?team rdfs:label ?teamLabel FILTER(lang(?teamLabel) = "en")
              OPTIONAL {{ ?st pq:P580 ?s }} OPTIONAL {{ ?st pq:P582 ?e }}
              OPTIONAL {{ ?st pq:P1642 ?how }}
              OPTIONAL {{ ?team wdt:P31 ?type . ?type rdfs:label ?typeLabel FILTER(lang(?typeLabel) = "en") }}
            }} GROUP BY ?p ?team ?teamLabel ?s ?e ?how""", cache)
        seen: set[tuple] = set()
        for row in rows:
            name = value(row, "teamLabel")
            types = value(row, "types").lower()
            if "national" in types or "national" in name.lower() or "olympic" in name.lower():
                continue
            if types and not re.search(r"football|soccer|sports? (club|team)|reserve|youth|academy", types):
                continue  # basketball, baseball and other non-football teams
            spell = {
                "team": qid(value(row, "team")),
                "name": name,
                "start": year(value(row, "s")),
                "end": year(value(row, "e")),
                # Q2914547 is "loan"; the label is not fetched, so match the id.
                "loan": qid(value(row, "how")) == "Q2914547" if value(row, "how") else False,
            }
            key = (value(row, "p"), spell["team"], spell["start"], spell["end"])
            if key in seen:
                continue
            seen.add(key)
            result.setdefault(qid(value(row, "p")), []).append(spell)
        if done % 20 == 0:
            print(f"  careers {done * BATCH}/{len(items)}", file=sys.stderr)
    for spells in result.values():
        spells.sort(key=lambda s: (s["start"] or 9999, s["end"] or 9999, s["name"]))
    return result


def current_spell(spells: list[dict]) -> dict | None:
    open_spells = [s for s in spells if s["end"] is None and (s["start"] or 0) >= CURRENT_SPELL_SINCE]
    return max(open_spells, key=lambda s: (s["start"], s["name"]), default=None)


# ---------------------------------------------------------------- store

DRY_RUN = False


def store(former: dict[str, ip.Player], career: dict[str, list[dict]], team_of: dict[str, int],
          names: dict[int, str], retrieved_at: datetime) -> None:
    ip.run_script(SCHEMA_FILE.read_text(encoding="utf-8"))
    columns = ("player_key", "wikipedia_title", "wikidata_id", "full_name", "nationality", "position",
               "date_of_birth", "squad", "current_team_id", "current_team_name", "on_loan",
               "photo_image", "photo_mime_type", "photo_source_url", "photo_license",
               "photo_attribution", "photo_sha256", "source_url", "source_license", "source_retrieved_at")
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns[1:])
    rows = []
    for player in sorted(former.values(), key=lambda p: p.key):
        photo = player.photo
        rows.append("(" + ", ".join([
            ip.sql_text(player.key), ip.sql_text(player.title), ip.sql_text(player.wikidata_id),
            ip.sql_text(player.name), ip.sql_text(player.nationality), ip.sql_text(player.position),
            ip.sql_text(player.date_of_birth) + ("::date" if player.date_of_birth else ""),
            "'former'", ip.sql_text(player.current_team_id), ip.sql_text(player.current_team_name), "false",
            f"decode('{photo['content'].hex()}', 'hex')" if photo else "NULL",
            ip.sql_text(photo["mime"] if photo else None), ip.sql_text(photo["url"] if photo else None),
            ip.sql_text(photo["licence"] if photo else None), ip.sql_text(photo["artist"] if photo else None),
            ip.sql_text(photo["sha256"] if photo else None), ip.sql_text(player.source_url),
            ip.sql_text(CAREER_LICENSE), ip.sql_text(retrieved_at.isoformat()) + "::timestamptz",
        ]) + ")")
    statements = [
        "BEGIN;",
        "CREATE TEMP TABLE seen_former (player_key text PRIMARY KEY) ON COMMIT DROP;",
    ]
    for batch in ip.chunks([ip.sql_text(p.key) for p in former.values()], 1000):
        statements.append(f"INSERT INTO seen_former VALUES ({'), ('.join(batch)});")
    statements.append(
        "DELETE FROM football.players p WHERE p.squad = 'former' AND NOT EXISTS "
        "(SELECT 1 FROM seen_former s WHERE s.player_key = p.player_key);"
    )
    for batch in ip.chunks(rows, 200):
        statements.append(
            f"INSERT INTO football.players ({', '.join(columns)}) VALUES\n" + ",\n".join(batch)
            + f"\nON CONFLICT (player_key) DO UPDATE SET {updates}, updated_at = now()"
            + " WHERE football.players.squad = 'former';"
        )
    # Careers are rebuilt from scratch for every player with a Wikidata id.
    statements.append("DELETE FROM football.player_career;")
    spell_rows = []
    for item, spells in career.items():
        for spell in spells:
            team_id = team_of.get(spell["team"])
            spell_rows.append("(" + ", ".join([
                f"(SELECT player_id FROM football.players WHERE wikidata_id = {ip.sql_text(item)})",
                ip.sql_text(spell["team"]), ip.sql_text(names.get(team_id, spell["name"])),
                ip.sql_text(team_id), ip.sql_text(spell["start"]),
                ip.sql_text(spell["end"] if spell["end"] is None or spell["start"] is None
                            or spell["end"] >= spell["start"] else spell["start"]),
                ip.sql_text(spell["loan"]),
            ]) + ")")
    for batch in ip.chunks(spell_rows, 1000):
        statements.append(
            "INSERT INTO football.player_career (player_id, team_wikidata_id, team_name, team_id, "
            "start_year, end_year, on_loan) SELECT * FROM (VALUES\n" + ",\n".join(batch)
            + "\n) AS v(player_id, team_wikidata_id, team_name, team_id, start_year, end_year, on_loan)"
            " WHERE player_id IS NOT NULL;"
        )
    statements.append("COMMIT;")
    ip.run_script("\n".join(statements))


def main() -> int:
    global DRY_RUN
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache", type=Path, default=ip.DEFAULT_CACHE)
    parser.add_argument("--contact", help="URL or email for the User-Agent (Wikimedia policy)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-photos", action="store_true")
    args = parser.parse_args()
    DRY_RUN = args.dry_run
    if args.contact:
        ip.USER_AGENT = f"football-o-metry/1.0 ({args.contact}; career import)"
    if not args.cache.parent.exists():
        parser.error(f"cache parent {args.cache.parent} is missing (is the SSD mounted?)")
    retrieved_at = datetime.now(timezone.utc)
    if not DRY_RUN:
        ip.run_script(SCHEMA_FILE.read_text(encoding="utf-8"))

    team_of = map_all_teams(args.cache)
    names = dict(
        (int(line.split("|", 1)[0]), line.split("|", 1)[1])
        for line in run_sql("SELECT team_id, team_name FROM football.teams;", capture=True).splitlines()
    )
    season_clubs = run_sql(f"""
        SELECT DISTINCT s.wikidata_id FROM football.team_sources s
        JOIN football.teams t USING (team_id)
        JOIN football.matches m ON t.team_name IN (m.home_team, m.away_team)
        WHERE m.season = (SELECT season FROM football.matches ORDER BY season_start_year DESC LIMIT 1)
          AND s.wikidata_id IS NOT NULL;
    """, capture=True).splitlines()
    print(f"collecting former players of {len(season_clubs)} clubs", file=sys.stderr)
    alumni = former_players(season_clubs, args.cache)

    current = {}
    for line in run_sql("SELECT wikidata_id, player_key FROM football.players "
                        "WHERE squad <> 'former' AND wikidata_id IS NOT NULL;", capture=True).splitlines():
        item, key = line.split("|", 1)
        current[item] = key
    former_items = sorted(set(alumni) - set(current))
    print(f"players: {len(alumni)} alumni, {len(former_items)} not in a current squad", file=sys.stderr)

    career = careers(sorted(set(alumni) | set(current)), args.cache)
    details = player_details(former_items, args.cache)

    former: dict[str, ip.Player] = {}
    images: dict[str, str] = {}
    used_keys: set[str] = set(current.values())
    for item in former_items:
        title = alumni[item]
        if title in used_keys:
            continue
        used_keys.add(title)
        info = details.get(item, {})
        spell = current_spell(career.get(item, []))
        team_id = team_of.get(spell["team"]) if spell else None
        player = ip.Player(
            key=title, name=re.sub(r"\s*\([^)]*\)$", "", title), title=title, wikidata_id=item,
            nationality=info.get("nationality"), position=info.get("position"), number=None,
            squad="former", current_team_id=team_id,
            current_team_name=(names.get(team_id) if team_id else spell["name"]) if spell else None,
            source_url=f"https://www.wikidata.org/wiki/{item}",
        )
        player.date_of_birth = info.get("born")
        former[title] = player
        if info.get("image"):
            images[title] = info["image"]

    photos = 0 if args.no_photos or DRY_RUN else ip.add_photos(former, images, args.cache)
    spells = sum(len(v) for v in career.values())
    linked = sum(1 for v in career.values() for s in v if s["team"] in team_of)
    print(f"former players {len(former)}, photos {photos}/{len(images)}; spells {spells} "
          f"({linked} at clubs with a page)", file=sys.stderr)

    ip.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with (ip.OUTPUT_DIR / "career-import-former.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["player", "born", "position", "nationality", "current_team", "career"])
        for player in sorted(former.values(), key=lambda p: p.name):
            writer.writerow([player.name, player.date_of_birth or "", player.position or "",
                             player.nationality or "", player.current_team_name or "",
                             "; ".join(f"{s['name']} {s['start'] or '?'}-{s['end'] or ''}"
                                       for s in career.get(player.wikidata_id, []))])
    if DRY_RUN:
        print(f"dry run: review {ip.OUTPUT_DIR}/career-import-former.csv", file=sys.stderr)
        return 0
    store(former, career, team_of, names, retrieved_at)
    print("stored", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
