# Football-O-Metry Java apps

The app is split into a JavaScript frontend and a Spring Boot backend:

- `backend/` is a Spring Boot API on port `8080`.
- `frontend/` is a React app built with Vite on port `8081`; it proxies `/api` requests to the backend while developing.
- The existing PostgreSQL schema is not wired in yet, so persistence and domain APIs remain open for the LLD.

Run the backend from the repository root:

```sh
mvn -pl backend spring-boot:run
```

Run the frontend in another terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open the UI at `http://localhost:8081`. The backend health endpoint is
`http://localhost:8080/api/health`.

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
