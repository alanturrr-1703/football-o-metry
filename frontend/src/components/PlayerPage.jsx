import { useState } from "react";
import { useApi } from "../useApi.js";
import Career from "./Career.jsx";
import PlayerCard, { ClubLink, POSITION_NAMES, Portrait, age } from "./PlayerCard.jsx";

function formatBirth(date) {
  if (!date) return null;
  return new Date(`${date}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
}

const SHORT = { "La Liga": "Liga", "Champions League": "UCL", "Copa del Rey": "Copa", "Supercopa de España": "Super" };

/** One row per season and club, with the competitions folded into a single line. */
function seasonRows(lines) {
  const rows = new Map();
  lines.forEach((item) => {
    const key = `${item.season}|${item.team.id}`;
    if (!rows.has(key)) rows.set(key, { season: item.season, team: item.team, apps: 0, goals: 0, yellow: 0, red: 0, clean: 0, parts: [] });
    const row = rows.get(key);
    row.apps += item.line.appearances;
    row.goals += item.line.goals;
    row.yellow += item.line.yellowCards;
    row.red += item.line.redCards + item.line.secondYellows;
    row.clean += item.line.cleanSheets;
    row.parts.push(item.line);
  });
  return [...rows.values()];
}

function GoalsByMatch({ playerId, onSelectMatch }) {
  const goals = useApi(`/api/players/${playerId}/goals`);
  const [friendlies, setFriendlies] = useState(false);
  const [all, setAll] = useState(false);
  const list = (goals.data ?? []).filter((m) => friendlies || m.competition !== "Friendly");
  if (!goals.data?.length) return null;
  const total = list.reduce((n, m) => n + m.minutes.length, 0);
  return (
    <section className="profile__career">
      <h3 className="ribbon ribbon--small">
        <span className="ribbon__main">Goals by match</span>
        <span className="ribbon__tail">{total} in {list.length} matches</span>
      </h3>
      <label className="profile__toggle">
        <input type="checkbox" checked={friendlies} onChange={(event) => setFriendlies(event.target.checked)} /> Include friendlies
      </label>
      <ol className="alltime__goal-list">
        {(all ? list : list.slice(0, 25)).map((m) => (
          <li key={`${m.date}-${m.team.id}-${m.opponent}`}>
            <span className="alltime__goal-date">{new Date(`${m.date}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</span>
            <span className="alltime__goal-comp">{SHORT[m.competition] ?? m.competition}</span>
            <span>{m.home ? "v" : "at"} {m.opponent} <strong>{m.teamScore}–{m.opponentScore}</strong></span>
            <span className="muted">{m.minutes.map((x) => `${x}′`).join(", ")}{m.penalties ? ` · ${m.penalties} pen` : ""}</span>
            {m.matchId ? <button type="button" className="link" onClick={() => onSelectMatch(m.matchId)}>Match details</button> : <span />}
          </li>
        ))}
      </ol>
      {!all && list.length > 25 && <button type="button" className="pager__more" onClick={() => setAll(true)}>Show all {list.length} matches</button>}
      <p className="footnote-plain">Scorers and minutes from the club&apos;s Wikipedia season articles (CC BY-SA 4.0).</p>
    </section>
  );
}

const per90 = (total, minutes) => (minutes ? ((90 * total) / minutes).toFixed(2) : "–");
const dash = (value) => (value == null ? "–" : value);

/** Every match API-Football recorded for the player: minutes, rating and the numbers behind them. */
function MatchLog({ playerId, onSelectMatch }) {
  const log = useApi(`/api/players/${playerId}/matches`);
  const [season, setSeason] = useState("");
  const [all, setAll] = useState(false);
  if (!log.data?.length) return null;
  const seasons = [...new Set(log.data.map((m) => m.season))];
  const list = log.data.filter((m) => !season || m.season === season);
  const played = list.filter((m) => m.numbers.minutes);
  const minutes = played.reduce((n, m) => n + m.numbers.minutes, 0);
  const sum = (key) => played.reduce((n, m) => n + (m.numbers[key] ?? 0), 0);
  const rated = played.filter((m) => m.numbers.rating != null);
  const average = rated.length ? (rated.reduce((n, m) => n + Number(m.numbers.rating), 0) / rated.length).toFixed(2) : "–";
  return (
    <section className="profile__career">
      <h3 className="ribbon ribbon--small">
        <span className="ribbon__main">Match by match</span>
        <span className="ribbon__tail">{played.length} played · {minutes.toLocaleString("en-GB")} minutes</span>
      </h3>
      <div className="season__bar">
        <label className="season__select">
          <span className="caps">Season</span>
          <select value={season} onChange={(event) => setSeason(event.target.value)}>
            <option value="">All seasons</option>
            {seasons.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </label>
      </div>
      <dl className="season__leaders matchlog__summary">
        <div><dt>Average rating</dt><dd><span className="season__figure">{average}</span></dd></div>
        <div><dt>Goals · assists</dt><dd><span className="season__figure">{sum("goals")} · {sum("assists")}</span> {per90(sum("goals") + sum("assists"), minutes)} per 90</dd></div>
        <div><dt>Started</dt><dd><span className="season__figure">{played.filter((m) => m.numbers.started).length}</span> of {played.length}</dd></div>
        <div><dt>Key passes</dt><dd><span className="season__figure">{sum("keyPasses")}</span> {per90(sum("keyPasses"), minutes)} per 90</dd></div>
      </dl>
      <div className="season__scroll">
        <table className="bern__table matchlog">
          <thead>
            <tr>
              <th scope="col">Date</th><th scope="col">Match</th><th scope="col" title="Started or substitute">Role</th>
              <th scope="col" title="Minutes">Min</th><th scope="col" title="API-Football rating">Rating</th>
              <th scope="col" title="Goals">G</th><th scope="col" title="Assists">A</th>
              <th scope="col" title="Shots (on target)">Shots</th><th scope="col" title="Passes (accuracy)">Passes</th>
              <th scope="col" title="Key passes">KP</th><th scope="col" title="Tackles + interceptions">Tkl+Int</th>
              <th scope="col" title="Duels won of total">Duels</th><th scope="col" title="Dribbles completed of attempted">Drib</th>
              <th scope="col" title="Cards">Cards</th><th scope="col"><span className="sr-only">Details</span></th>
            </tr>
          </thead>
          <tbody>
            {(all ? list : list.slice(0, 40)).map((m) => {
              const n = m.numbers;
              return (
                <tr key={m.fixtureId} className={n.minutes ? "" : "muted"}>
                  <td className="matchlog__date">{new Date(m.kickoff).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "2-digit" })}</td>
                  <th scope="row">
                    <span className="alltime__goal-comp">{m.competition}</span>{" "}
                    {m.home ? "v" : "at"} {m.opponent} <strong>{m.teamGoals}–{m.opponentGoals}</strong>
                  </th>
                  <td>{n.minutes ? (n.started ? "Start" : "Sub") : "Bench"}</td>
                  <td>{n.minutes ?? "–"}</td>
                  <td className="season__strong">{n.rating == null ? "–" : Number(n.rating).toFixed(1)}</td>
                  <td>{n.goals || ""}</td>
                  <td>{n.assists || ""}</td>
                  <td>{n.shots == null ? "–" : `${n.shots} (${n.shotsOnTarget ?? 0})`}</td>
                  <td>{n.passes == null ? "–" : `${n.passes}${n.passAccuracy != null ? ` (${n.passAccuracy})` : ""}`}</td>
                  <td>{dash(n.keyPasses)}</td>
                  <td>{n.tackles == null && n.interceptions == null ? "–" : (n.tackles ?? 0) + (n.interceptions ?? 0)}</td>
                  <td>{n.duels == null ? "–" : `${n.duelsWon ?? 0}/${n.duels}`}</td>
                  <td>{n.dribbles == null ? "–" : `${n.dribblesWon ?? 0}/${n.dribbles}`}</td>
                  <td>
                    {n.yellowCards ? <span className="lineup__card lineup__card--y" title="Yellow card" /> : null}
                    {n.redCards ? <span className="lineup__card lineup__card--r" title="Red card" /> : null}
                  </td>
                  <td>{m.matchId ? <button type="button" className="link" onClick={() => onSelectMatch(m.matchId)}>Details</button> : null}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {!all && list.length > 40 && <button type="button" className="pager__more" onClick={() => setAll(true)}>Show all {list.length} matches</button>}
      <p className="footnote-plain">Per-match data from API-Football (api-sports.io). Passes show the total with API-Football&apos;s completed-pass figure in brackets. Ratings are API-Football&apos;s own 0–10 scale.</p>
    </section>
  );
}

export default function PlayerPage({ playerId, onPlayer, onClub, onBack, onBernabeu, onSelectMatch }) {
  const { data: player, error } = useApi(`/api/players/${playerId}`);
  const clubId = player?.current?.id;
  const squad = useApi(clubId ? `/api/clubs/${clubId}/players` : null);
  const career = useApi(`/api/players/${playerId}/career`);
  const touchPlayers = useApi("/api/touches/players");
  const touch = touchPlayers.data?.find((item) => item.playerId === playerId);
  const seasons = useApi(`/api/players/${playerId}/seasons`);

  if (error) return <p className="error banner">{error}</p>;
  if (!player) return <p className="muted">Loading player…</p>;

  const years = age(player.dateOfBirth);
  const teammates = (squad.data ?? [])
    .filter((other) => other.id !== player.id && other.current?.id === clubId && other.squad === "first_team")
    .slice(0, 12);

  return (
    <article className="profile">
      <button type="button" className="back" onClick={onBack}>← All players</button>
      <header className="profile__head">
        <Portrait player={player} large />
        <div className="profile__main">
          <p className="profile__eyebrow">
            {[player.shirtNumber !== null ? `No. ${player.shirtNumber}` : null, POSITION_NAMES[player.position]]
              .filter(Boolean).join(" · ")}
          </p>
          <h2>{player.name}</h2>
          <dl className="profile__facts">
            <div>
              <dt>Current team</dt>
              <dd>
                {player.current
                  ? <ClubLink team={player.current} onClub={onClub} badge={26} />
                  : <span className="muted">No current club on record</span>}
              </dd>
            </div>
            {player.onLoan && player.loanFrom && (
              <div>
                <dt>On loan from</dt>
                <dd>
                  <ClubLink team={player.loanFrom} onClub={onClub} badge={26} />
                  {player.loanUntil && <span className="profile__until">until {player.loanUntil}</span>}
                </dd>
              </div>
            )}
            <div><dt>Nationality</dt><dd>{player.nationality ?? "—"}</dd></div>
            <div><dt>Born</dt><dd>{player.dateOfBirth ? `${formatBirth(player.dateOfBirth)} (${years})` : "—"}</dd></div>
            <div>
              <dt>Status</dt>
              <dd>{{ academy: "Academy / reserves", former: "Former player of a tracked club", first_team: "First team" }[player.squad]}</dd>
            </div>
            {player.roleNote && <div><dt>Role</dt><dd>{player.roleNote}</dd></div>}
          </dl>
          <p className="profile__links">
            {touch && onBernabeu && (
              <button type="button" className="link" onClick={() => onBernabeu(touch.statsbombPlayerId)}>
                Touch map, {touch.matches} matches →
              </button>
            )}
            {player.wikipediaUrl && <a href={player.wikipediaUrl} target="_blank" rel="noreferrer">Wikipedia ↗</a>}
          </p>
        </div>
      </header>
      {player.hasPhoto && (
        <p className="profile__credit">
          Photo: {player.photoAttribution}, {player.photoLicense}
          {player.photoSourceUrl && <> · <a href={player.photoSourceUrl} target="_blank" rel="noreferrer">Wikimedia Commons</a></>}
        </p>
      )}

      {seasons.data?.length > 0 && (() => {
        const rows = seasonRows(seasons.data);
        const sum = (key) => rows.reduce((n, r) => n + r[key], 0);
        return (
          <section className="profile__career">
            <h3 className="ribbon ribbon--small">
              <span className="ribbon__main">Season statistics</span>
              <span className="ribbon__tail">{rows.length} {rows.length === 1 ? "season" : "seasons"} · {rows.at(-1).season} – {rows[0].season}</span>
            </h3>
            <div className="season__scroll">
              <table className="bern__table">
                <thead>
                  <tr>
                    <th scope="col">Season</th><th scope="col">Apps</th><th scope="col">Goals</th>
                    <th scope="col">By competition (apps · goals)</th>
                    <th scope="col">Yellow</th><th scope="col">Red</th>
                    {player.position === "GK" && <th scope="col">Clean sheets</th>}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={`${row.season}-${row.team.id}`}>
                      <th scope="row">{row.season} <span className="muted">{row.team.name}</span></th>
                      <td className="season__strong">{row.apps}</td>
                      <td className="season__strong">{row.goals}</td>
                      <td className="alltime__comps">{row.parts.map((c) => `${SHORT[c.competition] ?? c.competition} ${c.appearances} · ${c.goals}`).join("   ")}</td>
                      <td>{row.yellow || "–"}</td>
                      <td>{row.red || "–"}</td>
                      {player.position === "GK" && <td>{row.clean}</td>}
                    </tr>
                  ))}
                </tbody>
                {rows.length > 1 && (
                  <tfoot>
                    <tr>
                      <th scope="row">Total</th>
                      <td className="season__strong">{sum("apps")}</td>
                      <td className="season__strong">{sum("goals")}</td>
                      <td />
                      <td>{sum("yellow") || "–"}</td>
                      <td>{sum("red") || "–"}</td>
                      {player.position === "GK" && <td>{sum("clean")}</td>}
                    </tr>
                  </tfoot>
                )}
              </table>
            </div>
            <p className="footnote-plain">From the club&apos;s Wikipedia season articles (CC BY-SA 4.0). Appearances include substitute appearances.</p>
          </section>
        );
      })()}

      <MatchLog playerId={playerId} onSelectMatch={onSelectMatch} />

      <GoalsByMatch playerId={playerId} onSelectMatch={onSelectMatch} />

      <section className="profile__career">
        <h3 className="ribbon ribbon--small">
          <span className="ribbon__main">Career</span>
          <span className="ribbon__tail">{career.data ? `${career.data.length} spells` : ""}</span>
        </h3>
        {career.data && <Career spells={career.data} onClub={onClub} />}
        <p className="footnote-plain">Club history from Wikidata (CC0). National teams are not listed.</p>
      </section>

      {teammates.length > 0 && player.squad !== "former" && (
        <section>
          <h3 className="ribbon ribbon--small">
            <span className="ribbon__main">Teammates at {player.current.name}</span>
            <button type="button" className="ribbon__tail link-plain" onClick={() => onClub(clubId, "squad")}>Full squad →</button>
          </h3>
          <ul className="player-grid">
            {teammates.map((other) => (
              <PlayerCard key={other.id} player={other} onPlayer={onPlayer} onClub={onClub} />
            ))}
          </ul>
        </section>
      )}
    </article>
  );
}
