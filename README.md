# Football-O-Metry Java apps

The app is split into a JavaScript frontend and a Spring Boot backend:

- `backend/` is a Spring Boot API on port `8080`.
- `frontend/` is a React app built with Vite on port `8081`; it proxies `/api` requests to the backend while developing.
- The backend reads match scores, competitions, league tables and team logos
  from the local PostgreSQL database in the `football-db` Docker container.

Run the backend from the repository root. It connects to
`jdbc:postgresql://localhost:5433/football` as `football`; supply the password
through `FOOTBALL_DB_PASSWORD` (override the URL or user with `FOOTBALL_DB_URL`
and `FOOTBALL_DB_USER`):

```sh
export FOOTBALL_DB_PASSWORD="$(docker inspect football-db \
  --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^POSTGRES_PASSWORD=//p')"
mvn -pl backend spring-boot:run
```

Run the frontend in another terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open the UI at `http://localhost:8081`. The backend health endpoint is
`http://localhost:8080/api/health`. To run against a backend on another port,
start Vite with `BACKEND_URL=http://localhost:8090 FRONTEND_PORT=8082 npm run dev`.

### API

| Endpoint | Purpose |
| --- | --- |
| `GET /api/competitions` | Competitions with their seasons and match counts |
| `GET /api/matches?competition=&season=&team=&teamId=&status=&page=&size=` | Paged scores, newest first (fixtures soonest first); `size` ≤ 100 |
| `GET /api/matches/{id}` | One match with half-time, penalties, team stats and source |
| `GET /api/standings?competition=&season=` | League table computed from finished league-phase matches |
| `GET /api/teams/{id}/logo` | Stored team logo image |
| `GET /api/clubs?season=` | Clubs in a season (latest by default) with competitions and squad size |
| `GET /api/clubs/{id}` | Club header: competitions, games played and to play, Wikipedia link |
| `GET /api/clubs/{id}/players` | The club's players, including loans in and out |
| `GET /api/players?q=&teamId=&position=&onLoan=&status=&page=&size=` | Player search by name or club (accent-insensitive); `size` ≤ 100 |
| `GET /api/players/{id}` | One player |
| `GET /api/players/{id}/photo` | Stored player photo |
| `GET /api/players/{id}/career` | Club career, oldest first; clubs without a page have a null id |
| `GET /api/clubs/{id}/former?page=&size=` | Former players of the club, most recent first |

Build and verify the backend with:

```sh
mvn -pl backend verify
```

Build the frontend with:

```sh
cd frontend
npm run build
```

The frontend decision and the explicit choice to stop using Vaadin are recorded
in [ADR 0001](docs/adr/0001-react-vite-frontend.md).

## Team table and logo images

With the `football-db` container running, seed `football.teams` with every
distinct home and away team name in `football.matches`:

```sh
python3 scripts/import_team_logos.py
```

Download unambiguous team-logo matches from Wikimedia Commons and import them
into the database:

```sh
python3 scripts/download_team_logos.py
```

By default, images and a provenance manifest are saved under
`/Volumes/PortableSSD/football-data/team-logos`. Use `--team "Arsenal"` to try
one team first, or `--output-dir /path/to/team-logos` to choose another folder.
The downloader skips ambiguous matches and files without a recognized open
license; inspect `download-report.csv` for skipped and failed teams. Only
Public Domain, CC0, CC BY, and CC BY-SA files are accepted.

For teams still missing logos, optionally broaden matching to partial name
tokens and historical variants while keeping football-context and open-license
checks:

```sh
python3 scripts/download_team_logos.py --lenient
```

If a team still has no match, `--very-lenient` permits a partial distinctive
name-token match and selects the top search result. It still requires a
football-context image with an accepted open license:

```sh
python3 scripts/download_team_logos.py --very-lenient
```

To store images you already have locally, provide a directory and a CSV
manifest with `team_name`, `file_name`, `source_url`, and `license` columns.
`attribution` is optional:

```sh
python3 scripts/import_team_logos.py \
  --logo-dir /path/to/team-logos \
  --manifest /path/to/team-logos.csv
```

The script accepts PNG, JPEG, WebP, and SVG files up to 5 MiB. Image bytes are
stored in `football.teams.logo_image` as PostgreSQL `bytea`; source, license,
and attribution metadata are retained when supplied.

On macOS, open the Tkinter review table for all teams with:

```sh
python3.14 scripts/review_team_logos.py
```

The table shows each stored logo, its license and attribution, and highlights
teams that still have no image. Select a row to open its Wikimedia source page.

## One name per club

The match sources spell clubs differently ("Man City", "Manchester City FC",
"Manchester City FC (ENG)", "Manchester City"). `scripts/resolve_team_aliases.py`
groups those spellings deterministically and stores one canonical name per club
(the official long name, e.g. "Manchester City FC"):

```sh
python3 scripts/resolve_team_aliases.py          # dry run; writes scripts/output/team-alias-report*.csv
python3 scripts/resolve_team_aliases.py --apply  # pg_dump backup to the SSD, then merge
```

Names are merged when their normalised forms match (accents, FC/CF/SC-style
legal words, years and country codes removed; abbreviations such as
"Man"/"Nott'm" and translations such as "München"/"Munich" unified), or when
one name is contained in exactly one other club's name ("Leeds" → "Leeds United
FC"). Automatic merges are refused when the clubs are from different countries,
appeared in the same competition and season in the same source, or would join
two distinct football-data.co.uk names. Cases no rule can decide are recorded
in `db/team_alias_overrides.csv` (`merge`, `separate` or `canonical` rows).

Every former spelling is kept in `football.team_aliases`. A trigger on
`football.matches` (see `db/003_team_aliases.sql`) rewrites known aliases to the
canonical name on insert or update, so re-running the importers does not split
clubs again. If an import introduces a brand-new spelling, run the resolver
again. Team search in the app also matches former spellings.

## Match statistics

`football.match_team_stats` (see `db/004_match_team_stats.sql`) holds one row
per match, side and source: shots, shots on target, corners, fouls, offsides,
yellow and red cards, plus provenance (`source_name`, `source_url`,
`source_license`). The view `football.match_team_stats_preferred` picks one
source per match (lowest `source_priority`), and the app reads from it.

- **football-data.co.uk** (priority 10): copied automatically by a trigger from
  `football.matches.home_stats`/`away_stats` whenever the importers write them.
- **StatsBomb open data** (priority 20): `python3 scripts/import_statsbomb_stats.py`
  counts statistics from StatsBomb event files for matches that have none.
  Raw files are cached on the SSD and never committed: the StatsBomb Public
  Data User Agreement allows research use but forbids redistribution and
  commercial use, and published analysis must credit StatsBomb with its logo.
  Remove these rows with `DELETE FROM football.match_team_stats WHERE source_name = 'StatsBomb'`.

Coverage is limited by what sources publish: domestic statistics start in
2000/01 (Premier League), 2005/06 (La Liga, Serie A, Ligue 1) and 2017/18
(Primeira Liga); the Champions League only has StatsBomb's finals.

## Players and squads

`scripts/import_players.py` loads the current squads of every club in the
latest season into `football.players` (schema: `db/005_players.sql`):

- **Squads and loans** come from each club's English Wikipedia article, the
  "Fs player" rows in its squad section (CC BY-SA 4.0). Each club is matched
  to its article through Wikidata and saved in `football.team_sources`; fix
  wrong matches in `db/team_wikipedia_overrides.csv`.
- **A loan is one row:** `current_team` is the club the player plays for
  now, `loan_from_team` the club that owns him, plus `loan_until`. When both
  clubs list the player, the page of the club he plays for wins. Clubs outside
  the database are kept by name with a NULL id.
- **Dates of birth and photos** come from Wikidata and Wikimedia Commons. Each
  photo is stored with its licence and author, which the app shows.

Wikimedia throttles scripts that give no contact details, so pass one:

```bash
python3 scripts/import_players.py --dry-run --no-photos --contact <your URL or email>
python3 scripts/import_players.py --contact <your URL or email>
```

The dry run writes `scripts/output/player-import-*.csv` for review. Responses
and photos are cached under `/Volumes/PortableSSD/football-data/players`, so a
rerun only fetches what changed.

### Former players and careers

`scripts/import_player_careers.py` adds everyone with an English Wikipedia
article who played for a current club from 1996 on (`squad = 'former'`), and
every player's club career from Wikidata into `football.player_career`
(schema: `db/006_player_careers.sql`). National teams are left out; clubs link
to the app only when they are in `football.teams`.

```bash
python3 scripts/import_player_careers.py --contact <your URL or email>
```

See `docs/adr/0002-data-sources-and-scraping.md` for the sources and the rules
every import follows.

