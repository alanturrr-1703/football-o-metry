import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import ClubPage from "./components/ClubPage.jsx";
import ClubsDirectory from "./components/ClubsDirectory.jsx";
import FeaturedMatch from "./components/FeaturedMatch.jsx";
import Home from "./components/Home.jsx";
import MatchDetail from "./components/MatchDetail.jsx";
import Scenery from "./components/Scenery.jsx";
import MatchList from "./components/MatchList.jsx";
import PlayerPage from "./components/PlayerPage.jsx";
import PlayersDirectory from "./components/PlayersDirectory.jsx";
import Standings from "./components/Standings.jsx";
import StadiumsDirectory from "./components/StadiumsDirectory.jsx";
import { useApi } from "./useApi.js";
import { numberFormat } from "./format.js";

const StadiumPage = lazy(() => import("./components/Bernabeu.jsx"));

const PAGE_SIZE = 50;
const STATUS_OPTIONS = [
  ["", "All"],
  ["finished", "Played"],
  ["scheduled", "Scheduled"],
];

function readUrlState() {
  const params = new URLSearchParams(window.location.search);
  // Older links used view=bernabeu; it now lives under Stadiums.
  const legacy = params.get("view") === "bernabeu";
  return {
    view: legacy ? "stadiums" : ["matches", "standings", "clubs", "players", "stadiums"].includes(params.get("view")) ? params.get("view") : "home",
    stadium: legacy ? "bernabeu" : /^[a-z0-9-]{1,40}$/.test(params.get("stadium") ?? "") ? params.get("stadium") : null,
    stab: ["squad", "matches", "seasons", "alltime", "touch"].includes(params.get("stab")) ? params.get("stab") : legacy && params.get("sb") ? "touch" : "squad",
    q: params.get("q") ?? "",
    pos: ["GK", "DF", "MF", "FW"].includes(params.get("pos")) ? params.get("pos") : "",
    pclub: Number.parseInt(params.get("pclub") ?? "", 10) || null,
    ppage: Math.max(0, Number.parseInt(params.get("ppage") ?? "0", 10) || 0),
    pgroup: ["all", "loan", "former"].includes(params.get("pgroup")) ? params.get("pgroup") : "current",
    player: Number.parseInt(params.get("player") ?? "", 10) || null,
    club: Number.parseInt(params.get("club") ?? "", 10) || null,
    tab: ["fixtures", "table", "squad", "former"].includes(params.get("tab")) ? params.get("tab") : "fixtures",
    competition: params.get("competition") ?? "",
    season: params.get("season") ?? "",
    team: params.get("team") ?? "",
    status: params.get("status") ?? "",
    page: Math.max(0, Number.parseInt(params.get("page") ?? "0", 10) || 0),
    match: Number.parseInt(params.get("match") ?? "", 10) || null,
    sb: Number.parseInt(params.get("sb") ?? "", 10) || null,
    sbseason: /^\d{4}(\/\d{4})?$/.test(params.get("sbseason") ?? "") ? params.get("sbseason") : "",
    sbmatch: Number.parseInt(params.get("sbmatch") ?? "", 10) || null,
    sseason: /^\d{4}\/\d{2}$/.test(params.get("sseason") ?? "") ? params.get("sseason") : "",
  };
}

function writeUrlState(state, match) {
  const params = new URLSearchParams();
  if (match) params.set("match", match);
  for (const [key, value] of Object.entries(state)) {
    if (!value || (key === "view" && value === "home")) continue;
    if (["competition", "season", "team", "status", "page"].includes(key)
        && state.view !== "matches" && state.view !== "standings") continue;
    if ((key === "club" || key === "tab") && state.view !== "clubs") continue;
    if (["q", "pos", "pclub", "ppage", "player", "pgroup"].includes(key) && state.view !== "players") continue;
    if (key === "pgroup" && value === "current") continue;
    if (["stadium", "stab", "sb", "sbseason", "sbmatch", "sseason"].includes(key) && (state.view !== "stadiums" || !state.stadium)) continue;
    if (key === "stab" && value === "squad") continue;
    if (["sb", "sbseason", "sbmatch"].includes(key) && state.stab !== "touch") continue;
    if (key === "sseason" && !["squad", "matches"].includes(state.stab)) continue;
    if (key === "tab" && (!state.club || value === "fixtures")) continue;
    params.set(key, value);
  }
  const query = params.toString();
  window.history.replaceState(null, "", query ? `?${query}` : window.location.pathname);
}

export default function App() {
  const [{ match: initialMatch, ...initialFilters }] = useState(readUrlState);
  const [filters, setFilters] = useState(initialFilters);
  const [teamInput, setTeamInput] = useState(filters.team);
  const [selectedMatch, setSelectedMatch] = useState(initialMatch);
  const { view, competition, season, team, status, page, club, tab, player } = filters;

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
  const coverage = useMemo(() => {
    const all = competitionList.flatMap((item) => item.seasons);
    if (!all.length) return null;
    const years = all.map((item) => item.startYear);
    return {
      matches: all.reduce((sum, item) => sum + item.matchCount, 0),
      competitions: competitionList.length,
      first: Math.min(...years),
      last: Math.max(...years),
    };
  }, [competitionList]);

  const searchBox = useRef(null);
  useEffect(() => {
    const onKey = (event) => {
      const typing = /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement?.tagName ?? "");
      if (event.key === "/" && !typing && !event.metaKey && !event.ctrlKey) {
        event.preventDefault();
        searchBox.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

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
  const openClub = useCallback((id, section) => {
    setSelectedMatch(null);
    setFilters((previous) => ({
      ...previous,
      view: "clubs",
      club: id,
      tab: section ?? (previous.club === id ? previous.tab : "fixtures"),
    }));
    window.scrollTo({ top: 0 });
  }, []);
  const openPlayer = useCallback((id) => {
    setSelectedMatch(null);
    setFilters((previous) => ({ ...previous, view: "players", player: id }));
    window.scrollTo({ top: 0 });
  }, []);
  const updatePlayerFilters = useCallback((changes) => {
    setFilters((previous) => ({ ...previous, ...changes }));
  }, []);
  const clubs = useApi(view === "clubs" && !club ? "/api/clubs" : null);

  const total = matches.data?.total ?? 0;
  const firstShown = total ? page * PAGE_SIZE + 1 : 0;
  const lastShown = Math.min(total, (page + 1) * PAGE_SIZE);
  const lastPage = Math.max(0, Math.ceil(total / PAGE_SIZE) - 1);

  return (
    <div className="app">
      <Scenery />
      <header className="masthead">
        <div className="masthead__brand">
          <h1 className="wordmark">
            <button type="button" className="wordmark__home" onClick={() => update({ view: "home", club: null, player: null })}>
              Football<span className="wordmark__amp">·o·</span>Metry
            </button>
          </h1>
          <p className="masthead__tagline">Match records and team statistics, European top flight</p>
        </div>
        <nav className="tabs" aria-label="View">
          {[
            ["home", "Home"],
            ["matches", "Matches"],
            ["standings", "Standings"],
            ["clubs", "Clubs"],
            ["players", "Players"],
            ["stadiums", "Stadiums"],
          ].map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={view === value ? "is-active" : ""}
              aria-pressed={view === value}
              onClick={() => update({ view: value, club: null, player: null, stadium: null })}
            >
              {label}
            </button>
          ))}
        </nav>
      </header>

      {(view === "matches" || view === "standings") && (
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
              <span>Club</span>
              <input
                ref={searchBox}
                type="search"
                placeholder="Name or alias, e.g. Man City"
                value={teamInput}
                maxLength={100}
                onChange={(event) => setTeamInput(event.target.value)}
              />
              <kbd className="filters__kbd" aria-hidden="true">/</kbd>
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
      )}

      {competitions.error && <p className="error banner">Could not load competitions: {competitions.error}</p>}

      <main className="content">
        {view === "home" && (
          <Home coverage={coverage} competitions={competitionList} onOpen={(value) => update({ view: value, club: null, player: null, stadium: null })} />
        )}
        {view === "matches" && (
          <>
            <div className="summary">
              <span>
                {matches.loading && !matches.data
                  ? "Querying…"
                  : `${numberFormat.format(firstShown)}–${numberFormat.format(lastShown)} of ${numberFormat.format(total)}`}
              </span>
              {matches.loading && matches.data && <span className="muted">Refreshing…</span>}
            </div>
            {matches.error && <p className="error banner">{matches.error}</p>}
            {matches.data && matches.data.items.length === 0 && (
              <p className="empty">No matches for this filter combination.</p>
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
            {standings.loading && <p className="muted">Computing standings…</p>}
            {standings.error && <p className="error banner">{standings.error}</p>}
            {standings.data && standings.data.length === 0 && (
              <p className="empty">
                No standings for this season: knockout-only format, or no matches played yet.
              </p>
            )}
            {standings.data && standings.data.length > 0 && (
              <>
                <Standings
                  phases={standings.data}
                  competitionName={selectedCompetition?.name ?? competition}
                  season={season}
                  onTeam={(name, id) => (id ? openClub(id) : showTeam(name))}
                />
                <dl className="method">
                  <div><dt>Method</dt><dd>Computed from played matches. 3 / 1 / 0 points; ranked by points, goal difference, goals for.</dd></div>
                  <div><dt>Not applied</dt><dd>Head-to-head and other official tie-breakers; points deductions.</dd></div>
                  <div><dt>Groups</dt><dd>Where the source omits group letters, groups are rebuilt from the fixture graph and numbered by first match date.</dd></div>
                </dl>
              </>
            )}
          </>
        )}
        {view === "clubs" && !club && (
          <>
            {clubs.loading && <p className="muted">Loading clubs…</p>}
            {clubs.error && <p className="error banner">{clubs.error}</p>}
            {clubs.data && (
              <ClubsDirectory clubs={clubs.data} competitions={competitionList} onOpen={openClub} />
            )}
          </>
        )}
        {view === "clubs" && club && (
          <ClubPage
            key={club}
            clubId={club}
            tab={tab}
            onTab={(value) => setFilters((previous) => ({ ...previous, tab: value }))}
            onClub={openClub}
            onPlayer={openPlayer}
            onSelect={setSelectedMatch}
            onBack={() => setFilters((previous) => ({ ...previous, club: null }))}
          />
        )}
        {view === "players" && !player && (
          <PlayersDirectory
            filters={filters}
            onFilters={updatePlayerFilters}
            onPlayer={openPlayer}
            onClub={openClub}
            searchRef={searchBox}
          />
        )}
        {view === "stadiums" && !filters.stadium && (
          <StadiumsDirectory onOpen={(slug) => setFilters((previous) => ({ ...previous, stadium: slug, stab: "squad" }))} />
        )}
        {view === "stadiums" && filters.stadium && (
          <Suspense fallback={<p className="muted">Loading the stadium…</p>}>
            <StadiumPage
              key={filters.stadium}
              slug={filters.stadium}
              state={filters}
              onState={(changes) => setFilters((previous) => ({ ...previous, ...changes }))}
              onPlayer={openPlayer}
              onClub={openClub}
              onSelectMatch={setSelectedMatch}
              onBack={() => setFilters((previous) => ({ ...previous, stadium: null }))}
            />
          </Suspense>
        )}
        {view === "players" && player && (
          <PlayerPage
            key={player}
            playerId={player}
            onPlayer={openPlayer}
            onClub={openClub}
            onSelectMatch={setSelectedMatch}
            onBack={() => setFilters((previous) => ({ ...previous, player: null }))}
            onBernabeu={(sb) => {
              setFilters((previous) => ({ ...previous, view: "stadiums", stadium: "bernabeu", stab: "touch", sb, sbseason: "", sbmatch: null }));
              window.scrollTo({ top: 0 });
            }}
          />
        )}
      </main>

      <footer className="pitchside">
        <p>
          Data: football-data.co.uk · OpenFootball (CC0) · Wikipedia (CC BY-SA) · StatsBomb Open Data.
          Standings are computed, not official.
        </p>
        <p className="pitchside__hint">Press <kbd>/</kbd> to search · <kbd>Esc</kbd> closes a match</p>
      </footer>

      {selectedMatch !== null && (
        <MatchDetail matchId={selectedMatch} onClose={closeDetail} onTeam={(name, id) => (id ? openClub(id) : showTeam(name))} />
      )}
    </div>
  );
}
