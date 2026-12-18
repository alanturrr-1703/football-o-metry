#!/usr/bin/env python3
"""Import a club's season from its English Wikipedia season article, and its stadium.

From the season article ("2026–27 Real Madrid CF season") this reads:

* the squad statistics table (appearances and goals per competition),
* the clean sheets table and the disciplinary record,
* every match box: date, competition, opponent, score, scorers with minutes,
  venue, attendance and referee.

From the stadium article it reads the infobox capacity and opening date.

Players are linked to football.players through their article titles, and
matches to football.matches by date and club. Responses are cached on the SSD
like the other Wikimedia imports; pass --contact as Wikimedia asks.

    python3 scripts/import_club_season.py --contact <url-or-email>
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import import_players as ip  # noqa: E402

LICENSE = "CC BY-SA 4.0 (Wikipedia)"
MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], start=1)}
HEADING = re.compile(r"^(={2,5})\s*(.*?)\s*\1\s*$", re.M)
FOOTBALLBOX = re.compile(r"\{\{\s*football\s?box(?: collapsible)?\s*\|", re.I)
EFS_START = re.compile(r"\{\{\s*(?:Efs|Extended football squad) start\s*\|", re.I)
EFS_PLAYER = re.compile(r"\{\{\s*(?:Efs|Extended football squad) player2?\s*\|", re.I)
SS_HEADER = re.compile(r"\{\{\s*fb ss header(?: \d)?\s*\|", re.I)
SS_PLAYER = re.compile(r"\{\{\s*fb ss player(?: \d)?\s*\|", re.I)
DISC_HEADER = re.compile(r"\{\{\s*fb disc header \d\s*\|", re.I)
DISC_PLAYER = re.compile(r"\{\{\s*fb disc player \d\s*\|", re.I)
GOAL = re.compile(r"\{\{\s*goal\s*\|", re.I)


def competition_name(text: str) -> str | None:
    """Normalise headers such as 'CdR' or '2026–27 UEFA Champions League'."""
    plain = ip.strip_markup(re.sub(r"<abbr title=\"([^\"]+)\">[^<]*</abbr>", r"\1", text)).lower()
    if "uefa super cup" in plain or "european super cup" in plain:
        return "UEFA Super Cup"
    if "supercopa" in plain or "super cup" in plain:
        return "Supercopa de España"
    if "copa" in plain or plain == "cdr":
        return "Copa del Rey"
    if "champions" in plain or plain == "ucl":
        return "Champions League"
    if "club world cup" in plain:
        return "FIFA Club World Cup"
    if "intercontinental" in plain:
        return "FIFA Intercontinental Cup"
    if "liga" in plain or "primera" in plain:
        return "La Liga"
    if "friendl" in plain or "pre-season" in plain:
        return "Friendly"
    return None


def named_and_positional(body: str) -> tuple[dict[str, str], list[str]]:
    named, positional = {}, []
    for part in ip.split_params(body)[1:]:
        key, eq, value = part.partition("=")
        if eq and re.fullmatch(r"\s*[\w ]+\s*", key) and "[[" not in key:
            named[key.strip().lower()] = value.strip()
        else:
            positional.append(part.strip())
    return named, positional


def to_int(text: str | None) -> int:
    digits = re.sub(r"[^\d]", "", ip.strip_markup(text or ""))
    return int(digits) if digits else 0


def appearances(text: str | None) -> int:
    """'25+11' (starts + substitute appearances) counts as 36."""
    return sum(int(n) for n in re.findall(r"\d+", ip.strip_markup(text or "")))


def goals_value(text: str | None) -> int:
    """Goalkeepers' columns hold goals conceded as negative numbers; those are not goals scored."""
    plain = ip.strip_markup(text or "").strip()
    return 0 if plain.startswith(("-", "−", "–")) else to_int(plain)


def parse_date(text: str) -> date | None:
    start = re.search(r"\{\{\s*start date[^|]*\|\s*(\d{4})\s*\|\s*(\d{1,2})\s*\|\s*(\d{1,2})", text, re.I)
    if start:
        return date(int(start[1]), int(start[2]), int(start[3]))
    plain = ip.strip_markup(text)
    m = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", plain)
    if m and m[2].lower() in MONTHS:
        return date(int(m[3]), MONTHS[m[2].lower()], int(m[1]))
    m = re.search(r"([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})", plain)
    if m and m[1].lower() in MONTHS:
        return date(int(m[3]), MONTHS[m[1].lower()], int(m[2]))
    return None


@dataclass
class StatRow:
    name: str
    title: str | None
    number: int | None = None
    position: str | None = None
    nationality: str | None = None
    by_competition: dict[str, dict[str, int]] = field(default_factory=dict)

    def add(self, competition: str, **values: int) -> None:
        bucket = self.by_competition.setdefault(competition, {})
        for key, value in values.items():
            bucket[key] = bucket.get(key, 0) + value


@dataclass
class Goal:
    scorer: str
    title: str | None
    minute: str | None
    own_goal: bool
    penalty: bool
    for_team: bool


@dataclass
class MatchRow:
    competition: str
    round: str | None
    match_date: date
    kickoff: str | None
    opponent: str
    home: bool
    team_score: int | None
    opponent_score: int | None
    result: str | None
    stadium: str | None
    attendance: int | None
    referee: str | None
    note: str | None
    report_url: str | None
    goals: list[Goal]


def squad_statistics(text: str, rows: dict[str, StatRow]) -> None:
    starts = ip.template_bodies(text, EFS_START)
    competitions = [competition_name(p) or ip.strip_markup(p) for p in ip.split_params(starts[0])[1:] if p.strip()] if starts else []
    for body in ip.template_bodies(text, EFS_PLAYER):
        named, numbers = named_and_positional(body)
        title, shown = ip.first_link(named.get("name", ""))
        if not shown:
            continue
        row = rows.setdefault(shown, StatRow(shown, title))
        row.title = row.title or title
        row.number = to_int(named.get("no")) or row.number
        row.position = ip.strip_markup(named.get("pos", "")) or row.position
        row.nationality = ip.strip_markup(named.get("nat", "")) or row.nationality
        numbers = [v for v in numbers if v.strip()]
        for index, competition in enumerate(competitions):
            if index * 2 + 1 < len(numbers):
                row.add(competition, appearances=appearances(numbers[index * 2]), goals=goals_value(numbers[index * 2 + 1]))
    # The late-2000s layout: {{fb ss header|c1=..}} and {{fb ss player|p=..|c1a=..|c1g=..}}.
    headers = ip.template_bodies(text, SS_HEADER)
    if headers:
        named, _ = named_and_positional(headers[0])
        columns = {key[1:]: competition_name(value) or ip.strip_markup(value)
                   for key, value in named.items() if re.fullmatch(r"c\d", key)}
        for body in ip.template_bodies(text, SS_PLAYER):
            values, _ = named_and_positional(body)
            title, shown = ip.first_link(values.get("p", ""))
            if not shown:
                continue
            row = rows.setdefault(shown, StatRow(shown, title))
            row.number = to_int(values.get("n")) or row.number
            row.position = ip.strip_markup(values.get("pos", "")) or row.position
            row.nationality = ip.strip_markup(values.get("nb", "")) or row.nationality
            for index, competition in columns.items():
                row.add(competition, appearances=appearances(values.get(f"c{index}a")),
                        goals=goals_value(values.get(f"c{index}g")))


def table_after(text: str, heading: str) -> str:
    match = re.search(rf"^={{2,5}}\s*{re.escape(heading)}\s*={{2,5}}\s*$", text, re.M | re.I)
    if not match:
        return ""
    rest = text[match.end():]
    end = HEADING.search(rest)
    return rest[: end.start() if end else len(rest)]


def clean_sheets(text: str, rows: dict[str, StatRow]) -> None:
    section = table_after(text, "Clean sheets")
    headers = [competition_name(h) for h in re.findall(r"^!(?:[^|\n]*\|)?(.+)$", section, re.M)]
    competitions = [h for h in headers if h]
    for line in section.splitlines():
        if "[[" not in line or "||" not in line:
            continue
        cells = line.split("||")
        title, shown = ip.first_link(cells[0])
        numbers = [to_int(c) for c in cells[1:]]
        row = rows.setdefault(shown, StatRow(shown, title))
        for index, competition in enumerate(competitions):
            if index < len(numbers):
                row.add(competition, clean_sheets=numbers[index])


def discipline(text: str, rows: dict[str, StatRow]) -> None:
    headers = ip.template_bodies(text, DISC_HEADER)
    if not headers:
        return
    named, _ = named_and_positional(headers[0])
    competitions = {key[1:]: competition_name(value) or ip.strip_markup(value)
                    for key, value in named.items() if re.fullmatch(r"c\d", key)}
    for body in ip.template_bodies(text, DISC_PLAYER):
        values, _ = named_and_positional(body)
        title, shown = ip.first_link(values.get("p", ""))
        if not shown:
            continue
        row = rows.setdefault(shown, StatRow(shown, title))
        for index, competition in competitions.items():
            row.add(competition, yellow_cards=to_int(values.get(f"yc{index}")),
                    second_yellows=to_int(values.get(f"syc{index}")), red_cards=to_int(values.get(f"rc{index}")))


def parse_goals(text: str, for_team: bool) -> list[Goal]:
    goals: list[Goal] = []
    for chunk in re.split(r"\n|<br\s*/?>", text or ""):
        if not GOAL.search(chunk):
            continue
        before = chunk[: GOAL.search(chunk).start()].lstrip("*: ")
        title, shown = ip.first_link(before)
        if not shown:
            # Older articles put the scorer after the templates: "{{goal|81}} [[Sneijder]]".
            after = re.sub(r"\{\{[^{}]*\}\}", "", chunk[GOAL.search(chunk).start():])
            title, shown = ip.first_link(after)
        if not shown:
            continue
        for body in ip.template_bodies(chunk, GOAL):
            tokens = [t.strip() for t in ip.split_params(body)[1:]]
            current: dict | None = None
            for token in tokens:
                if re.fullmatch(r"\d+(\+\d+)?'?", token):
                    if current:
                        goals.append(Goal(shown, title, **current, for_team=for_team))
                    current = {"minute": token.rstrip("'"), "own_goal": False, "penalty": False}
                elif current and token:
                    low = token.lower()
                    current["own_goal"] |= "o.g" in low or low == "og"
                    current["penalty"] |= "pen" in low
            if current:
                goals.append(Goal(shown, title, **current, for_team=for_team))
    return goals


def match_boxes(text: str, club_words: list[str]) -> list[MatchRow]:
    # Track the competition from the headings each box sits under.
    marks = [(m.start(), len(m.group(1)), m.group(2)) for m in HEADING.finditer(text)]
    rows: list[MatchRow] = []
    for match in FOOTBALLBOX.finditer(text):
        competition = None
        for position, _level, title in marks:
            if position > match.start():
                break
            competition = competition_name(title) or competition
        body = ip.template_bodies(text[match.start():], FOOTBALLBOX)[0]
        named, _ = named_and_positional(body)
        team1 = ip.strip_markup(named.get("team1", ""))
        team2 = ip.strip_markup(named.get("team2", ""))
        is_club = lambda name: any(word.lower() in name.lower() for word in club_words)  # noqa: E731
        if is_club(team1) == is_club(team2):
            continue
        home = is_club(team1)
        when = parse_date(named.get("date", ""))
        if not when:
            continue
        score = ip.strip_markup(re.sub(r"\[\S+\s+([^\]]+)\]", r"\1", named.get("score", "")))
        found = re.search(r"(\d+)\s*[–\-−]\s*(\d+)", score)
        s1, s2 = (int(found[1]), int(found[2])) if found else (None, None)
        team_score, opponent_score = (s1, s2) if home else (s2, s1)
        goals = parse_goals(named.get("goals1", ""), home) + parse_goals(named.get("goals2", ""), not home)
        result = ip.strip_markup(named.get("result", "")) or None
        if result and result.upper() not in ("W", "D", "L"):
            result = None
        if team_score is not None and not result:
            result = "W" if team_score > opponent_score else "D" if team_score == opponent_score else "L"
        attendance = to_int(named.get("attendance")) or None
        rows.append(MatchRow(
            competition=competition or "Other",
            round=ip.strip_markup(named.get("round", "")) or None,
            match_date=when,
            kickoff=(re.search(r"\d{1,2}:\d{2}", named.get("time", "")) or [None])[0],
            opponent=team2 if home else team1,
            home=home,
            team_score=team_score,
            opponent_score=opponent_score,
            result=result if team_score is not None else None,
            stadium=ip.strip_markup(named.get("stadium", "")) or None,
            attendance=attendance,
            referee=ip.strip_markup(named.get("referee", "")) or None,
            note=ip.strip_markup(named.get("note", "")) or None,
            report_url=(re.search(r"https?://\S+", named.get("report", "")) or [None])[0],
            goals=goals,
        ))
    return rows


def stadium_facts(text: str) -> dict:
    infobox = ip.template_bodies(text, re.compile(r"\{\{\s*Infobox (?:stadium|venue)\s*\|", re.I))
    if not infobox:
        return {}
    named, _ = named_and_positional(infobox[0])
    capacity = re.search(r"\d{1,3}(?:[,.]\d{3})+|\d{4,6}", ip.strip_markup(named.get("capacity", "")))
    return {
        "capacity": int(re.sub(r"[,.]", "", capacity[0])) if capacity else None,
        "opened": parse_date(named.get("opened", "")),
    }


SORTNAME = re.compile(r"\{\{\s*sortname\s*\|([^{}]*)\}\}", re.I)


def expand_sortname(text: str) -> str:
    """{{sortname|Iker|Casillas}} -> [[Iker Casillas]]; a third value is the article title."""
    def link(match: re.Match) -> str:
        parts = [part.strip() for part in match.group(1).split("|")]
        positional = [part for part in parts if "=" not in part]
        shown = " ".join(part for part in positional[:2] if part)
        if not shown:
            return match.group(0)
        target = positional[2] if len(positional) > 2 and positional[2] else shown
        return f"[[{target}|{shown}]]" if target != shown else f"[[{shown}]]"
    return SORTNAME.sub(link, text)


def page(title: str, cache: Path) -> tuple[str, int | None]:
    data = ip.api(ip.WIKIPEDIA_API, {"action": "parse", "page": title, "prop": "wikitext|revid", "redirects": "1"}, cache)
    if not data:
        raise SystemExit(f"Wikipedia article not found: {title}")
    return expand_sortname(data["parse"]["wikitext"]), data["parse"].get("revid")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--club", default="Real Madrid CF", help="team name in football.teams")
    parser.add_argument("--club-words", default="Real Madrid", help="how match boxes name the club")
    parser.add_argument("--season", default="2026/27")
    parser.add_argument("--article", default="2026–27 Real Madrid CF season")
    parser.add_argument("--stadium-slug", default="bernabeu")
    parser.add_argument("--stadium-name", default="Estadio Santiago Bernabéu")
    parser.add_argument("--stadium-title", default="Santiago Bernabéu Stadium")
    parser.add_argument("--stadium-city", default="Madrid")
    parser.add_argument("--cache", type=Path, default=ip.DEFAULT_CACHE)
    parser.add_argument("--contact", help="URL or email added to the User-Agent (Wikimedia policy)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.contact:
        ip.USER_AGENT = f"football-o-metry/1.0 ({args.contact}; club season import)"
    retrieved = datetime.now(timezone.utc)

    team_id = ip.run_sql(f"SELECT team_id FROM football.teams WHERE team_name = {ip.sql_text(args.club)}", capture=True)
    if not team_id:
        raise SystemExit(f"{args.club} is not in football.teams")
    team_id = int(team_id)

    text, revision = page(args.article, args.cache)
    source = ip.wiki_url(args.article) + (f"?oldid={revision}" if revision else "")
    updated = re.search(r"\{\{\s*(?:Updated|Fb cs footer)[^}]*?(?:\|u=)?(\d{1,2} [A-Z][a-z]+ \d{4})", text)
    stats: dict[str, StatRow] = {}
    squad_statistics(text, stats)
    clean_sheets(text, stats)
    discipline(text, stats)
    matches = match_boxes(text, [w.strip() for w in args.club_words.split(",")])
    facts_text, _ = page(args.stadium_title, args.cache)
    facts = stadium_facts(facts_text)

    titles = [row.title for row in stats.values()] + [g.title for m in matches for g in m.goals if g.for_team]
    resolved = ip.resolve_titles([t for t in titles if t], args.cache)
    known = dict(line.split("\t", 1)[::-1] for line in ip.run_sql(
        "SELECT player_id || E'\\t' || wikipedia_title FROM football.players WHERE wikipedia_title IS NOT NULL",
        capture=True).splitlines() if "\t" in line)
    player_id = lambda title: int(known[resolved[title][0]]) if title in resolved and resolved[title][0] in known else None  # noqa: E731

    linked = sum(1 for row in stats.values() if player_id(row.title))
    played = [m for m in matches if m.team_score is not None]
    print(f"{args.article}: {len(stats)} players ({linked} linked), {len(matches)} matches "
          f"({len(played)} played, {sum(len(m.goals) for m in matches)} goals); stadium {facts}")
    if args.dry_run:
        for row in list(stats.values())[:5]:
            print(" ", row.name, row.title, player_id(row.title), row.by_competition)
        for m in matches[:4]:
            print(" ", m.match_date, m.competition, m.opponent, m.team_score, m.opponent_score, m.attendance,
                  [(g.scorer, g.minute, g.own_goal, g.penalty) for g in m.goals])
        return 0

    q = ip.sql_text
    sql = [Path(__file__).resolve().parent.parent.joinpath("db/008_stadiums_and_club_seasons.sql").read_text(), "BEGIN;"]
    sql.append(f"""INSERT INTO football.stadiums (slug, name, team_id, city, opened, capacity, wikipedia_title,
        source_url, source_license, source_retrieved_at) VALUES ({q(args.stadium_slug)}, {q(args.stadium_name)}, {team_id},
        {q(args.stadium_city)}, {q(facts.get('opened') and facts['opened'].isoformat())}::date, {q(facts.get('capacity'))},
        {q(args.stadium_title)}, {q(ip.wiki_url(args.stadium_title))}, {q(LICENSE)}, {q(retrieved.isoformat())})
        ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name, team_id = EXCLUDED.team_id, city = EXCLUDED.city,
        opened = EXCLUDED.opened, capacity = EXCLUDED.capacity, wikipedia_title = EXCLUDED.wikipedia_title,
        source_url = EXCLUDED.source_url, source_retrieved_at = EXCLUDED.source_retrieved_at;""")
    sql.append(f"DELETE FROM football.player_season_stats WHERE team_id = {team_id} AND season = {q(args.season)};")
    sql.append(f"DELETE FROM football.club_season_matches WHERE team_id = {team_id} AND season = {q(args.season)};")
    common = f"{q(source)}, {q(LICENSE)}, {q(retrieved.isoformat())}"
    for row in stats.values():
        for competition, values in row.by_competition.items():
            sql.append(f"""INSERT INTO football.player_season_stats (team_id, season, competition, player_name, player_id,
                wikipedia_title, shirt_number, position, nationality, appearances, goals, yellow_cards, second_yellows,
                red_cards, clean_sheets, updated_label, source_url, source_license, source_retrieved_at) VALUES (
                {team_id}, {q(args.season)}, {q(competition)}, {q(row.name)}, {q(player_id(row.title))}, {q(row.title)},
                {q(row.number)}, {q(row.position)}, {q(row.nationality)}, {values.get('appearances', 0)}, {values.get('goals', 0)},
                {values.get('yellow_cards', 0)}, {values.get('second_yellows', 0)}, {values.get('red_cards', 0)},
                {values.get('clean_sheets', 0)}, {q(updated[1] if updated else None)}, {common});""")
    seen = set()
    for m in matches:
        key = (m.match_date, m.opponent)
        if key in seen:
            continue
        seen.add(key)
        club_side = "home_team" if m.home else "away_team"
        sql.append(f"""INSERT INTO football.club_season_matches (team_id, season, competition, round, match_date, kickoff,
            opponent, home, team_score, opponent_score, result, stadium, attendance, referee, note, match_id, report_url,
            source_url, source_license, source_retrieved_at) VALUES ({team_id}, {q(args.season)}, {q(m.competition)},
            {q(m.round)}, {q(m.match_date.isoformat())}::date, {q(m.kickoff)}, {q(m.opponent)}, {q(m.home)},
            {q(m.team_score)}, {q(m.opponent_score)}, {q(m.result)}, {q(m.stadium)}, {q(m.attendance)}, {q(m.referee)},
            {q(m.note)}, (SELECT match_id FROM football.matches WHERE match_date = {q(m.match_date.isoformat())}::date
              AND {club_side} = {q(args.club)} ORDER BY match_id LIMIT 1), {q(m.report_url)}, {common});""")
        for ordinal, g in enumerate(m.goals):
            sql.append(f"""INSERT INTO football.club_season_goals (team_id, match_date, opponent, ordinal, for_team, scorer,
                player_id, minute, own_goal, penalty) VALUES ({team_id}, {q(m.match_date.isoformat())}::date,
                {q(m.opponent)}, {ordinal}, {q(g.for_team)}, {q(g.scorer)},
                {q(player_id(g.title) if g.for_team and not g.own_goal else None)}, {q(g.minute)}, {q(g.own_goal)},
                {q(g.penalty)});""")
    sql.append("COMMIT;")
    ip.run_script("\n".join(sql))
    print("stored")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
