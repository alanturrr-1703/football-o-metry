#!/usr/bin/env python3
"""Import current squads, loans and player photos for this season's clubs.

Sources (all openly licensed, fetched politely and cached on the SSD):

* Squads come from each club's English Wikipedia article: the "Fs player"
  rows under the club's squad section, including the "Out on loan" block
  and notes such as "on loan from X" (CC BY-SA 4.0).
* Dates of birth and photos come from the player's Wikidata item (CC0);
  the photo itself is a Wikimedia Commons thumbnail stored together with
  its licence and author.

Every club is matched to its article once, through Wikidata (the item must
be an association football club with an English article, and in the right
country when we know it). The matches are saved in football.team_sources
and written to scripts/output/player-import-clubs.csv for review; wrong
matches are fixed in db/team_wikipedia_overrides.csv.

A loan is listed on both clubs' pages. The player's current team is the
club he plays for now; the owning club is kept as loan_from_team. Clubs
outside the database are kept by name.

Run with --dry-run first: it writes the review CSVs without touching the
database.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))

from import_match_archive import psql_args, run_sql  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_FILE = ROOT / "db/005_players.sql"
OVERRIDES_FILE = ROOT / "db/team_wikipedia_overrides.csv"
OUTPUT_DIR = ROOT / "scripts/output"
DEFAULT_CACHE = Path("/Volumes/PortableSSD/football-data/players")

WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
# Wikimedia asks scripts to say how to reach their operator; pass --contact.
USER_AGENT = "football-o-metry/1.0 (local squad import)"
REQUEST_DELAY_SECONDS = 0.3
SQUAD_LICENSE = "CC BY-SA 4.0 (Wikipedia)"
PHOTO_WIDTH = 330

FOOTBALL_CLUB_TYPES = {"Q476028", "Q103229495", "Q1194951"}
COUNTRY_BY_COMPETITION = {
    "E0": {"Q145", "Q21"},
    "SP1": {"Q29"},
    "I1": {"Q38"},
    "F1": {"Q142"},
    "P1": {"Q45"},
}
COUNTRY_BY_CODE = {
    "ENG": {"Q145", "Q21"}, "SCO": {"Q145", "Q22"}, "WAL": {"Q145", "Q25"},
    "ESP": {"Q29"}, "ITA": {"Q38"}, "FRA": {"Q142"}, "POR": {"Q45"},
    "GER": {"Q183"}, "NED": {"Q55"}, "BEL": {"Q31"}, "AUT": {"Q40"},
    "SUI": {"Q39"}, "CZE": {"Q213"}, "CRO": {"Q224"}, "SRB": {"Q403"},
    "UKR": {"Q212"}, "TUR": {"Q43"}, "GRE": {"Q41"}, "DEN": {"Q35"},
    "NOR": {"Q20"}, "SWE": {"Q34"}, "POL": {"Q36"}, "RUS": {"Q159"},
    "KAZ": {"Q232"}, "AZE": {"Q227"}, "CYP": {"Q229"}, "ISR": {"Q801"},
    "BUL": {"Q219"}, "ROU": {"Q218"}, "HUN": {"Q28"}, "SVK": {"Q214"},
    "SVN": {"Q215"}, "MDA": {"Q217"}, "BLR": {"Q184"}, "IRL": {"Q27"},
}
SQUAD_HEADING = re.compile(r"^(first[- ]team )?squad$|^players$|^current squad$|^squad$", re.I)
PLAYER_TEMPLATE = re.compile(r"\{\{\s*(?:fs player|football squad player)\s*\|", re.I)
ACADEMY_WORDS = re.compile(
    r"academy|under[- ]?\d|\bu-?\d\d|reserve|youth|\bb team|\bii\b|primavera|castilla|"
    r"filial|juvenil|next gen|development|other players|cantera|sub-\d|esperoir|espoir",
    re.I,
)
SKIP_WORDS = re.compile(r"retired|player of the|captains|notable|former|records?|staff|management", re.I)
LOAN_TO = re.compile(r"\bloan(?:ed)?\s+(?:to|at|with)\s+(.+?)(?:\s+until\s+(.+))?$", re.I)
# Inside an "Out on loan" block the note is often just "at [[Club]] until ...".
LOANED_OUT_NOTE = re.compile(r"^\s*(?:(?:on\s+)?loan(?:ed)?\s+)?(?:at|to|with)\s+(\S.*?)(?:\s+until\s+(.+))?$", re.I | re.S)
LOAN_FROM = re.compile(r"\bon loan from\s+(.+?)(?:\s+until\s+(.+))?$", re.I)
WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]")


# ---------------------------------------------------------------- HTTP + cache

def fetch(url: str, cache: Path | None, *, binary: bool = False) -> bytes:
    """GET a URL once; later runs read it from the cache directory."""
    path = None
    if cache is not None:
        path = cache / hashlib.sha256(url.encode("utf-8")).hexdigest()[:32]
        if path.exists():
            return path.read_bytes()
    attempts = 8
    for attempt in range(attempts):
        try:
            request = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(request, timeout=60) as response:
                content = response.read()
            break
        except HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == attempts - 1:
                raise
            retry_after = error.headers.get("Retry-After", "")
            wait = int(retry_after) if retry_after.isdigit() else 15 * (attempt + 1)
            print(f"  HTTP {error.code}, waiting {wait}s", file=sys.stderr)
            time.sleep(min(wait, 300))
        except (URLError, OSError):  # includes resets and timeouts
            if attempt == attempts - 1:
                raise
            time.sleep(10 * (attempt + 1))
    time.sleep(REQUEST_DELAY_SECONDS)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".part")
        temporary.write_bytes(content)
        temporary.replace(path)
    return content


def api(base: str, params: dict[str, str], cache: Path) -> dict:
    query = {"format": "json", "formatversion": "2", "maxlag": "5", **params}
    url = f"{base}?{urlencode(sorted(query.items()))}"
    for attempt in range(6):
        data = json.loads(fetch(url, cache / "api"))
        if "error" not in data:
            return data
        # Never keep an error (such as maxlag) in the cache.
        (cache / "api" / hashlib.sha256(url.encode("utf-8")).hexdigest()[:32]).unlink(missing_ok=True)
        code = data["error"].get("code", "")
        retryable = ("maxlag", "ratelimited", "internal_api_error_DBQueryError", "cirrussearch-too-busy-error")
        if code not in retryable or attempt == 5:
            if code == "missingtitle":
                return {}
            raise RuntimeError(f"API error {code}: {data['error'].get('info', '')}")
        time.sleep(10 * (attempt + 1))
    raise AssertionError("unreachable")


def chunks(items: list, size: int):
    for start in range(0, len(items), size):
        yield items[start:start + size]


# ---------------------------------------------------------------- wikitext

def split_params(body: str) -> list[str]:
    """Split template parameters on top-level pipes only."""
    parts, depth, current = [], 0, []
    index = 0
    while index < len(body):
        pair = body[index:index + 2]
        if pair in ("[[", "{{"):
            depth += 1
            current.append(pair)
            index += 2
            continue
        if pair in ("]]", "}}"):
            depth -= 1
            current.append(pair)
            index += 2
            continue
        char = body[index]
        if char == "|" and depth == 0:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
        index += 1
    parts.append("".join(current))
    return parts


def template_bodies(text: str, pattern: re.Pattern) -> list[str]:
    """Return the inner text of every template whose start matches pattern."""
    bodies = []
    for match in pattern.finditer(text):
        depth, index = 1, match.end()
        start = match.start() + 2
        while index < len(text) and depth:
            if text.startswith("{{", index):
                depth += 1
                index += 2
            elif text.startswith("}}", index):
                depth -= 1
                index += 2
            else:
                index += 1
        bodies.append(text[start:index - 2])
    return bodies


def strip_markup(text: str) -> str:
    text = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = WIKILINK.sub(lambda m: m.group(2) or m.group(1), text)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("'''", "").replace("''", "")
    return html.unescape(re.sub(r"\s+", " ", text)).strip(" ,;:")


def strip_refs(text: str) -> str:
    # Unwrap pure formatting templates such as {{small|at [[Club]]}}.
    for _ in range(3):
        text = re.sub(r"\{\{\s*(?:small|nowrap|smaller|resize|font size)\s*\|((?:[^{}]|\{\{[^{}]*\}\})*)\}\}",
                      r"\1", text, flags=re.I)
    text = re.sub(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", "", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"\{\{\s*flag(?:icon|deco)?\s*\|[^{}]*\}\}", "", text, flags=re.I)
    text = re.sub(r"</?(?:small|span|br)[^>]*>", "", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def first_link(text: str) -> tuple[str | None, str]:
    """(article title, shown text) of the first wiki link, or (None, plain text)."""
    match = WIKILINK.search(text)
    if not match:
        return None, strip_markup(text)
    title = match.group(1).strip().replace("_", " ")
    shown = strip_markup(match.group(2) or title)
    return (title[0].upper() + title[1:]) if title else None, shown


@dataclass
class SquadEntry:
    club_team_id: int
    block: str  # first_team | academy | loaned_out
    name: str
    title: str | None
    number: int | None
    nationality: str | None
    position: str | None
    other: str


def parse_player(body: str) -> dict[str, str]:
    params: dict[str, str] = {}
    for part in split_params(body)[1:]:
        if "=" in part:
            key, value = part.split("=", 1)
            params[key.strip().lower()] = value.strip()
    return params


def player_name(raw: str) -> tuple[str | None, str]:
    sortname = re.search(r"\{\{\s*sortname\s*\|([^}]*)\}\}", raw, re.I)
    if sortname:
        parts = [p.strip() for p in sortname.group(1).split("|")]
        positional = [p for p in parts if "=" not in p]
        shown = " ".join(positional[:2]).strip()
        link = positional[2] if len(positional) > 2 and positional[2] else shown
        nolink = any(p.replace(" ", "").lower() == "nolink=1" for p in parts)
        return (None if nolink else link), shown
    return first_link(raw)


def block_kind(label: str, current: str) -> str | None:
    if SKIP_WORDS.search(label):
        return None
    if re.search(r"loan", label, re.I):
        return "loaned_out"
    if ACADEMY_WORDS.search(label):
        return "academy"
    return "first_team" if current is None else current


def squad_entries(wikitext: str, team_id: int) -> list[SquadEntry]:
    """Find the squad section and read every player row in it."""
    lines = wikitext.splitlines()
    headings = [
        (index, len(m.group(1)), strip_markup(m.group(2)))
        for index, line in enumerate(lines)
        if (m := re.match(r"^(={2,5})\s*(.*?)\s*\1\s*$", line))
    ]
    for position, (start, level, title) in enumerate(headings):
        if not SQUAD_HEADING.match(title):
            continue
        end = next((i for i, lv, _ in headings[position + 1:] if lv <= level), len(lines))
        section = lines[start + 1:end]
        if not any(PLAYER_TEMPLATE.search(line) for line in section):
            continue
        entries: list[SquadEntry] = []
        kind: str | None = "first_team"
        for line in section:
            heading = re.match(r"^(={2,6})\s*(.*?)\s*\1\s*$", line)
            label = None
            if heading:
                label = strip_markup(heading.group(2))
            elif re.match(r"^;\s*\S", line):
                label = strip_markup(line[1:])
            elif re.match(r"^'''[^']+'''\s*$", line.strip()):
                label = strip_markup(line)
            if label is not None:
                kind = block_kind(label, "first_team")
                continue
            if kind is None:
                continue
            for body in template_bodies(line, PLAYER_TEMPLATE):
                params = parse_player(body)
                title, name = player_name(params.get("name", ""))
                if not name:
                    continue
                number = re.match(r"\d+", params.get("no", ""))
                position_code = params.get("pos", "").strip().upper()[:2]
                entries.append(SquadEntry(
                    club_team_id=team_id,
                    block=kind,
                    name=name,
                    title=title,
                    number=int(number.group()) if number else None,
                    nationality=(params.get("nat", "").strip().upper()[:3] or None),
                    position=position_code if position_code in ("GK", "DF", "MF", "FW") else None,
                    other=params.get("other", ""),
                ))
        if entries:
            return entries
    return []


# ---------------------------------------------------------------- clubs

@dataclass
class Club:
    team_id: int
    name: str
    competitions: list[str]
    aliases: list[str] = field(default_factory=list)
    countries: set[str] = field(default_factory=set)
    title: str | None = None
    wikidata_id: str | None = None
    matched_by: str = ""


def current_clubs(season: str) -> list[Club]:
    rows = run_sql(f"""
        WITH current_teams AS (
            SELECT home_team AS name, competition_code FROM football.matches WHERE season = '{season}'
            UNION
            SELECT away_team, competition_code FROM football.matches WHERE season = '{season}'
        )
        SELECT t.team_id, t.team_name,
               string_agg(DISTINCT c.competition_code, ','),
               coalesce((SELECT string_agg(a.alias, '|') FROM football.team_aliases a
                         WHERE a.team_id = t.team_id), '')
        FROM current_teams c JOIN football.teams t ON t.team_name = c.name
        GROUP BY t.team_id, t.team_name ORDER BY t.team_name;
    """, capture=True)
    clubs = []
    for line in rows.splitlines():
        team_id, name, competitions, aliases = line.split("|", 3)
        club = Club(int(team_id), name, competitions.split(","),
                    [a for a in aliases.split("|") if a])
        for code in club.competitions:
            club.countries |= COUNTRY_BY_COMPETITION.get(code, set())
        if not club.countries:
            for alias in [name, *club.aliases]:
                code = re.search(r"\(([A-Z]{3})\)\s*$", alias)
                if code:
                    club.countries |= COUNTRY_BY_CODE.get(code.group(1), set())
        clubs.append(club)
    return clubs


def read_overrides() -> dict[str, str]:
    if not OVERRIDES_FILE.exists():
        return {}
    with OVERRIDES_FILE.open(encoding="utf-8") as handle:
        rows = csv.DictReader(line for line in handle if not line.startswith("#"))
        return {row["team_name"].strip(): row["wikipedia_title"].strip() for row in rows}


def claim_ids(entity: dict, prop: str) -> list[str]:
    values = []
    for claim in entity.get("claims", {}).get(prop, []):
        value = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(value, dict) and "id" in value:
            values.append(value["id"])
        elif value is not None:
            values.append(value)
    return values


def search_terms(club: Club) -> list[str]:
    terms = []
    for raw in [club.name, *club.aliases]:
        term = re.sub(r"\s*\([A-Z]{3}\)\s*$", "", raw).strip()
        if term and term not in terms:
            terms.append(term)
    return terms


def match_club(club: Club, cache: Path) -> None:
    for term in search_terms(club):
        found = api(WIKIDATA_API, {
            "action": "wbsearchentities", "search": term, "language": "en",
            "type": "item", "limit": "10",
        }, cache).get("search", [])
        ids = [item["id"] for item in found]
        if not ids:
            continue
        entities = api(WIKIDATA_API, {
            "action": "wbgetentities", "ids": "|".join(ids),
            "props": "claims|sitelinks", "sitefilter": "enwiki",
        }, cache).get("entities", {})
        for item_id in ids:
            entity = entities.get(item_id, {})
            if not FOOTBALL_CLUB_TYPES & set(claim_ids(entity, "P31")):
                continue
            if club.countries and not club.countries & set(claim_ids(entity, "P17")):
                continue
            title = entity.get("sitelinks", {}).get("enwiki", {}).get("title")
            if title:
                club.title, club.wikidata_id, club.matched_by = title, item_id, f"wikidata:{term}"
                return


def resolve_titles(titles: list[str], cache: Path) -> dict[str, tuple[str, str | None]]:
    """Map article titles (redirects included) to (final title, Wikidata id)."""
    resolved: dict[str, tuple[str, str | None]] = {}
    unique = sorted({t for t in titles if t})
    for batch in chunks(unique, 50):
        data = api(WIKIPEDIA_API, {
            "action": "query", "titles": "|".join(batch), "redirects": "1",
            "prop": "pageprops", "ppprop": "wikibase_item",
        }, cache)["query"]
        step: dict[str, str] = {}
        for kind in ("normalized", "redirects"):
            for item in data.get(kind, []):
                step[item["from"]] = item["to"]
        pages = {
            page["title"]: page.get("pageprops", {}).get("wikibase_item")
            for page in data.get("pages", []) if not page.get("missing")
        }
        for title in batch:
            final, seen = title, set()
            while final in step and final not in seen:
                seen.add(final)
                final = step[final]
            if final in pages:
                resolved[title] = (final, pages[final])
    return resolved


# ---------------------------------------------------------------- players

@dataclass
class Player:
    key: str
    name: str
    title: str | None
    wikidata_id: str | None
    nationality: str | None
    position: str | None
    number: int | None
    squad: str
    current_team_id: int | None
    current_team_name: str
    on_loan: bool = False
    loan_from_team_id: int | None = None
    loan_from_team_name: str | None = None
    loan_until: str | None = None
    role_note: str | None = None
    source_url: str = ""
    date_of_birth: str | None = None
    photo: dict | None = None


def wiki_url(title: str) -> str:
    return "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"))


def build_players(
    entries: list[SquadEntry],
    clubs: dict[int, Club],
    titles: dict[str, tuple[str, str | None]],
) -> tuple[dict[str, Player], list[str]]:
    team_by_title = {club.title: club.team_id for club in clubs.values() if club.title}
    conflicts: list[str] = []

    def team_ref(text: str) -> tuple[int | None, str]:
        link, shown = first_link(text)
        final = titles.get(link, (link, None))[0] if link else None
        team_id = team_by_title.get(final) if final else None
        return team_id, (clubs[team_id].name if team_id else shown)

    players: dict[str, Player] = {}
    rank: dict[str, int] = {}
    for entry in entries:
        club = clubs[entry.club_team_id]
        final_title, wikidata_id = titles.get(entry.title, (None, None)) if entry.title else (None, None)
        key = final_title or f"{club.title}#{entry.name}"
        other = strip_refs(entry.other)
        note = strip_markup(other)
        player = Player(
            key=key, name=entry.name, title=final_title, wikidata_id=wikidata_id,
            nationality=entry.nationality, position=entry.position, number=entry.number,
            squad="academy" if entry.block == "academy" else "first_team",
            current_team_id=club.team_id, current_team_name=club.name,
            source_url=wiki_url(club.title),
        )
        loan_to = LOAN_TO.search(other) if entry.block == "loaned_out" or "loan" in other.lower() else None
        if loan_to is None and entry.block == "loaned_out":
            loan_to = LOANED_OUT_NOTE.match(other)
        loan_from = LOAN_FROM.search(other)
        if loan_from:
            player.on_loan = True
            player.loan_from_team_id, player.loan_from_team_name = team_ref(loan_from.group(1))
            player.loan_until = strip_markup(loan_from.group(2) or "") or None
            priority = 3  # the club he plays for lists him: best source
        elif entry.block == "loaned_out" or loan_to:
            player.on_loan = True
            player.loan_from_team_id, player.loan_from_team_name = club.team_id, club.name
            player.number = None
            if loan_to:
                player.current_team_id, player.current_team_name = team_ref(loan_to.group(1))
                player.loan_until = strip_markup(loan_to.group(2) or "") or None
            else:
                # Destination unknown (or the row is not a player at all): leave it out.
                conflicts.append(f"skipped loan without destination: {club.name} / {entry.name} / {other!r}")
                continue
            priority = 2
        else:
            player.role_note = note or None
            priority = 1 if entry.block == "academy" else 2
        previous = players.get(key)
        if previous is None or priority > rank[key]:
            if previous and priority == rank[key]:
                conflicts.append(f"{key}: {previous.current_team_name} vs {player.current_team_name}")
            if previous and previous.on_loan and player.on_loan and not player.loan_until:
                player.loan_until = previous.loan_until
            players[key], rank[key] = player, priority
        else:
            if previous.on_loan and player.on_loan and not previous.loan_until:
                previous.loan_until = player.loan_until
            if (priority == rank[key] and not previous.on_loan and not player.on_loan
                    and previous.current_team_id != player.current_team_id):
                conflicts.append(f"{key}: {previous.current_team_name} vs {player.current_team_name}")
    return players, conflicts


def add_wikidata(players: dict[str, Player], cache: Path) -> dict[str, str]:
    """Fill dates of birth; return {player key: Commons file name}."""
    by_item: dict[str, list[Player]] = {}
    for player in players.values():
        if player.wikidata_id:
            by_item.setdefault(player.wikidata_id, []).append(player)
    images: dict[str, str] = {}
    for batch in chunks(sorted(by_item), 50):
        entities = api(WIKIDATA_API, {
            "action": "wbgetentities", "ids": "|".join(batch), "props": "claims",
        }, cache).get("entities", {})
        for item_id in batch:
            entity = entities.get(item_id, {})
            births = claim_ids(entity, "P569")
            image = claim_ids(entity, "P18")
            for player in by_item[item_id]:
                if births and isinstance(births[0], dict):
                    date = births[0].get("time", "")[1:11]
                    if re.match(r"\d{4}-\d{2}-\d{2}$", date) and not date.endswith("-00"):
                        player.date_of_birth = date
                if image:
                    images[player.key] = image[0]
    return images


def detect_mime(content: bytes) -> str | None:
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def title_batches(names: list[str], limit: int = 50, max_chars: int = 2500):
    """Batches of at most `limit` names whose encoded length keeps URLs short."""
    batch: list[str] = []
    size = 0
    for name in names:
        length = len(quote(name)) + 10
        if batch and (len(batch) == limit or size + length > max_chars):
            yield batch
            batch, size = [], 0
        batch.append(name)
        size += length
    if batch:
        yield batch


def add_photos(players: dict[str, Player], images: dict[str, str], cache: Path) -> int:
    files = sorted(set(images.values()))
    info: dict[str, dict] = {}
    for batch in title_batches(files):
        data = api(COMMONS_API, {
            "action": "query", "titles": "|".join(f"File:{name}" for name in batch),
            "prop": "imageinfo", "iiprop": "url|mime|extmetadata",
            "iiurlwidth": str(PHOTO_WIDTH),
        }, cache)["query"]
        rename = {item["to"]: item["from"] for item in data.get("normalized", [])}
        for page in data.get("pages", []):
            if page.get("imageinfo"):
                original = rename.get(page["title"], page["title"])
                info[original.removeprefix("File:")] = page["imageinfo"][0]
    stored = 0
    for done, (key, file_name) in enumerate(sorted(images.items()), start=1):
        meta = info.get(file_name) or info.get(file_name.replace("_", " "))
        if not meta or not meta.get("thumburl"):
            continue
        ext = meta.get("extmetadata", {})
        licence = strip_markup(ext.get("LicenseShortName", {}).get("value", ""))
        if not licence or re.search(r"fair use|non-free", licence, re.I):
            continue
        artist = strip_markup(ext.get("Artist", {}).get("value", "")) or "Unknown author"
        try:
            content = fetch(meta["thumburl"], cache / "photos", binary=True)
        except (HTTPError, URLError) as error:
            print(f"  photo failed for {key}: {error}", file=sys.stderr)
            continue
        mime = detect_mime(content)
        if mime is None:
            continue
        players[key].photo = {
            "content": content, "mime": mime, "licence": licence, "artist": artist[:500],
            "url": meta.get("descriptionurl", ""), "sha256": hashlib.sha256(content).hexdigest(),
        }
        stored += 1
        if done % 250 == 0:
            print(f"  photos {done}/{len(images)}", file=sys.stderr)
    return stored


# ---------------------------------------------------------------- output

def write_reports(clubs: list[Club], players: dict[str, Player], counts: dict[int, int],
                  conflicts: list[str]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with (OUTPUT_DIR / "player-import-clubs.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["team_name", "competitions", "wikipedia_title", "wikidata_id", "matched_by", "squad_rows"])
        for club in clubs:
            writer.writerow([club.name, " ".join(club.competitions), club.title or "",
                             club.wikidata_id or "", club.matched_by, counts.get(club.team_id, 0)])
    with (OUTPUT_DIR / "player-import-players.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["player", "current_team", "on_loan", "loan_from", "loan_until", "squad",
                         "number", "position", "nationality", "born", "photo_licence"])
        for player in sorted(players.values(), key=lambda p: (p.current_team_name, p.name)):
            writer.writerow([player.name, player.current_team_name, player.on_loan,
                             player.loan_from_team_name or "", player.loan_until or "", player.squad,
                             player.number or "", player.position or "", player.nationality or "",
                             player.date_of_birth or "", player.photo["licence"] if player.photo else ""])
    (OUTPUT_DIR / "player-import-conflicts.txt").write_text("\n".join(conflicts) + "\n", encoding="utf-8")


def sql_text(value: object) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def run_script(sql: str) -> None:
    subprocess.run(psql_args(interactive=True), input=sql.encode("utf-8"), check=True)


def store(clubs: list[Club], players: dict[str, Player], retrieved_at: datetime) -> None:
    run_script(SCHEMA_FILE.read_text(encoding="utf-8"))
    matched = [c for c in clubs if c.title]
    run_script("BEGIN;\n" + "".join(
        f"""INSERT INTO football.team_sources (team_id, wikipedia_title, wikidata_id, matched_by)
            VALUES ({c.team_id}, {sql_text(c.title)}, {sql_text(c.wikidata_id)}, {sql_text(c.matched_by)})
            ON CONFLICT (team_id) DO UPDATE SET wikipedia_title = EXCLUDED.wikipedia_title,
              wikidata_id = EXCLUDED.wikidata_id, matched_by = EXCLUDED.matched_by, updated_at = now();\n"""
        for c in matched
    ) + "COMMIT;\n")

    columns = ("player_key", "wikipedia_title", "wikidata_id", "full_name", "nationality", "position",
               "date_of_birth", "shirt_number", "squad", "current_team_id", "current_team_name",
               "on_loan", "loan_from_team_id", "loan_from_team_name", "loan_until", "role_note",
               "photo_image", "photo_mime_type", "photo_source_url", "photo_license",
               "photo_attribution", "photo_sha256", "source_url", "source_license", "source_retrieved_at")
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in columns[1:])
    # Two players can share a Wikidata item only through a data error; keep the first.
    seen_items: set[str] = set()
    rows = []
    for player in sorted(players.values(), key=lambda p: p.key):
        wikidata_id = player.wikidata_id if player.wikidata_id not in seen_items else None
        if wikidata_id:
            seen_items.add(wikidata_id)
        photo = player.photo
        rows.append("(" + ", ".join([
            sql_text(player.key), sql_text(player.title), sql_text(wikidata_id), sql_text(player.name),
            sql_text(player.nationality), sql_text(player.position),
            sql_text(player.date_of_birth) + ("::date" if player.date_of_birth else ""),
            sql_text(player.number), sql_text(player.squad), sql_text(player.current_team_id),
            sql_text(player.current_team_name), sql_text(player.on_loan),
            sql_text(player.loan_from_team_id), sql_text(player.loan_from_team_name),
            sql_text(player.loan_until), sql_text(player.role_note),
            f"decode('{photo['content'].hex()}', 'hex')" if photo else "NULL",
            sql_text(photo["mime"] if photo else None), sql_text(photo["url"] if photo else None),
            sql_text(photo["licence"] if photo else None), sql_text(photo["artist"] if photo else None),
            sql_text(photo["sha256"] if photo else None), sql_text(player.source_url),
            sql_text(SQUAD_LICENSE), sql_text(retrieved_at.isoformat()) + "::timestamptz",
        ]) + ")")
    statements = ["BEGIN;", "CREATE TEMP TABLE seen_players (player_key text PRIMARY KEY) ON COMMIT DROP;",
                  f"INSERT INTO seen_players VALUES ({'), ('.join(sql_text(p.key) for p in players.values())});"
                  if players else ""]
    # Players no longer in any tracked squad are removed (import_player_careers.py
    # adds them back as former players); the rest are upserted.
    statements.append(
        # Former players belong to import_player_careers.py; leave them alone.
        "DELETE FROM football.players p WHERE p.squad <> 'former' AND NOT EXISTS "
        "(SELECT 1 FROM seen_players s WHERE s.player_key = p.player_key);"
    )
    for batch in chunks(rows, 200):
        statements.append(
            f"INSERT INTO football.players ({', '.join(columns)}) VALUES\n" + ",\n".join(batch)
            + f"\nON CONFLICT (player_key) DO UPDATE SET {updates}, updated_at = now();"
        )
    statements.append("COMMIT;")
    run_script("\n".join(statements))


# ---------------------------------------------------------------- main

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--season", default="2026/27")
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--dry-run", action="store_true", help="write the review CSVs only")
    parser.add_argument("--no-photos", action="store_true", help="skip downloading photos")
    parser.add_argument("--contact", help="URL or email added to the User-Agent (Wikimedia policy); "
                        "without it Wikimedia throttles requests heavily")
    args = parser.parse_args()
    if args.contact:
        global USER_AGENT
        USER_AGENT = f"football-o-metry/1.0 ({args.contact}; local squad import)"
    if not args.cache.parent.exists():
        parser.error(f"cache parent {args.cache.parent} is missing (is the SSD mounted?)")
    retrieved_at = datetime.now(timezone.utc)

    clubs = current_clubs(args.season)
    overrides = read_overrides()
    print(f"{len(clubs)} clubs in {args.season}", file=sys.stderr)
    for club in clubs:
        if club.name in overrides:
            club.title, club.matched_by = overrides[club.name], "override"
        else:
            match_club(club, args.cache)
    # Canonical article titles (and Wikidata ids) for the matched clubs.
    resolved = resolve_titles([c.title for c in clubs if c.title], args.cache)
    for club in clubs:
        if club.title in resolved:
            club.title, item = resolved[club.title]
            club.wikidata_id = club.wikidata_id or item
        elif club.title:
            print(f"  article not found: {club.title} ({club.name})", file=sys.stderr)
            club.title = None
    duplicates = {t for t in (c.title for c in clubs if c.title) if [c.title for c in clubs].count(t) > 1}
    for club in clubs:
        if club.title in duplicates:
            print(f"  two clubs share {club.title}; skipping {club.name}", file=sys.stderr)
            club.title = None

    entries: list[SquadEntry] = []
    counts: dict[int, int] = {}
    for club in clubs:
        if not club.title:
            continue
        data = api(WIKIPEDIA_API, {"action": "parse", "page": club.title, "prop": "wikitext"}, args.cache)
        found = squad_entries(data.get("parse", {}).get("wikitext", ""), club.team_id)
        counts[club.team_id] = len(found)
        entries.extend(found)

    link_titles = [e.title for e in entries if e.title]
    link_titles += [first_link(m.group(1))[0] for e in entries
                    for m in [LOAN_TO.search(e.other) or LOAN_FROM.search(e.other)] if m]
    titles = resolve_titles([t for t in link_titles if t], args.cache)
    players, conflicts = build_players(entries, {c.team_id: c for c in clubs}, titles)
    images = add_wikidata(players, args.cache)
    photos = 0 if args.no_photos else add_photos(players, images, args.cache)

    write_reports(clubs, players, counts, conflicts)
    missing = [c.name for c in clubs if not counts.get(c.team_id)]
    print(
        f"clubs matched {sum(1 for c in clubs if c.title)}/{len(clubs)}, "
        f"with squads {len(clubs) - len(missing)}; players {len(players)}, "
        f"on loan {sum(p.on_loan for p in players.values())}, photos {photos}; "
        f"conflicts {len(conflicts)}",
        file=sys.stderr,
    )
    if missing:
        print("no squad found: " + "; ".join(missing), file=sys.stderr)
    if args.dry_run:
        print(f"dry run: review {OUTPUT_DIR}/player-import-*.csv", file=sys.stderr)
        return 0
    store(clubs, players, retrieved_at)
    print("stored", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
