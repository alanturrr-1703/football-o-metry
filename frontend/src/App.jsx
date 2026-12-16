import { useCallback, useEffect, useMemo, useState } from "react";
import FeaturedMatch from "./components/FeaturedMatch.jsx";
import MatchDetail from "./components/MatchDetail.jsx";
import Scenery from "./components/Scenery.jsx";
import MatchList from "./components/MatchList.jsx";
import Standings from "./components/Standings.jsx";
import { useApi } from "./useApi.js";
import { numberFormat } from "./format.js";

const PAGE_SIZE = 50;
const STATUS_OPTIONS = [
  ["", "All"],
  ["finished", "Results"],
  ["scheduled", "Fixtures"],
];

function readUrlState() {
  const params = new URLSearchParams(window.location.search);
  return {
    view: params.get("view") === "standings" ? "standings" : "matches",
    competition: params.get("competition") ?? "",
    season: params.get("season") ?? "",
    team: params.get("team") ?? "",
    status: params.get("status") ?? "",
    page: Math.max(0, Number.parseInt(params.get("page") ?? "0", 10) || 0),
    match: Number.parseInt(params.get("match") ?? "", 10) || null,
  };
}

function writeUrlState(state, match) {
  const params = new URLSearchParams();
  if (match) params.set("match", match);
  for (const [key, value] of Object.entries(state)) {
    if (value && !(key === "view" && value === "matches")) params.set(key, value);
  }
  const query = params.toString();
  window.history.replaceState(null, "", query ? `?${query}` : window.location.pathname);
}

export default function App() {
  const [{ match: initialMatch, ...initialFilters }] = useState(readUrlState);
  const [filters, setFilters] = useState(initialFilters);
  const [teamInput, setTeamInput] = useState(filters.team);
  const [selectedMatch, setSelectedMatch] = useState(initialMatch);
  const { view, competition, season, team, status, page } = filters;

  const update = useCallback((changes) => {
    setFilters((previous) => ({ ...previous, page: 0, ...changes }));
  }, []);

  useEffect(() => writeUrlState(filters, selectedMatch), [filters, selectedMatch]);

  // Debounce typing in the team search box.
  useEffect(() => {
    const timer = setTimeout(() => {
      if (teamInput.trim() !== team) update({ team: teamInput.trim() });
    }, 300);
    return () => clearTimeout(timer);
  }, [teamInput, team, update]);

  const competitions = useApi("/api/competitions");
  const competitionList = useMemo(() => competitions.data ?? [], [competitions.data]);
  const selectedCompetition = competitionList.find((item) => item.code === competition);
  const seasons = selectedCompetition?.seasons ?? [];

  // The league table needs one competition and season; default sensibly.
  useEffect(() => {
    if (view !== "standings" || !competitionList.length) return;
    const chosen = selectedCompetition
      ?? competitionList.find((item) => item.code === "E0")
      ?? competitionList[0];
    const seasonValid = chosen.seasons.some((item) => item.season === season);
    if (chosen.code !== competition || !seasonValid) {
      update({ competition: chosen.code, season: seasonValid ? season : chosen.seasons[0].season });
    }
  }, [view, competitionList, selectedCompetition, competition, season, update]);

  const matches = useApi(view === "matches" ? "/api/matches" : null, {
    competition,
    season,
    team,
    status,
    page,
    size: PAGE_SIZE,
  });
  const standings = useApi(
    view === "standings" && competition && season ? "/api/standings" : null,
    { competition, season },
  );

  const showTeam = useCallback(
    (name) => {
      setSelectedMatch(null);
      setTeamInput(name);
      update({ view: "matches", team: name, status: "" });
    },
    [update],
  );
  const closeDetail = useCallback(() => setSelectedMatch(null), []);

  const total = matches.data?.total ?? 0;
  const firstShown = total ? page * PAGE_SIZE + 1 : 0;
  const lastShown = Math.min(total, (page + 1) * PAGE_SIZE);
  const lastPage = Math.max(0, Math.ceil(total / PAGE_SIZE) - 1);

  return (
    <div className="app">
      <Scenery />
      <header className="masthead">
        <p className="masthead__est"><span>Est. 1996</span></p>
        <h1 className="wordmark">Football<span className="wordmark__amp">·o·</span>Metry</h1>
        <p className="masthead__tagline">Every score, kept properly</p>
        <nav className="tabs" aria-label="View">
          {[
            ["matches", "Scores"],
            ["standings", "Tables"],
          ].map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={view === value ? "is-active" : ""}
              aria-pressed={view === value}
              onClick={() => update({ view: value })}
            >
              {label}
            </button>
          ))}
        </nav>
      </header>

      <section className="filters" aria-label="Filters">
        <label>
          <span>Competition</span>
          <select
            value={competition}
            onChange={(event) => update({ competition: event.target.value, season: "" })}
          >
            {view === "matches" && <option value="">All competitions</option>}
            {competitionList.map((item) => (
              <option key={item.code} value={item.code}>{item.name}</option>
            ))}
          </select>
        </label>
        <label>
          <span>Season</span>
          <select
            value={season}
            disabled={!selectedCompetition}
            onChange={(event) => update({ season: event.target.value })}
          >
            {view === "matches" && <option value="">All seasons</option>}
            {seasons.map((item) => (
              <option key={item.season} value={item.season}>{item.season}</option>
            ))}
          </select>
        </label>
        {view === "matches" && (
          <>
            <label className="filters__search">
              <span>Team</span>
              <input
                type="search"
                placeholder="Search a team…"
                value={teamInput}
                maxLength={100}
                onChange={(event) => setTeamInput(event.target.value)}
              />
            </label>
            <div className="segmented" role="group" aria-label="Match status">
              {STATUS_OPTIONS.map(([value, label]) => (
                <button
                  key={value || "all"}
                  type="button"
                  className={status === value ? "is-active" : ""}
                  aria-pressed={status === value}
                  onClick={() => update({ status: value })}
                >
                  {label}
                </button>
              ))}
            </div>
          </>
        )}
      </section>

      {competitions.error && <p className="error banner">Could not load competitions: {competitions.error}</p>}

      <main className="content">
        {view === "matches" && (
          <>
            <div className="summary">
              <span>
                {matches.loading && !matches.data
                  ? "Loading matches…"
                  : `${numberFormat.format(firstShown)}–${numberFormat.format(lastShown)} of ${numberFormat.format(total)} matches`}
              </span>
              {matches.loading && matches.data && <span className="muted">Updating…</span>}
            </div>
            {matches.error && <p className="error banner">{matches.error}</p>}
            {matches.data && matches.data.items.length === 0 && (
              <p className="empty">No matches found for these filters.</p>
            )}
            {matches.data && page === 0 && matches.data.items[0] && (
              <FeaturedMatch match={matches.data.items[0]} onSelect={setSelectedMatch} />
            )}
            {matches.data && (
              <div className={matches.loading ? "is-stale" : ""}>
                <MatchList
                  matches={matches.data.items}
                  showCompetition={!competition}
                  onSelect={setSelectedMatch}
                />
              </div>
            )}
            {total > PAGE_SIZE && (
              <nav className="pager" aria-label="Pages">
                <button type="button" disabled={page === 0} onClick={() => update({ page: 0 })}>« First</button>
                <button type="button" disabled={page === 0} onClick={() => update({ page: page - 1 })}>‹ Previous</button>
                <span>Page {numberFormat.format(page + 1)} of {numberFormat.format(lastPage + 1)}</span>
                <button type="button" disabled={page >= lastPage} onClick={() => update({ page: page + 1 })}>Next ›</button>
                <button type="button" disabled={page >= lastPage} onClick={() => update({ page: lastPage })}>Last »</button>
              </nav>
            )}
          </>
        )}

        {view === "standings" && (
          <>
            {standings.loading && <p className="muted">Loading table…</p>}
            {standings.error && <p className="error banner">{standings.error}</p>}
            {standings.data && standings.data.length === 0 && (
              <p className="empty">
                No table for this season — it has only knockout matches, or none have been played yet.
              </p>
            )}
            {standings.data && standings.data.length > 0 && (
              <>
                <Standings
                  phases={standings.data}
                  competitionName={selectedCompetition?.name ?? competition}
                  season={season}
                  onTeam={(name) => showTeam(name)}
                />
                <p className="footnote">
                  Calculated from finished matches: 3 points for a win, 1 for a draw, ordered by points,
                  goal difference, then goals scored. Official tie-breakers (such as head-to-head) and
                  points deductions are not applied. Groups without a letter in the source are rebuilt
                  from who played whom and numbered in order of their first match.
                </p>
              </>
            )}
          </>
        )}
      </main>

      <footer className="pitchside">
        <p>
          Scores from football-data.co.uk, OpenFootball and Wikipedia · Selected statistics from StatsBomb open data
        </p>
      </footer>

      {selectedMatch !== null && (
        <MatchDetail matchId={selectedMatch} onClose={closeDetail} onTeam={showTeam} />
      )}
    </div>
  );
}
