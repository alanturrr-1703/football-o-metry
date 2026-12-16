#!/usr/bin/env python3
"""Find team names that refer to the same club and merge them to one name.

The three match sources spell clubs differently ("Man City",
"Manchester City FC", "Manchester City FC (ENG)", "Manchester City"). This
script groups those spellings deterministically and, with ``--apply``,
rewrites football.matches and football.teams so each club has one canonical
name. Every spelling is kept in football.team_aliases, and a trigger maps
aliases to the canonical name on future imports.

Matching rules, in order (the same input always gives the same result):

1. Overrides from db/team_alias_overrides.csv (reviewed by a person).
2. Equal normalised keys: accents, punctuation, legal-form words (FC, CF, SC,
   ...), years and country codes are removed and abbreviations/translations are
   unified ("Man" -> "manchester", "München" -> "munich").
3. Containment: a club whose key is contained in exactly one other club's key
   ("Leeds" in "Leeds United") is merged with it.

Automatic merges (rules 2 and 3) are refused when:

* the two clubs have different countries;
* both names appear in the same competition and season from the same source
  (they were two different teams in that season); or
* the merge would join two different football-data.co.uk names, which that
  source uses consistently for distinct clubs (e.g. "Ajaccio" and
  "Ajaccio GFCO").

The canonical name follows the "official long name" style: the OpenFootball
domestic name, else the longest OpenFootball Champions League name with
its country code removed, else the Wikipedia name, else the football-data name.

Usage:
    python3 scripts/resolve_team_aliases.py            # dry run + report
    python3 scripts/resolve_team_aliases.py --apply    # back up, then merge
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_FILE = ROOT / "db/003_team_aliases.sql"
OVERRIDES_FILE = ROOT / "db/team_alias_overrides.csv"
DEFAULT_REPORT = ROOT / "scripts/output/team-alias-report.csv"
DEFAULT_BACKUP_DIR = Path("/Volumes/PortableSSD/football-data/backups")

FOOTBALL_DATA = "football-data.co.uk"
OPENFOOTBALL = "OpenFootball"
WIKIPEDIA = "Wikipedia"

DOMESTIC_COUNTRY = {"E0": "ENG", "SP1": "ESP", "I1": "ITA", "F1": "FRA", "P1": "POR"}
# Monaco plays in the French league; OpenFootball sometimes labels it MCO.
COUNTRY_EQUIVALENTS = {"MCO": "FRA"}
COUNTRY_SUFFIX = re.compile(r"\s*\(([A-Z]{3})\)\s*$")

# Words that describe a club's legal form or are filler, not its identity.
IGNORED_TOKENS = {
    "1", "ac", "acf", "afc", "aj", "as", "bc", "bk", "bsc", "ca", "calcio",
    "cd", "cf", "cfc", "club", "clube", "cs", "da", "de", "del", "di", "do",
    "e", "es", "fc", "fk", "ff", "gd", "gfc", "gnk", "hsc", "if", "kaa",
    "krc", "kv", "nk", "ogc", "osc", "pae", "pfc", "rc", "rcd", "rsc", "sc",
    "sco", "sd", "sfp", "sk", "sl", "ss", "ssc", "tc", "the", "ud", "us",
}
# Abbreviations and translations, applied to every name the same way.
TOKEN_SYNONYMS = {
    "man": "manchester",
    "utd": "united",
    "nottm": "nottingham",
    "weds": "wednesday",
    "sp": "sporting",
    "cp": "portugal",
    "bor": "borussia",
    "internazionale": "inter",
    "milano": "milan",
    "munchen": "munich",
    "moskva": "moscow",
    "praha": "prague",
    "kiev": "kyiv",
    "dinamo": "dynamo",
    "athen": "athens",
    "olympiakos": "olympiacos",
    "kobenhavn": "copenhagen",
    "bucuresti": "bucharest",
    "st": "saint",
    "rb": "red bull",
    "sg": "saint germain",
    "psg": "paris saint germain",
}
# Letters that Unicode decomposition does not reduce to ASCII.
TRANSLITERATION = str.maketrans(
    {"ø": "o", "Ø": "o", "æ": "ae", "Æ": "ae", "ł": "l", "Ł": "l", "ß": "ss",
     "đ": "d", "Đ": "d", "ı": "i", "œ": "oe"}
)

SOURCE_PRIORITY = {OPENFOOTBALL: 0, WIKIPEDIA: 1, FOOTBALL_DATA: 2}


@dataclass
class NameRecord:
    name: str
    matches: int = 0
    sources: set[str] = field(default_factory=set)
    competitions: set[str] = field(default_factory=set)
    # (source, competition, season_start_year) triples the name appears in.
    appearances: set[tuple[str, str, int]] = field(default_factory=set)
    last_season: int = 0

    @property
    def country(self) -> str | None:
        suffix = COUNTRY_SUFFIX.search(self.name)
        if suffix:
            code = suffix.group(1)
            return COUNTRY_EQUIVALENTS.get(code, code)
        countries = {DOMESTIC_COUNTRY[c] for c in self.competitions if c in DOMESTIC_COUNTRY}
        return next(iter(countries)) if len(countries) == 1 else None

    @property
    def is_domestic_openfootball(self) -> bool:
        return any(
            source == OPENFOOTBALL and competition in DOMESTIC_COUNTRY
            for source, competition, _ in self.appearances
        )


@dataclass(frozen=True)
class Overrides:
    merges: list[tuple[str, str, str]]  # (name, same_as, note)
    separations: set[frozenset[str]]
    canonical: dict[str, str]  # any member name -> canonical name


@dataclass
class Resolution:
    clusters: list[list[str]]
    canonical: dict[str, str]  # every name -> canonical name
    decisions: list[dict[str, str]]


def strip_country(name: str) -> str:
    return COUNTRY_SUFFIX.sub("", name).strip()


def name_key(name: str) -> frozenset[str]:
    """Order-independent identity tokens for a team name."""
    text = strip_country(name).translate(TRANSLITERATION)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = text.casefold().replace("&", " and ").replace("'", "").replace(".", " ")
    tokens: list[str] = []
    for token in re.findall(r"[a-z0-9]+", text):
        tokens.extend(TOKEN_SYNONYMS.get(token, token).split())
    return frozenset(
        token for token in tokens
        if token not in IGNORED_TOKENS and token != "and" and not token.isdigit()
    )


class UnionFind:
    def __init__(self, names: list[str]) -> None:
        self.parent = {name: name for name in names}

    def find(self, name: str) -> str:
        while self.parent[name] != name:
            self.parent[name] = self.parent[self.parent[name]]
            name = self.parent[name]
        return name

    def union(self, a: str, b: str) -> None:
        root_a, root_b = self.find(a), self.find(b)
        if root_a != root_b:
            # Smallest name becomes the root so results never depend on order.
            low, high = sorted((root_a, root_b))
            self.parent[high] = low

    def groups(self) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        for name in sorted(self.parent):
            result.setdefault(self.find(name), []).append(name)
        return result


def merge_blocker(
    group_a: list[str],
    group_b: list[str],
    records: dict[str, NameRecord],
    overrides: Overrides,
) -> str | None:
    """Why two clusters must not be merged automatically, or None if they may."""
    for a in group_a:
        for b in group_b:
            if frozenset((a, b)) in overrides.separations:
                return f"override keeps {a!r} and {b!r} separate"
    countries = {records[n].country for n in group_a + group_b} - {None}
    if len(countries) > 1:
        return "different countries: " + ", ".join(sorted(countries))
    # Names already in one group were accepted together (e.g. by an override);
    # only a new pairing of two football-data names is refused.
    fd_a = sorted(n for n in group_a if FOOTBALL_DATA in records[n].sources)
    fd_b = sorted(n for n in group_b if FOOTBALL_DATA in records[n].sources)
    if fd_a and fd_b:
        return "two football-data names: " + ", ".join(fd_a + fd_b)
    seen_a = set().union(*(records[n].appearances for n in group_a))
    seen_b = set().union(*(records[n].appearances for n in group_b))
    shared = sorted(seen_a & seen_b)
    if shared:
        source, competition, season = shared[0]
        return f"both played in {competition} {season} ({source})"
    return None


def resolve(records: dict[str, NameRecord], overrides: Overrides) -> Resolution:
    names = sorted(records)
    forest = UnionFind(names)
    decisions: list[dict[str, str]] = []

    def decide(a: str, b: str, rule: str, status: str, detail: str = "") -> None:
        decisions.append({"name": a, "other": b, "rule": rule, "status": status, "detail": detail})

    # 1. Reviewed overrides are applied unconditionally.
    for name, same_as, note in overrides.merges:
        for value in (name, same_as):
            if value not in records:
                raise ValueError(f"Override refers to an unknown team name: {value!r}")
        forest.union(name, same_as)
        decide(name, same_as, "override", "merged", note)

    def try_merge(a: str, b: str, rule: str) -> bool:
        if forest.find(a) == forest.find(b):
            return False
        groups = forest.groups()
        blocker = merge_blocker(groups[forest.find(a)], groups[forest.find(b)], records, overrides)
        if blocker:
            decide(a, b, rule, "blocked", blocker)
            return False
        forest.union(a, b)
        decide(a, b, rule, "merged")
        return True

    # 2. Equal keys.
    by_key: dict[frozenset[str], list[str]] = {}
    for name in names:
        key = name_key(name)
        if key:
            by_key.setdefault(key, []).append(name)
    for key in sorted(by_key, key=lambda k: sorted(k)):
        group = by_key[key]
        for other in group[1:]:
            try_merge(group[0], other, "same-key")

    # 3. Containment: a club whose key is a strict subset of another club's
    # key ("Leeds" in "Leeds United"). The merge must be unique both ways, and
    # only clubs that could legally merge count as competitors. After each
    # merge the groups change, so the scan restarts; that keeps the result
    # independent of processing order.
    recorded: set[tuple[str, str]] = set()

    def record_once(a: str, b: str, status: str, detail: str) -> None:
        if (a, b) not in recorded:
            recorded.add((a, b))
            decide(a, b, "contained", status, detail)

    while True:
        groups = forest.groups()
        keys = {root: {name_key(n) for n in members} - {frozenset()} for root, members in groups.items()}
        countries = {root: {records[n].country for n in members} - {None} for root, members in groups.items()}

        def compatible(a: str, b: str) -> bool:
            return not (countries[a] and countries[b] and countries[a] != countries[b])

        def contained_in(a: str, b: str) -> bool:
            return compatible(a, b) and any(key < other for key in keys[a] for other in keys[b])

        def blocker(a: str, b: str) -> str | None:
            return merge_blocker(groups[a], groups[b], records, overrides)

        merged_any = False
        for root in sorted(groups):
            supersets = [other for other in sorted(groups) if other != root and contained_in(root, other)]
            legal = []
            for other in supersets:
                reason = blocker(root, other)
                if reason:
                    record_once(root, other, "blocked", reason)
                else:
                    legal.append(other)
            if not legal:
                continue
            # A nested chain (Betis < Real Betis < Real Betis Balompie) is not
            # ambiguous: join the nearest larger name.
            nearest = [o for o in legal if all(o == p or contained_in(o, p) for p in legal)]
            if len(nearest) != 1:
                record_once(root, "*", "ambiguous", "name is part of several clubs' names: " + " | ".join(legal))
                continue
            target = nearest[0]
            # "Lazio Roma" also contains "Roma", so "Lazio" may not claim it.
            rivals = [
                other for other in sorted(groups)
                if other not in (root, target)
                and contained_in(other, target)
                and not (contained_in(other, root) or contained_in(root, other))
                and blocker(other, target) is None
            ]
            if rivals:
                record_once(root, target, "ambiguous", "longer name also contains " + " | ".join(rivals))
                continue
            forest.union(root, target)
            decide(root, target, "contained", "merged")
            merged_any = True
            break
        if not merged_any:
            break

    clusters = sorted(forest.groups().values(), key=lambda group: group[0])
    canonical: dict[str, str] = {}
    for cluster in clusters:
        chosen = canonical_name(cluster, records, overrides)
        for name in cluster:
            canonical[name] = chosen
    duplicates = {
        value for value in canonical.values()
        if len({forest.find(n) for n, v in canonical.items() if v == value}) > 1
    }
    if duplicates:
        raise ValueError("Several clubs would share a canonical name: " + ", ".join(sorted(duplicates)))
    return Resolution(clusters, canonical, decisions)


def canonical_name(cluster: list[str], records: dict[str, NameRecord], overrides: Overrides) -> str:
    chosen = {overrides.canonical[name] for name in cluster if name in overrides.canonical}
    if len(chosen) > 1:
        raise ValueError(f"Conflicting canonical overrides for {cluster}: {sorted(chosen)}")
    if chosen:
        return chosen.pop()

    def rank(name: str) -> tuple:
        record = records[name]
        source = min(record.sources, key=lambda s: SOURCE_PRIORITY.get(s, 9))
        return (
            0 if record.is_domestic_openfootball else 1,
            SOURCE_PRIORITY.get(source, 9),
            -len(strip_country(name)),  # "official long name" style
            -record.last_season,
            -record.matches,
            name,
        )

    return strip_country(min(cluster, key=rank))


def read_overrides(path: Path) -> Overrides:
    merges: list[tuple[str, str, str]] = []
    separations: set[frozenset[str]] = set()
    canonical: dict[str, str] = {}
    if not path.exists():
        return Overrides(merges, separations, canonical)
    with path.open(encoding="utf-8", newline="") as file:
        rows = csv.DictReader(line for line in file if not line.lstrip().startswith("#"))
        for line_number, row in enumerate(rows, start=2):
            action = (row.get("action") or "").strip()
            name = (row.get("name") or "").strip()
            other = (row.get("other") or "").strip()
            note = (row.get("note") or "").strip()
            if not name or not other:
                raise ValueError(f"{path.name}: row {line_number} needs name and other")
            if action == "merge":
                merges.append((name, other, note))
            elif action == "separate":
                separations.add(frozenset((name, other)))
            elif action == "canonical":
                canonical[name] = other
            else:
                raise ValueError(f"{path.name}: row {line_number} has unknown action {action!r}")
    return Overrides(merges, separations, canonical)


def psql_args(*, interactive: bool = False) -> list[str]:
    sys.path.insert(0, str(ROOT / "scripts"))
    from import_match_archive import psql_args as archive_psql_args

    return archive_psql_args(interactive=interactive)


def load_records() -> dict[str, NameRecord]:
    query = """
        SELECT COALESCE(json_agg(row_to_json(t))::text, '[]') FROM (
            SELECT team, source_name, competition_code, season_start_year, count(*) AS matches
            FROM (
                SELECT home_team AS team, source_name, competition_code, season_start_year
                FROM football.matches
                UNION ALL
                SELECT away_team, source_name, competition_code, season_start_year
                FROM football.matches
            ) AS appearances
            GROUP BY 1, 2, 3, 4
        ) AS t
    """
    result = subprocess.run(
        [*psql_args(), "-Atc", query], check=True, capture_output=True, text=True
    )
    records: dict[str, NameRecord] = {}
    for row in json.loads(result.stdout):
        record = records.setdefault(row["team"], NameRecord(row["team"]))
        record.matches += row["matches"]
        record.sources.add(row["source_name"])
        record.competitions.add(row["competition_code"])
        record.appearances.add((row["source_name"], row["competition_code"], row["season_start_year"]))
        record.last_season = max(record.last_season, row["season_start_year"])
    return records


def write_report(path: Path, resolution: Resolution, records: dict[str, NameRecord]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["canonical", "alias", "matches", "sources", "country"])
        for cluster in resolution.clusters:
            for name in cluster:
                record = records[name]
                writer.writerow([
                    resolution.canonical[name], name, record.matches,
                    ";".join(sorted(record.sources)), record.country or "",
                ])
    decisions_path = path.with_name(path.stem + "-decisions.csv")
    with decisions_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=["rule", "status", "name", "other", "detail"])
        writer.writeheader()
        writer.writerows(resolution.decisions)


def sql_text(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def apply_sql(resolution: Resolution) -> str:
    """One transaction that rewrites names, merges team rows and stores aliases."""
    pairs = ",\n".join(
        f"({sql_text(alias)}, {sql_text(canonical)})"
        for alias, canonical in sorted(resolution.canonical.items())
    )
    return f"""
BEGIN;
CREATE TEMP TABLE alias_map (alias text PRIMARY KEY, canonical text NOT NULL) ON COMMIT DROP;
INSERT INTO alias_map VALUES
{pairs};

-- The trigger would also do this, but update explicitly and only where needed.
UPDATE football.matches AS m
SET home_team = coalesce(h.canonical, m.home_team),
    away_team = coalesce(a.canonical, m.away_team),
    updated_at = now()
FROM football.matches AS src
LEFT JOIN alias_map AS h ON h.alias = src.home_team AND h.canonical <> h.alias
LEFT JOIN alias_map AS a ON a.alias = src.away_team AND a.canonical <> a.alias
WHERE m.match_id = src.match_id AND (h.alias IS NOT NULL OR a.alias IS NOT NULL);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM football.matches WHERE home_team = away_team) THEN
        RAISE EXCEPTION 'Merge would make a team play itself';
    END IF;
    IF EXISTS (
        SELECT 1 FROM football.matches
        WHERE competition_code IN ('E0', 'SP1', 'I1', 'F1', 'P1')
        GROUP BY competition_code, season_start_year, home_team, away_team
        HAVING count(*) > 1
    ) THEN
        RAISE EXCEPTION 'Merge would duplicate a league fixture';
    END IF;
END $$;

-- One team row per club: keep a row that has a logo (prefer the canonical
-- name's own row), then give it the canonical name.
CREATE TEMP TABLE team_merge ON COMMIT DROP AS
SELECT t.team_id, t.team_name, m.canonical,
       first_value(t.team_id) OVER (
           PARTITION BY m.canonical
           ORDER BY (t.logo_image IS NULL), (t.team_name <> m.canonical), t.team_id
       ) AS keep_id
FROM football.teams AS t
JOIN alias_map AS m ON m.alias = t.team_name;

CREATE TEMP TABLE alias_rows ON COMMIT DROP AS
SELECT m.alias, tm.keep_id AS team_id
FROM alias_map AS m
JOIN (SELECT DISTINCT canonical, keep_id FROM team_merge) AS tm USING (canonical);

DELETE FROM football.team_aliases WHERE alias IN (SELECT alias FROM alias_map);
DELETE FROM football.teams WHERE team_id IN (
    SELECT team_id FROM team_merge WHERE team_id <> keep_id
);
UPDATE football.teams AS t
SET team_name = tm.canonical, updated_at = now()
FROM (SELECT DISTINCT keep_id, canonical FROM team_merge) AS tm
WHERE t.team_id = tm.keep_id AND t.team_name <> tm.canonical;

-- Clubs whose names were never seeded into football.teams.
INSERT INTO football.teams (team_name)
SELECT DISTINCT canonical FROM alias_map
ON CONFLICT (team_name) DO NOTHING;
INSERT INTO alias_rows (alias, team_id)
SELECT m.alias, t.team_id
FROM alias_map AS m JOIN football.teams AS t ON t.team_name = m.canonical
WHERE m.alias NOT IN (SELECT alias FROM alias_rows);

INSERT INTO football.team_aliases (alias, team_id)
SELECT alias, team_id FROM alias_rows;
COMMIT;
"""


def backup(backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    path = backup_dir / f"football-before-team-aliases-{datetime.now():%Y%m%d-%H%M%S}.dump"
    args = psql_args()
    container = args[args.index("exec") + 1]
    user = args[args.index("-U") + 1]
    database = args[args.index("-d") + 1]
    with path.open("wb") as file:
        subprocess.run(
            ["docker", "exec", container, "pg_dump", "-U", user, "-d", database,
             "-Fc", "-n", "football"],
            stdout=file, check=True,
        )
    if path.stat().st_size == 0:
        raise RuntimeError(f"Backup is empty: {path}")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="back up the database, then merge names")
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT, help=f"CSV report path (default: {DEFAULT_REPORT})")
    parser.add_argument("--backup-dir", type=Path, default=DEFAULT_BACKUP_DIR, help=f"pg_dump directory (default: {DEFAULT_BACKUP_DIR})")
    args = parser.parse_args()

    with SCHEMA_FILE.open("rb") as schema:
        subprocess.run(psql_args(interactive=True), stdin=schema, check=True, capture_output=True)
    records = load_records()
    resolution = resolve(records, read_overrides(OVERRIDES_FILE))
    write_report(args.report, resolution, records)

    merged = [c for c in resolution.clusters if len(c) > 1]
    renamed = sum(1 for alias, canonical in resolution.canonical.items() if alias != canonical)
    blocked = sum(1 for d in resolution.decisions if d["status"] == "blocked")
    ambiguous = sum(1 for d in resolution.decisions if d["status"] == "ambiguous")
    print(f"{len(records)} names -> {len(resolution.clusters)} clubs "
          f"({len(merged)} clubs had several names; {renamed} names will change).")
    print(f"{blocked} automatic merges blocked by safety rules; {ambiguous} ambiguous names left alone.")
    print(f"Report: {args.report}")

    if not args.apply:
        print("Dry run only; rerun with --apply to change the database.")
        return 0
    path = backup(args.backup_dir)
    print(f"Backup written: {path}")
    subprocess.run(psql_args(interactive=True), input=apply_sql(resolution).encode("utf-8"), check=True)
    print("Team names merged.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Team alias resolution failed: {error}", file=sys.stderr)
        raise SystemExit(1)
