import { Component, useCallback, useMemo, useRef, useState } from "react";
import Stadium, { VIEWS } from "./Stadium.jsx";
import { ClubLink, Portrait } from "./PlayerCard.jsx";
import { AllTimeTab, MatchesTab, SeasonPicker, SeasonsTab, SquadTab } from "./StadiumSeason.jsx";
import { useApi } from "../useApi.js";

/** Keeps the page usable when the browser cannot start WebGL. */
class StadiumBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { failed: false };
  }

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (this.state.failed) {
      return (
        <div className="bern__fallback">
          <p className="caps">3D model unavailable</p>
          <p className="muted">This browser could not start WebGL. Squad, match and season figures below are unaffected.</p>
        </div>
      );
    }
    return this.props.children;
  }
}

const COUNTS = [
  "touches", "passes", "passesCompleted", "shots", "goals", "keyPasses", "dribbles",
  "dribblesCompleted", "carries", "ballRecoveries", "interceptions", "tackles", "clearances", "foulsWon",
];

const POSITION_SHORT = {
  Goalkeeper: "GK",
  "Right Back": "RB", "Left Back": "LB", "Right Wing Back": "RWB", "Left Wing Back": "LWB",
  "Right Center Back": "RCB", "Left Center Back": "LCB", "Center Back": "CB",
  "Right Defensive Midfield": "RDM", "Left Defensive Midfield": "LDM", "Center Defensive Midfield": "CDM",
  "Right Center Midfield": "RCM", "Left Center Midfield": "LCM", "Center Midfield": "CM",
  "Right Midfield": "RM", "Left Midfield": "LM",
  "Right Attacking Midfield": "RAM", "Left Attacking Midfield": "LAM", "Center Attacking Midfield": "CAM",
  "Right Wing": "RW", "Left Wing": "LW",
  "Right Center Forward": "RCF", "Left Center Forward": "LCF", "Center Forward": "CF", "Secondary Striker": "SS",
};

const short = (position) => POSITION_SHORT[position] ?? position;
const one = (value) => (value === null || value === undefined ? "–" : value.toFixed(1));
const per90 = (value, minutes) => (minutes ? (value * 90) / minutes : null);
const pct = (part, whole) => (whole ? `${Math.round((part * 100) / whole)}%` : "–");
const metresUp = (x) => Math.round((x / 120) * 105);
const metresIn = (y) => Math.round((y / 80) * 68);

function channel(y) {
  if (y < 80 / 3) return "left";
  if (y > 160 / 3) return "right";
  return "central";
}

/** Combines season rows into one aggregate with the same shape. */
function combine(rows) {
  if (!rows.length) return null;
  const total = { matches: 0, starts: 0, minutes: 0 };
  COUNTS.forEach((key) => { total[key] = 0; });
  const grid = new Array(96).fill(0);
  const byPosition = {};
  let sx = 0;
  let sy = 0;
  rows.forEach((row) => {
    total.matches += row.matches;
    total.starts += row.starts ?? (row.started ? 1 : 0);
    total.minutes += row.minutes;
    COUNTS.forEach((key) => { total[key] += row[key]; });
    row.grid?.forEach((value, index) => { grid[index] += value; });
    if (row.avgX !== null) {
      sx += row.avgX * row.touches;
      sy += row.avgY * row.touches;
    }
    Object.entries(row.touchesByPosition ?? {}).forEach(([position, item]) => {
      const entry = byPosition[position] ?? { touches: 0, sx: 0, sy: 0 };
      entry.touches += item.touches;
      entry.sx += item.avg_x * item.touches;
      entry.sy += item.avg_y * item.touches;
      byPosition[position] = entry;
    });
  });
  const touchesByPosition = Object.fromEntries(
    Object.entries(byPosition).map(([position, entry]) => [
      position,
      { touches: entry.touches, avg_x: entry.sx / entry.touches, avg_y: entry.sy / entry.touches },
    ]),
  );
  return {
    ...total,
    grid,
    touchesByPosition,
    avgX: total.touches ? sx / total.touches : null,
    avgY: total.touches ? sy / total.touches : null,
  };
}

/** "Closing 42%" while a mechanism is moving, nothing once it has settled. */
function motion(progress, target, forward, backward) {
  const done = target ? progress >= 0.999 : progress <= 0.001;
  if (done) return null;
  return `${target ? forward : backward} ${Math.round(progress * 100)}%`;
}

function Choice({ label, value, onChange, options, note }) {
  return (
    <div className="bern__deckgroup" role="group" aria-label={label}>
      <span className="bern__decklabel">{label}{note && <em> · {note}</em>}</span>
      <div className="bern__deckbuttons">
        {options.map(([key, text]) => (
          <button key={key} type="button" className={value === key ? "is-active" : ""} aria-pressed={value === key} onClick={() => onChange(key)}>
            {text}
          </button>
        ))}
      </div>
    </div>
  );
}

function PlayerList({ players, selected, onSelect }) {
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();
  const shown = needle
    ? players.filter((player) => player.name.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").includes(needle))
    : players;
  return (
    <aside className="bern__players" aria-label="Players">
      <label className="bern__search">
        <span className="caps">Player</span>
        <input type="search" placeholder="Search 105 players" value={query} onChange={(event) => setQuery(event.target.value)} />
      </label>
      <ul>
        {shown.map((player) => (
          <li key={player.statsbombPlayerId}>
            <button
              type="button"
              className={player.statsbombPlayerId === selected ? "is-active" : ""}
              aria-pressed={player.statsbombPlayerId === selected}
              onClick={() => onSelect(player.statsbombPlayerId)}
            >
              <span className="bern__pname">{player.name}</span>
              <span className="bern__pmeta">
                {short(player.mainPosition)} · {player.matches} {player.matches === 1 ? "match" : "matches"} · {player.firstSeason.slice(0, 4)}–{player.lastSeason.slice(-4)}
              </span>
            </button>
          </li>
        ))}
        {!shown.length && <li className="muted bern__none">No player matches “{query}”.</li>}
      </ul>
    </aside>
  );
}

function StatGrid({ data, single }) {
  const m = data.minutes;
  const rate = (value) => (single ? value : one(per90(value, m)));
  const items = [
    ["Touches", rate(data.touches)],
    ["Passes", rate(data.passes), `${pct(data.passesCompleted, data.passes)} completed`],
    ["Carries", rate(data.carries)],
    ["Shots", rate(data.shots), `${data.goals} ${data.goals === 1 ? "goal" : "goals"}`],
    ["Key passes", rate(data.keyPasses)],
    ["Dribbles", rate(data.dribbles), `${pct(data.dribblesCompleted, data.dribbles)} completed`],
    ["Recoveries", rate(data.ballRecoveries)],
    ["Tackles", rate(data.tackles)],
    ["Interceptions", rate(data.interceptions)],
    ["Clearances", rate(data.clearances)],
    ["Fouls won", rate(data.foulsWon)],
    ["Minutes", data.minutes.toLocaleString("en-GB"), single ? null : `${data.matches} matches`],
  ];
  return (
    <dl className="bern__stats">
      {items.map(([label, value, note]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
          {note && <dd className="bern__note">{note}</dd>}
        </div>
      ))}
    </dl>
  );
}

function PositionTable({ byPosition, total }) {
  const rows = Object.entries(byPosition ?? {}).sort((a, b) => b[1].touches - a[1].touches);
  if (!rows.length) return null;
  return (
    <table className="bern__table">
      <caption className="caps">Touches by position played</caption>
      <thead>
        <tr><th scope="col">Position</th><th scope="col">Touches</th><th scope="col">Share</th><th scope="col">Average spot</th></tr>
      </thead>
      <tbody>
        {rows.map(([position, item]) => (
          <tr key={position}>
            <th scope="row">{position} <span className="muted">{short(position)}</span></th>
            <td>{item.touches}</td>
            <td>{pct(item.touches, total)}</td>
            <td>{metresUp(item.avg_x)} m up, {channel(item.avg_y)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function SeasonTable({ seasons, selected, onSelect }) {
  return (
    <table className="bern__table bern__table--seasons">
      <caption className="caps">Year by year, per 90 minutes</caption>
      <thead>
        <tr>
          <th scope="col">Season</th><th scope="col">Matches</th><th scope="col">Min</th><th scope="col">Touches</th>
          <th scope="col">Passes</th><th scope="col">Pass %</th><th scope="col">Shots</th><th scope="col">Goals</th>
          <th scope="col">Recov.</th><th scope="col">Avg spot</th>
        </tr>
      </thead>
      <tbody>
        {seasons.map((row) => (
          <tr key={row.season} className={row.season === selected ? "is-active" : ""}>
            <th scope="row"><button type="button" onClick={() => onSelect(row.season)}>{row.season}</button></th>
            <td>{row.matches}</td>
            <td>{row.minutes}</td>
            <td>{one(per90(row.touches, row.minutes))}</td>
            <td>{one(per90(row.passes, row.minutes))}</td>
            <td>{pct(row.passesCompleted, row.passes)}</td>
            <td>{one(per90(row.shots, row.minutes))}</td>
            <td>{row.goals}</td>
            <td>{one(per90(row.ballRecoveries, row.minutes))}</td>
            <td>{row.avgX === null ? "–" : `${metresUp(row.avgX)} m, ${channel(row.avgY)}`}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Touch data for one StatsBomb player, scoped to all seasons, one season or one match. */
function useTouchProfile(sbId, season, match) {
  const profile = useApi(sbId ? `/api/touches/players/${sbId}` : null);
  const data = profile.data;
  const seasonRows = useMemo(() => data?.seasons ?? [], [data]);
  const scope = useMemo(() => {
    if (!data) return null;
    if (match) {
      const row = data.matches.find((item) => item.matchId === match);
      if (row) return { kind: "match", row: { ...row, matches: 1 } };
    }
    const rows = season ? seasonRows.filter((row) => row.season === season) : seasonRows;
    return { kind: season ? "season" : "career", row: combine(rows.length ? rows : seasonRows) };
  }, [data, match, season, seasonRows]);
  const matchesInScope = useMemo(
    () => (data ? data.matches.filter((item) => !season || item.season === season) : []),
    [data, season],
  );
  const row = scope?.row;
  const positions = useMemo(() => {
    const entries = Object.entries(row?.touchesByPosition ?? {});
    const total = entries.reduce((sum, [, item]) => sum + item.touches, 0);
    const shown = entries.filter(([, item]) => item.touches >= 10 && item.touches / total >= 0.08);
    if (shown.length < 2) return [];
    return shown.map(([position, item]) => ({ label: short(position), x: item.avg_x, y: item.avg_y }));
  }, [row]);
  const average = useMemo(() => (row?.avgX != null ? { x: row.avgX, y: row.avgY } : null), [row]);
  const points = scope?.kind === "match" ? row.touchPoints : null;
  const board = useMemo(() => {
    if (!data || !row) return [];
    const m = row.minutes || 1;
    const rate = (value) => (scope.kind === "match" ? value : ((value * 90) / m).toFixed(1));
    return [
      data.player.name.toUpperCase(),
      `TOUCHES ${rate(row.touches)}`,
      `PASSES ${rate(row.passes)} · ${row.passes ? Math.round((row.passesCompleted * 100) / row.passes) : 0}%`,
      `SHOTS ${rate(row.shots)}`,
      `GOALS ${row.goals}`,
      scope.kind === "match" ? `v ${row.opponent.toUpperCase()} ${row.teamScore}–${row.opponentScore}` : `${row.matches} MATCHES`,
    ];
  }, [data, row, scope]);
  return { profile, data, scope, row, seasonRows, matchesInScope, positions, average, points, board };
}

function TouchPanel({ touch, season, match, onSeason, onMatch, onPlayer }) {
  const { profile, data, scope, row, seasonRows, matchesInScope } = touch;
  if (profile.loading && !data) return <p className="muted">Loading event data…</p>;
  if (profile.error) return <p className="error banner">{profile.error}</p>;
  if (!data || !row) return null;
  const player = data.player;
  const selectedMatch = scope.kind === "match" ? row : null;
  return (
    <div className="bern__profile">
      <header className="bern__head">
        {player.playerId && <Portrait player={{ id: player.playerId, name: player.name, hasPhoto: player.hasPhoto }} />}
        <div>
          <p className="profile__eyebrow">Real Madrid · {player.mainPosition}</p>
          <h2>{player.name}</h2>
          <p className="muted bern__sub">
            {player.matches} matches with event data, {player.firstSeason} – {player.lastSeason}
            {player.playerId && (
              <> · <button type="button" className="link" onClick={() => onPlayer(player.playerId)}>Player page →</button></>
            )}
          </p>
        </div>
      </header>
      <div className="bern__controls">
        <label>
          <span className="caps">Season</span>
          <select value={season} onChange={(event) => onSeason(event.target.value)}>
            <option value="">All seasons</option>
            {seasonRows.map((item) => <option key={item.season} value={item.season}>{item.season}</option>)}
          </select>
        </label>
        <label>
          <span className="caps">Match</span>
          <select value={match ?? ""} onChange={(event) => onMatch(Number(event.target.value) || null)}>
            <option value="">{season ? "Season average" : "All matches"}</option>
            {matchesInScope.map((item) => (
              <option key={item.matchId} value={item.matchId}>
                {item.date} · {item.home ? "v" : "at"} {item.opponent} {item.teamScore}–{item.opponentScore}
              </option>
            ))}
          </select>
        </label>
      </div>
      <section className="bern__summary">
        <h3 className="caps">
          {selectedMatch
            ? `${selectedMatch.competition} ${selectedMatch.season} · ${selectedMatch.home ? "v" : "at"} ${selectedMatch.opponent} ${selectedMatch.teamScore}–${selectedMatch.opponentScore} · ${selectedMatch.started ? "started" : "substitute"}`
            : `${scope.kind === "season" ? season : "All seasons"} · per 90 minutes`}
        </h3>
        {row.avgX !== null && (
          <p className="bern__spot">
            Average position <strong>{metresUp(row.avgX)} m</strong> from his own goal line,{" "}
            <strong>{metresIn(row.avgY)} m</strong> in from the left touchline ({channel(row.avgY)} channel).
            {selectedMatch && <> Positions: {selectedMatch.positions.join(", ")}.</>}
          </p>
        )}
        <StatGrid data={row} single={Boolean(selectedMatch)} />
        {selectedMatch && (
          <p className="muted bern__source">
            Source: <a href={selectedMatch.sourceUrl} target="_blank" rel="noreferrer">StatsBomb event file</a>
          </p>
        )}
      </section>
      <PositionTable byPosition={row.touchesByPosition} total={row.touches} />
      {seasonRows.length > 0 && (
        <SeasonTable seasons={seasonRows} selected={season} onSelect={(value) => onSeason(value === season ? "" : value)} />
      )}
    </div>
  );
}

/** The 3D stadium with its control deck; `overlay` carries the touch layer when one is shown. */
function StadiumFigure({ overlay, board }) {
  const [view, setView] = useState("broadcast");
  const [roofClosed, setRoofClosed] = useState(false);
  const [pitchStored, setPitchStored] = useState(false);
  const [time, setTime] = useState("day");
  const [tour, setTour] = useState(false);
  const [status, setStatus] = useState({ roof: 0, pitch: 0 });
  const figure = useRef(null);
  const onStatus = useCallback((value) => setStatus(value), []);
  return (
    <figure className="bern__figure" ref={figure}>
      <StadiumBoundary>
      <Stadium
        grid={overlay?.grid}
        points={overlay?.points}
        average={overlay?.average}
        positions={overlay?.positions}
        view={view}
        roofClosed={roofClosed}
        pitchStored={pitchStored}
        time={time}
        tour={tour}
        board={board}
        onStatus={onStatus}
      />
      </StadiumBoundary>
      <div className="bern__deck" role="toolbar" aria-label="Stadium controls">
        <Choice label="Camera" value={view} onChange={setView} options={Object.entries(VIEWS).map(([key, item]) => [key, item.label])} />
        <Choice
          label="Roof"
          value={roofClosed ? "closed" : "open"}
          onChange={(value) => setRoofClosed(value === "closed")}
          options={[["open", "Open"], ["closed", "Closed"]]}
          note={motion(status.roof, roofClosed, "Closing", "Opening")}
        />
        <Choice
          label="Pitch"
          value={pitchStored ? "stored" : "in"}
          onChange={(value) => setPitchStored(value === "stored")}
          options={[["in", "In place"], ["stored", "Stored"]]}
          note={motion(status.pitch, pitchStored, "Retracting", "Returning")}
        />
        <Choice label="Light" value={time} onChange={setTime} options={[["day", "Day"], ["dusk", "Dusk"], ["night", "Night"]]} />
        <div className="bern__deckgroup">
          <span className="bern__decklabel">Show</span>
          <div className="bern__deckbuttons">
            <button type="button" className={tour ? "is-active" : ""} aria-pressed={tour} onClick={() => setTour(!tour)}>Tour</button>
            <button type="button" onClick={() => (document.fullscreenElement ? document.exitFullscreen() : figure.current?.requestFullscreen?.())}>Full screen</button>
          </div>
        </div>
      </div>
      <figcaption className="bern__legend">
        {overlay && (
          <>
            <span><i className="bern__swatch bern__swatch--heat" aria-hidden="true" />Touch density, fewer → more</span>
            <span><i className="bern__swatch bern__swatch--avg" aria-hidden="true" />Average position</span>
            {overlay.positions?.length > 0 && <span><i className="bern__swatch bern__swatch--pos" aria-hidden="true" />Average per position</span>}
            {overlay.points && <span><i className="bern__swatch bern__swatch--dot" aria-hidden="true" />Each touch ({overlay.points.length})</span>}
          </>
        )}
        <span className="muted">
          {overlay && (pitchStored || status.pitch > 0) ? "Touch layer hidden while the pitch is stored · " : ""}
          {overlay ? "Real Madrid attack left → right · " : ""}drag to orbit, scroll to zoom
          {status.seats ? ` · ${status.seats.toLocaleString("en-GB")} seats modelled` : ""}
        </span>
      </figcaption>
    </figure>
  );
}

const TABS = [["squad", "Squad"], ["matches", "Matches"], ["seasons", "Seasons"], ["alltime", "All players"], ["touch", "Touch maps"]];
const formatDate = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

/** A stadium page: the 3D model, the home club's current season, and StatsBomb touch maps. */
export default function StadiumPage({ slug, state, onState, onPlayer, onClub, onSelectMatch, onBack }) {
  const stadium = useApi(`/api/stadiums/${slug}`);
  const info = stadium.data;
  const teamId = info?.team?.id;
  const seasons = useApi(teamId ? `/api/clubs/${teamId}/seasons` : null);
  const latestSeason = seasons.data?.[0]?.season ?? null;
  const chosenSeason = state.sseason || latestSeason;
  const seasonTabs = (state.stab === "squad" || state.stab === "matches") && (seasons.data?.length ?? 0) > 0;
  const season = useApi(teamId && chosenSeason ? `/api/clubs/${teamId}/season` : null, chosenSeason ? { season: chosenSeason } : undefined);
  const players = useApi(info?.hasModel ? "/api/touches/players" : null);
  const list = useMemo(() => players.data ?? [], [players.data]);
  const hasSeasons = (seasons.data?.length ?? 0) > 0;
  const available = TABS.filter(([value]) => (value === "touch" ? info?.hasModel : hasSeasons));
  const tab = available.some(([value]) => value === state.stab) ? state.stab : available[0]?.[0] ?? null;
  const sbId = tab === "touch" ? state.sb ?? list[0]?.statsbombPlayerId ?? null : null;
  const touch = useTouchProfile(sbId, state.sbseason, state.sbmatch);
  const touchByPlayer = useMemo(() => new Map(list.filter((p) => p.playerId).map((p) => [p.playerId, p])), [list]);

  const seasonBoard = useMemo(() => {
    const data = season.data;
    if (!data) return [];
    const played = data.matches.filter((m) => m.teamScore !== null && m.competition !== "Friendly");
    const last = played.at(-1);
    const next = data.matches.find((m) => m.teamScore === null && m.competition !== "Friendly");
    const scorer = [...data.players].sort((a, b) => b.total.goals - a.total.goals)[0];
    return [
      `${(info?.team?.name ?? "").toUpperCase()} ${data.season}`,
      scorer ? `TOP SCORER ${scorer.name.toUpperCase()} ${scorer.total.goals}` : null,
      last ? `LAST ${last.home ? "v" : "AT"} ${last.opponent.toUpperCase()} ${last.teamScore}–${last.opponentScore}` : null,
      next ? `NEXT ${next.home ? "v" : "AT"} ${next.opponent.toUpperCase()} · ${next.date}` : null,
      info?.averageAttendance ? `AVERAGE CROWD ${info.averageAttendance.toLocaleString("en-GB")}` : null,
    ].filter(Boolean);
  }, [season.data, info]);

  if (stadium.loading && !info) return <p className="muted">Loading the stadium…</p>;
  if (stadium.error) return <p className="error banner">{stadium.error}</p>;
  if (!info) return null;
  const overlay = tab === "touch" && touch.row ? touch : null;

  return (
    <div className="bern">
      <button type="button" className="back" onClick={onBack}>← All stadiums</button>
      <header className="bern__intro">
        <p className="profile__eyebrow">{[info.city, info.team ? `home of ${info.team.name}` : null].filter(Boolean).join(" · ")}</p>
        {info.address && <p className="muted bern__address">{info.address}</p>}
        <h2 className="bern__title">{info.name}</h2>
        <dl className="coverage bern__facts">
          {info.opened && <div><dt>Opened</dt><dd>{formatDate(info.opened)}</dd></div>}
          {info.capacity && <div><dt>Capacity</dt><dd>{info.capacity.toLocaleString("en-GB")}</dd></div>}
          {info.averageAttendance && <div><dt>Average crowd {info.latestSeason}</dt><dd>{info.averageAttendance.toLocaleString("en-GB")}</dd></div>}
          {info.surface && <div><dt>Surface</dt><dd>{info.surface[0].toUpperCase() + info.surface.slice(1)}</dd></div>}
          {info.team && <div><dt>Home club</dt><dd><ClubLink team={info.team} onClub={onClub} badge={22} /></dd></div>}
        </dl>
      </header>

      {info.hasModel && <StadiumFigure overlay={overlay} board={[...(overlay ? touch.board : seasonBoard), info.name.toUpperCase()]} />}

      {!hasSeasons && !info.hasModel && !seasons.loading && (
        <section className="stadium-plain">
          <p className="muted">
            Ground details from API-Football. Match-by-match squad data is loaded club by club; {info.team ? `${info.team.name}'s` : "this club's"} has
            not been imported yet.
          </p>
          {info.team && <button type="button" className="link" onClick={() => onClub(info.team.id)}>Fixtures, table and squad for {info.team.name} →</button>}
        </section>
      )}

      {available.length > 0 && <nav className="bern__tabs" aria-label="Stadium sections">
        {available.map(([value, label]) => (
          <button key={value} type="button" className={tab === value ? "is-active" : ""} aria-pressed={tab === value} onClick={() => onState({ stab: value })}>
            {label}
          </button>
        ))}
      </nav>}

      {seasonTabs && seasons.data && (
        <SeasonPicker
          seasons={seasons.data}
          value={chosenSeason}
          loading={season.loading}
          onChange={(value) => onState({ sseason: value === latestSeason ? "" : value })}
        />
      )}
      {seasonTabs && season.loading && !season.data && <p className="muted">Loading the season…</p>}
      {seasonTabs && season.error && <p className="error banner">{season.error}</p>}
      {tab === "squad" && season.data && (
        <SquadTab
          season={season.data}
          current={season.data.season === latestSeason}
          teamId={teamId}
          touchByPlayer={touchByPlayer}
          onPlayer={onPlayer}
          onTouch={(sb) => onState({ stab: "touch", sb, sbseason: "", sbmatch: null })}
        />
      )}
      {tab === "matches" && season.data && (
        <MatchesTab season={season.data} stadiumName="Bernabéu" onPlayer={onPlayer} onSelectMatch={onSelectMatch} />
      )}
      {tab === "seasons" && (
        <SeasonsTab
          seasons={seasons}
          stadiumName="Bernabéu"
          onPlayer={onPlayer}
          onOpen={(value, view) => onState({ stab: view, sseason: value === latestSeason ? "" : value })}
        />
      )}
      {tab === "alltime" && teamId && (
        <AllTimeTab
          teamId={teamId}
          touchByPlayer={touchByPlayer}
          onPlayer={onPlayer}
          onSeason={(value) => onState({ stab: "squad", sseason: value === latestSeason ? "" : value })}
          onTouch={(sb) => onState({ stab: "touch", sb, sbseason: "", sbmatch: null })}
          onSelectMatch={onSelectMatch}
        />
      )}
      {tab === "touch" && (
        <>
          <p className="muted bern__note-intro">
            Where Real Madrid players touched the ball, from StatsBomb Open Data event files: 71 matches, namely La Liga
            2015/16 in full, Clásicos 2005–2021, the Champions League finals of 2014, 2016, 2017 and 2018, and two
            historic games. Season figures average those matches only. Pick a player; the map is drawn on the pitch above.
          </p>
          {players.error && <p className="error banner">{players.error}</p>}
          <div className="bern__layout">
            <PlayerList players={list} selected={sbId} onSelect={(id) => onState({ sb: id, sbseason: "", sbmatch: null })} />
            {sbId && (
              <TouchPanel
                touch={touch}
                season={state.sbseason}
                match={state.sbmatch}
                onSeason={(value) => onState({ sbseason: value, sbmatch: null })}
                onMatch={(value) => onState({ sbmatch: value })}
                onPlayer={onPlayer}
              />
            )}
          </div>
        </>
      )}
      {season.data && seasonTabs && (
        <p className="muted bern__source">
          Season data: <a href={season.data.sourceUrl} target="_blank" rel="noreferrer">Wikipedia, {season.data.season} season article</a>
          {season.data.updatedLabel ? `, updated ${season.data.updatedLabel}` : ""} ({season.data.sourceLicense}).
          Stadium facts: <a href={info.sourceUrl} target="_blank" rel="noreferrer">Wikipedia</a>.
        </p>
      )}
      {!info.hasModel && info.sourceLicense && (
        <p className="muted bern__source">Ground details: {info.sourceLicense}.</p>
      )}
      {(tab === "seasons" || tab === "alltime") && (
        <p className="muted bern__source">
          From the club&apos;s Wikipedia season articles, 1996/97 onward (CC BY-SA 4.0): one article per season, totals
          summed across them. Friendlies are excluded from records and appearance totals.
        </p>
      )}
    </div>
  );
}
