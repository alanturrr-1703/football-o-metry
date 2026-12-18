# ADR 0002: Data sources and how we collect them

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

Football-O-Metry is built from data we do not own: match results, match
statistics, club crests, squads, loans, player photos and career histories.
Collecting it raises three questions every time a new dataset is added:

1. **Are we allowed to use it?** Many football sites forbid automated access
   or reuse, and some "free" datasets have no licence at all.
2. **How do we fetch it without abusing the provider?** Wikimedia, for
   example, throttles clients that are fast or anonymous.
3. **How do we keep the result trustworthy and repeatable?** Sources disagree
   on team names, miss values, and change over time.

This ADR records the sources we use, the ones we decided against, and the
techniques every import script follows.

## Decision

### Only openly licensed or explicitly permitted sources

| Data | Source | Licence / terms | Script |
|---|---|---|---|
| Domestic results and match stats (E0, SP1, I1, F1, P1) | football-data.co.uk CSV files | Free to use, credit the site | `import_match_archive.py` |
| Champions League results | OpenFootball (`football.json`) | CC0 | `import_match_archive.py` |
| Champions League results (gaps) | English Wikipedia season articles | CC BY-SA 4.0 | `import_match_archive.py` |
| Extra match statistics | StatsBomb Open Data | StatsBomb Public Data User Agreement: research use, credit StatsBomb, no redistribution | `import_statsbomb_stats.py` |
| Club crests | Wikimedia Commons (and footylogos.com, terms not yet reviewed) | Per-file licence, stored with each logo | `download_team_logos.py`, `import_team_logos.py` |
| Current squads and loans | English Wikipedia club articles ("Fs player" rows) | CC BY-SA 4.0 | `import_players.py` |
| Club ↔ article matching, dates of birth, careers | Wikidata | CC0 | `import_players.py`, `import_player_careers.py` |
| Player photos | Wikimedia Commons | Per-file licence (CC BY, CC BY-SA, CC0, public domain), stored with author | `import_players.py`, `import_player_careers.py` |
| Club season squads, matches and scorers (1996/97 on) | English Wikipedia club season articles | CC BY-SA 4.0 | `import_club_season.py` |
| Per-match player statistics, line-ups, events; home grounds | API-Football (api-sports.io), the user's own free key | The account's terms of service; local, personal use; not redistributed or committed | `import_api_football.py` |

We decided **against**:

- **Transfermarkt, WhoScored, Sofascore, FotMob, ESPN and similar sites.**
  Their terms forbid scraping, and their data is not licensed for reuse.
- **FBref / Sports Reference.** Their terms restrict automated collection and
  their advanced data comes from a commercial provider.
- **Kaggle datasets without a stated licence** (for example "Champions League
  Historical Match 2020–2026"). Unclear provenance and no permission to reuse.
- **Paid APIs** (Sportmonks, FootyStats). They may be added later as a deliberate,
  paid decision, not by default. API-Football is used on its **free** plan with the
  user's own key (December 2026): the key lives outside the repository, every
  response is cached so no request is repeated, and the importer stays inside the
  daily quota.
- **transfermarkt-datasets** (GitHub, labelled CC0). Considered in December 2026 for
  per-match player data and rejected: it is built by scraping Transfermarkt, whose
  terms forbid that, so the CC0 label cannot grant reuse rights.

A new source needs its licence or terms checked and written into this table
before an import is merged.

### Prefer structured APIs to HTML scraping

We read data in the most structured form the provider offers, in this order:

1. **Bulk files** (CSV, JSON dumps): football-data.co.uk, OpenFootball,
   StatsBomb on GitHub.
2. **Official APIs**:
   - MediaWiki `action=parse&prop=wikitext` for squad tables, which we parse
     as templates rather than as rendered HTML;
   - `action=query` for redirects and Wikidata ids;
   - `wbsearchentities` and `wbgetentities` for Wikidata items;
   - Commons `imageinfo` for photo URLs and licences.
3. **SPARQL** (Wikidata Query Service) when we need a graph question answered
   in bulk, such as "everyone who played for these clubs since 1996".

We do not parse rendered web pages. Wikitext templates (`Fs player`,
`sortname`, `small`, `flagicon`) are parsed with a small template-aware
splitter, and unknown layouts are reported rather than guessed.

### Be a polite client

- **Identify ourselves.** Wikimedia asks scripts to include contact details in
  the User-Agent; without them requests are heavily throttled. Scripts take
  `--contact <url or email>` at run time. Contact details are never committed
  to the repository.
- **One request at a time**, with a delay between requests (0.3–1 s).
- **Back off when asked.** On HTTP 429/5xx we wait for the server's
  `Retry-After` (or an increasing delay) and retry. API-level errors such as
  `maxlag`, `ratelimited` and `cirrussearch-too-busy-error` are retried the same
  way. Network resets and timeouts are retried too.
- **Respect query budgets.** The Wikidata Query Service limits server time per
  client (roughly 60 s per minute), so SPARQL batches are capped (150 items).
  Heavy joins should be avoided.
- **Keep URLs short.** Batched title lookups are split by encoded length as
  well as count, to avoid HTTP 414.

### Cache everything, fetch once

- Every HTTP response is stored on the external SSD
  (`/Volumes/PortableSSD/football-data/...`), keyed by a hash of the URL.
  Reruns read from the cache and only fetch what is new.
- Error responses are never cached.
- Interrupted runs resume from the cache, so long imports (thousands of
  photos) can be stopped and restarted safely.
- Raw third-party data stays on the SSD and is never committed (StatsBomb's
  agreement forbids redistribution; `scripts/output/` is git-ignored).

### Match deterministically, review, then override

- Team names are reconciled by a deterministic algorithm
  (`resolve_team_aliases.py`): normalise, then union-find with explicit guards.
  The same input always gives the same output.
- Clubs are matched to Wikipedia/Wikidata only when the item is a football
  club in the expected country.
- Every import has a `--dry-run` that writes review CSVs to `scripts/output/`
  and touches nothing.
- Wrong automatic decisions are fixed in small committed CSV files
  (`db/team_alias_overrides.csv`, `db/team_wikipedia_overrides.csv`), each row
  with a note, never by editing data by hand.
- Data from different sources is cross-checked before it is joined. For
  example, StatsBomb stats are accepted only when the score matches ours.

### Load safely, keep provenance

- Schema changes live in numbered SQL files under `db/`, applied by the
  scripts. Scripts never rely on a manually created table.
- Loads are transactional upserts on natural keys (source + source key,
  article title, Wikidata id), so reruns are idempotent.
- Destructive steps (the team-name merge) take a `pg_dump` backup first and
  roll back if a check fails.
- Every row records where it came from: source name, URL, licence and
  retrieval time. Images also store their author and checksum.
- Licences that require attribution are honoured in the UI: photo credits are
  shown on player pages and squad lists, and sources are listed in the footer
  and the match centre.

## Consequences

- Coverage is limited to what open sources provide. Examples of the gaps:
  - Champions League match statistics exist only for StatsBomb's finals.
  - About half of current players have no free photo.
  - Wikidata careers are incomplete for lesser-known players.
- Imports are slow on the first run, because of rate limits and politeness
  delays. They are fast afterwards thanks to the SSD cache. The SSD must be
  mounted to run any import.
- Wikipedia and Wikidata change daily, so a rerun may change squads and loans.
  This is intended: reruns refresh the data, and dry-run reports show the
  difference.
- CC BY-SA data (squads) carries a share-alike obligation if the data itself
  is ever published. StatsBomb data must not be redistributed at all.
- Adding a source means:
  1. check and record its licence here;
  2. fetch through the shared cached client;
  3. provide a dry run;
  4. store provenance columns.
