import { useMemo, useState } from "react";
import { Portrait } from "./PlayerCard.jsx";
import { useApi } from "../useApi.js";

const POSITION_ORDER = ["GK", "DF", "MF", "FW"];
const POSITION_LABEL = { GK: "Goalkeepers", DF: "Defenders", MF: "Midfielders", FW: "Forwards" };
const POSITION_GROUP = {
  GK: "GK",
  DF: "DF", CB: "DF", RB: "DF", LB: "DF", SW: "DF", RWB: "DF", LWB: "DF", WB: "DF", FB: "DF",
  MF: "MF", DM: "MF", CM: "MF", AM: "MF", RM: "MF", LM: "MF", CDM: "MF", CAM: "MF",
  FW: "FW", CF: "FW", ST: "FW", SS: "FW", LW: "FW", RW: "FW", W: "FW",
};
/** Season articles use detailed positions (RB, CM, LW…); fold them into the four groups. */
const group = (position) => POSITION_GROUP[(position ?? "").toUpperCase()] ?? "MF";
const SHORT_COMPETITION = {
  "La Liga": "Liga",
  "Champions League": "UCL",
  "Copa del Rey": "Copa",
  "Supercopa de España": "Super",
};
const shortDate = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
const RESULT = { W: "Won", D: "Drew", L: "Lost" };

function Leader({ label, line, value, onPlayer }) {
  if (!line) return null;
  return (
    <div>
      <dt>{label}</dt>
      <dd>
        <button type="button" className="link-plain season__leader" onClick={() => line.playerId && onPlayer(line.playerId)} disabled={!line.playerId}>
          <span className="season__figure">{value}</span> {line.name}
        </button>
      </dd>
    </div>
  );
}

/** The season's squad with appearances, goals, cards and clean sheets by competition. */
export function SquadTab({ season, current, teamId, touchByPlayer, onPlayer, onTouch }) {
  const roster = useApi(current ? `/api/clubs/${teamId}/players` : null);
  const [sort, setSort] = useState("number");
  const competitions = useMemo(() => {
    const names = new Set();
    season.players.forEach((p) => p.competitions.forEach((c) => names.add(c.competition)));
    return [...names];
  }, [season.players]);

  const top = (key) => [...season.players].sort((a, b) => b.total[key] - a.total[key])[0];
  const scorer = top("goals");
  const apps = top("appearances");
  const keeper = top("cleanSheets");
  const cards = [...season.players].sort((a, b) => (b.total.yellowCards + 3 * b.total.redCards) - (a.total.yellowCards + 3 * a.total.redCards))[0];

  const sorted = useMemo(() => {
    const list = [...season.players];
    if (sort === "goals") list.sort((a, b) => b.total.goals - a.total.goals || b.total.appearances - a.total.appearances);
    else if (sort === "apps") list.sort((a, b) => b.total.appearances - a.total.appearances || b.total.goals - a.total.goals);
    return list;
  }, [season.players, sort]);
  const groups = sort === "number"
    ? POSITION_ORDER.map((pos) => [pos, sorted.filter((p) => group(p.position) === pos)]).filter(([, list]) => list.length)
    : [["all", sorted]];

  const withStats = new Set(season.players.map((p) => p.playerId).filter(Boolean));
  const others = (roster.data ?? []).filter((p) => p.squad === "first_team" && !withStats.has(p.id));

  return (
    <section className="season">
      <dl className="season__leaders">
        <Leader label="Top scorer" line={scorer} value={scorer?.total.goals} onPlayer={onPlayer} />
        <Leader label="Most appearances" line={apps} value={apps?.total.appearances} onPlayer={onPlayer} />
        {keeper?.total.cleanSheets > 0 && <Leader label="Clean sheets" line={keeper} value={keeper.total.cleanSheets} onPlayer={onPlayer} />}
        {cards && cards.total.yellowCards + cards.total.redCards > 0 && (
          <Leader label="Most booked" line={cards} value={`${cards.total.yellowCards}Y ${cards.total.redCards}R`} onPlayer={onPlayer} />
        )}
      </dl>

      <div className="season__bar">
        <h3 className="caps">{season.team.name} · {season.season} · all competitions</h3>
        <div className="segmented" role="group" aria-label="Sort">
          {[["number", "By position"], ["apps", "Appearances"], ["goals", "Goals"]].map(([value, label]) => (
            <button key={value} type="button" className={sort === value ? "is-active" : ""} aria-pressed={sort === value} onClick={() => setSort(value)}>
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="season__scroll">
        <table className="bern__table season__table">
          <thead>
            <tr>
              <th scope="col">No.</th>
              <th scope="col">Player</th>
              <th scope="col">Apps</th>
              <th scope="col">Goals</th>
              {competitions.map((c) => <th key={c} scope="col" title={c}>{SHORT_COMPETITION[c] ?? c}<small>A · G</small></th>)}
              <th scope="col" title="Yellow cards">YC</th>
              <th scope="col" title="Red cards (including second yellows)">RC</th>
              <th scope="col" title="Clean sheets">CS</th>
              <th scope="col"><span className="sr-only">Touch map</span></th>
            </tr>
          </thead>
          {groups.map(([pos, list]) => (
            <tbody key={pos}>
              {pos !== "all" && (
                <tr className="season__group"><th colSpan={8 + competitions.length} scope="colgroup">{POSITION_LABEL[pos]}</th></tr>
              )}
              {list.map((p) => {
                const touch = p.playerId ? touchByPlayer.get(p.playerId) : null;
                const byComp = Object.fromEntries(p.competitions.map((c) => [c.competition, c]));
                return (
                  <tr key={p.name}>
                    <td>{p.shirtNumber ?? "–"}</td>
                    <th scope="row">
                      <button type="button" className="season__player link-plain" onClick={() => p.playerId && onPlayer(p.playerId)} disabled={!p.playerId}>
                        {p.playerId && <Portrait player={{ id: p.playerId, name: p.name, hasPhoto: p.hasPhoto }} />}
                        <span>
                          <span className="season__name">{p.name}</span>
                          <span className="season__meta">{[p.position, p.nationality].filter(Boolean).join(" · ")}</span>
                        </span>
                      </button>
                    </th>
                    <td className="season__strong">{p.total.appearances}</td>
                    <td className="season__strong">{p.total.goals}</td>
                    {competitions.map((c) => (
                      <td key={c} className={byComp[c]?.appearances ? "" : "muted"}>
                        {byComp[c] ? `${byComp[c].appearances} · ${byComp[c].goals}` : "–"}
                      </td>
                    ))}
                    <td>{p.total.yellowCards || "–"}</td>
                    <td>{p.total.redCards + p.total.secondYellows || "–"}</td>
                    <td>{group(p.position) === "GK" ? (p.total.cleanSheets || "–") : ""}</td>
                    <td>
                      {touch && (
                        <button type="button" className="link season__touch" onClick={() => onTouch(touch.statsbombPlayerId)}>
                          Touch map
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          ))}
        </table>
      </div>
      {others.length > 0 && (
        <p className="muted season__others">
          Also in the first-team squad, no appearances recorded this season:{" "}
          {others.map((p, i) => (
            <span key={p.id}>
              {i > 0 && ", "}
              <button type="button" className="link" onClick={() => onPlayer(p.id)}>{p.name}</button>
            </span>
          ))}
          .
        </p>
      )}
      <p className="muted season__key">
        A · G = appearances · goals. Appearances include substitute appearances. Touch maps exist for players
        StatsBomb covered in earlier seasons.
      </p>
    </section>
  );
}

function Scorers({ goals, onPlayer }) {
  if (!goals.length) return null;
  return (
    <span className="fixture__scorers">
      {goals.map((g, i) => (
        <span key={`${g.scorer}-${g.minute}-${i}`}>
          {i > 0 && ", "}
          {g.playerId && !g.ownGoal
            ? <button type="button" className="link-plain fixture__scorer" onClick={() => onPlayer(g.playerId)}>{g.scorer}</button>
            : <span className="fixture__scorer">{g.scorer}</span>}
          {" "}{g.minute}′{g.penalty ? " (pen)" : ""}{g.ownGoal ? " (og)" : ""}
        </span>
      ))}
    </span>
  );
}

const minute = (e) => `${e.elapsed ?? ""}${e.extra ? `+${e.extra}` : ""}′`;
const rating = (value) => (value == null ? "–" : Number(value).toFixed(1));

function LineupColumn({ side, onPlayer }) {
  const starters = side.players.filter((p) => p.numbers.started);
  const bench = side.players.filter((p) => !p.numbers.started);
  const row = (p) => (
    <li key={p.apiPlayerId} className={p.numbers.minutes ? "" : "muted"}>
      <span className="lineup__no">{p.numbers.shirtNumber ?? ""}</span>
      <span className="lineup__name">
        {p.playerId
          ? <button type="button" className="link-plain" onClick={() => onPlayer(p.playerId)}>{p.name}</button>
          : p.name}
        {p.numbers.captain ? <abbr title="Captain"> (c)</abbr> : null}
        <span className="lineup__marks">
          {"⚽".repeat(p.numbers.goals)}
          {p.numbers.assists ? <abbr title="Assists"> A{p.numbers.assists > 1 ? p.numbers.assists : ""}</abbr> : null}
          {p.numbers.yellowCards ? <span className="lineup__card lineup__card--y" title="Yellow card" /> : null}
          {p.numbers.redCards ? <span className="lineup__card lineup__card--r" title="Red card" /> : null}
        </span>
      </span>
      <span className="lineup__pos">{p.numbers.position ?? ""}</span>
      <span className="lineup__min">{p.numbers.minutes ? `${p.numbers.minutes}′` : "–"}</span>
      <span className="lineup__rating">{rating(p.numbers.rating)}</span>
    </li>
  );
  return (
    <div className="lineup__side">
      <h4 className="caps">{side.team?.name ?? side.name}{side.formation ? ` · ${side.formation}` : ""}</h4>
      <ol className="lineup__list">{starters.map(row)}</ol>
      {bench.length > 0 && (
        <>
          <p className="caps lineup__bench">Substitutes</p>
          <ol className="lineup__list">{bench.map(row)}</ol>
        </>
      )}
    </div>
  );
}

/** Line-ups, minutes, ratings and the match's events from API-Football. */
export function FixtureLineups({ fixtureId, onPlayer }) {
  const detail = useApi(`/api/fixtures/${fixtureId}`);
  if (detail.loading && !detail.data) return <p className="muted lineup__status">Querying…</p>;
  if (detail.error) return <p className="muted lineup__status">{detail.error}</p>;
  const d = detail.data;
  if (!d) return null;
  const events = d.events;
  return (
    <div className="lineup">
      <div className="lineup__sides">
        <LineupColumn side={d.home} onPlayer={onPlayer} />
        <LineupColumn side={d.away} onPlayer={onPlayer} />
      </div>
      {events.length > 0 && (
        <ol className="lineup__events">
          {events.map((e, i) => (
            <li key={i} className={`lineup__event lineup__event--${e.side}`}>
              <span className="lineup__event-min">{minute(e)}</span>
              <span className="lineup__event-type">{e.type === "subst" ? "Sub" : e.type === "Card" ? e.detail : e.type === "Goal" ? (e.detail === "Normal Goal" ? "Goal" : e.detail) : e.detail ?? e.type}</span>
              <span>
                {e.playerId ? <button type="button" className="link-plain" onClick={() => onPlayer(e.playerId)}>{e.player}</button> : e.player}
                {e.assist ? <span className="muted">{e.type === "subst" ? ` for ${e.assist}` : ` · assist ${e.assist}`}</span> : null}
              </span>
            </li>
          ))}
        </ol>
      )}
      <p className="muted lineup__source">Minutes, ratings and line-ups: {d.sourceLicense}. Ratings are API-Football&apos;s own 0–10 scale.</p>
    </div>
  );
}

/** Every match this season: results with scorers and crowds, then the fixtures to come. */
export function MatchesTab({ season, stadiumName, onPlayer, onSelectMatch }) {
  const [venue, setVenue] = useState("all");
  const [openFixture, setOpenFixture] = useState(null);
  const [competition, setCompetition] = useState("");
  const competitions = [...new Set(season.matches.map((m) => m.competition))];
  const matches = season.matches.filter((m) =>
    (!competition || m.competition === competition)
    && (venue === "all" || (venue === "home" ? m.home : !m.home)));
  const played = matches.filter((m) => m.teamScore !== null).reverse();
  const upcoming = matches.filter((m) => m.teamScore === null);

  const record = (list) => {
    const r = { p: 0, w: 0, d: 0, l: 0, gf: 0, ga: 0 };
    list.forEach((m) => {
      r.p += 1;
      r[m.result === "W" ? "w" : m.result === "D" ? "d" : "l"] += 1;
      r.gf += m.teamScore;
      r.ga += m.opponentScore;
    });
    return r;
  };
  const competitive = season.matches.filter((m) => m.teamScore !== null && m.competition !== "Friendly");
  const overall = record(competitive);
  const atHome = record(competitive.filter((m) => m.home));
  const crowds = competitive.filter((m) => m.home && m.attendance);
  const biggest = crowds.reduce((best, m) => (!best || m.attendance > best.attendance ? m : best), null);

  const row = (m) => (
    <li key={`${m.date}-${m.opponent}`} className={`fixture ${m.home ? "fixture--home" : ""}`}>
      <span className="fixture__date">{shortDate(m.date)}{m.kickoff ? <small>{m.kickoff}</small> : null}</span>
      <span className="fixture__comp">{m.competition}{m.round ? <small>{/^\d+$/.test(m.round) ? `Matchday ${m.round}` : m.round}</small> : null}</span>
      <span className="fixture__main">
        <span className="fixture__teams">
          <span className="fixture__venue">{m.home ? stadiumName : "Away"}</span>
          {m.home ? "v" : "at"} <strong>{m.opponent}</strong>
        </span>
        <Scorers goals={m.goals.filter((g) => g.forTeam)} onPlayer={onPlayer} />
      </span>
      <span className="fixture__score">
        {m.teamScore !== null ? (
          <>
            <span className={`fixture__result fixture__result--${m.result}`}>{RESULT[m.result] ?? ""}</span>
            <strong>{m.teamScore}–{m.opponentScore}</strong>
          </>
        ) : <span className="muted">Scheduled</span>}
      </span>
      <span className="fixture__crowd">
        {m.attendance ? m.attendance.toLocaleString("en-GB") : ""}
        {m.fixtureId && (
          <button type="button" className="link fixture__open" aria-expanded={openFixture === m.fixtureId}
            onClick={() => setOpenFixture(openFixture === m.fixtureId ? null : m.fixtureId)}>
            {openFixture === m.fixtureId ? "Hide line-ups" : "Line-ups"}
          </button>
        )}
        {m.matchId && (
          <button type="button" className="link fixture__open" onClick={() => onSelectMatch(m.matchId)}>Match details</button>
        )}
      </span>
      {openFixture === m.fixtureId && m.fixtureId && (
        <div className="fixture__lineups"><FixtureLineups fixtureId={m.fixtureId} onPlayer={onPlayer} /></div>
      )}
    </li>
  );

  return (
    <section className="season">
      <dl className="season__leaders">
        <div><dt>Record, all competitions</dt><dd><span className="season__figure">{overall.w}–{overall.d}–{overall.l}</span> W–D–L</dd></div>
        <div><dt>Goals</dt><dd><span className="season__figure">{overall.gf}–{overall.ga}</span> for–against</dd></div>
        <div><dt>At the {stadiumName}</dt><dd><span className="season__figure">{atHome.w}–{atHome.d}–{atHome.l}</span> W–D–L</dd></div>
        {biggest && (
          <div><dt>Biggest crowd</dt><dd><span className="season__figure">{biggest.attendance.toLocaleString("en-GB")}</span> v {biggest.opponent}</dd></div>
        )}
      </dl>
      <div className="season__bar">
        <div className="segmented" role="group" aria-label="Venue">
          {[["all", "All"], ["home", stadiumName], ["away", "Away"]].map(([value, label]) => (
            <button key={value} type="button" className={venue === value ? "is-active" : ""} aria-pressed={venue === value} onClick={() => setVenue(value)}>
              {label}
            </button>
          ))}
        </div>
        <label className="season__select">
          <span className="caps">Competition</span>
          <select value={competition} onChange={(event) => setCompetition(event.target.value)}>
            <option value="">All competitions</option>
            {competitions.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
      </div>
      {played.length > 0 && (
        <>
          <h3 className="caps season__heading">Results · most recent first</h3>
          <ol className="fixtures">{played.map(row)}</ol>
        </>
      )}
      {upcoming.length > 0 && (
        <>
          <h3 className="caps season__heading">Fixtures</h3>
          <ol className="fixtures">{upcoming.map(row)}</ol>
        </>
      )}
      {!played.length && !upcoming.length && <p className="empty">No matches for this filter.</p>}
      <p className="muted season__key">Crowd figures are official attendances where the article records them.</p>
    </section>
  );
}

/** Season selector shared by the Squad and Matches tabs. */
export function SeasonPicker({ seasons, value, loading, onChange }) {
  const index = seasons.findIndex((item) => item.season === value);
  const older = seasons[index + 1];
  const newer = index > 0 ? seasons[index - 1] : null;
  return (
    <div className="season-picker">
      <button type="button" className="season-picker__step" disabled={!older} onClick={() => onChange(older.season)} aria-label="Previous season">←</button>
      <label>
        <span className="caps">Season</span>
        <select value={value ?? ""} onChange={(event) => onChange(event.target.value)}>
          {seasons.map((item) => <option key={item.season} value={item.season}>{item.season}</option>)}
        </select>
      </label>
      <button type="button" className="season-picker__step" disabled={!newer} onClick={() => onChange(newer.season)} aria-label="Next season">→</button>
      {loading && <span className="muted season-picker__status">Querying…</span>}
    </div>
  );
}

/** One row per recorded season: record, goals, crowds and the top scorer. */
export function SeasonsTab({ seasons, stadiumName, onPlayer, onOpen }) {
  if (seasons.loading && !seasons.data) return <p className="muted">Loading seasons…</p>;
  if (seasons.error) return <p className="error banner">{seasons.error}</p>;
  const list = seasons.data ?? [];
  const played = list.reduce((sum, s) => sum + s.played, 0);
  const won = list.reduce((sum, s) => sum + s.won, 0);
  const goals = list.reduce((sum, s) => sum + s.goalsFor, 0);
  return (
    <section className="season">
      <dl className="season__leaders">
        <div><dt>Seasons recorded</dt><dd><span className="season__figure">{list.length}</span> {list.at(-1)?.season} – {list[0]?.season}</dd></div>
        <div><dt>Competitive matches</dt><dd><span className="season__figure">{played.toLocaleString("en-GB")}</span> {played ? Math.round((100 * won) / played) : 0}% won</dd></div>
        <div><dt>Goals scored</dt><dd><span className="season__figure">{goals.toLocaleString("en-GB")}</span> all competitions</dd></div>
      </dl>
      <div className="season__scroll">
        <table className="bern__table season__table seasons__table">
          <thead>
            <tr>
              <th scope="col">Season</th>
              <th scope="col" title="Played">P</th>
              <th scope="col" title="Won">W</th>
              <th scope="col" title="Drawn">D</th>
              <th scope="col" title="Lost">L</th>
              <th scope="col" title="Goals for–against">Goals</th>
              <th scope="col">Avg crowd at the {stadiumName}</th>
              <th scope="col">Top scorer</th>
              <th scope="col">Squad</th>
              <th scope="col"><span className="sr-only">Open</span></th>
            </tr>
          </thead>
          <tbody>
            {list.map((item) => (
              <tr key={item.season}>
                <th scope="row">{item.season}</th>
                <td>{item.played || "–"}</td>
                <td className="season__strong">{item.won}</td>
                <td>{item.drawn}</td>
                <td>{item.lost}</td>
                <td>{item.played ? `${item.goalsFor}–${item.goalsAgainst}` : "–"}</td>
                <td>{item.averageAttendance ? item.averageAttendance.toLocaleString("en-GB") : "–"}</td>
                <td>
                  {item.topScorer ? (
                    <button type="button" className="link-plain season__leader" onClick={() => item.topScorerId && onPlayer(item.topScorerId)} disabled={!item.topScorerId}>
                      {item.topScorer} <span className="muted">{item.topScorerGoals}</span>
                    </button>
                  ) : "–"}
                </td>
                <td>{item.players || "–"}</td>
                <td className="seasons__open">
                  <button type="button" className="link" onClick={() => onOpen(item.season, "squad")}>Squad</button>
                  <button type="button" className="link" onClick={() => onOpen(item.season, "matches")}>Matches</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

const SCOPES = [
  ["all", "All competitions", () => true],
  ["league-ucl", "La Liga + Champions League", (c) => c === "La Liga" || c === "Champions League"],
  ["league", "La Liga", (c) => c === "La Liga"],
  ["ucl", "Champions League", (c) => c === "Champions League"],
];
const PAGE = 50;

function scoped(lines, test) {
  const total = { appearances: 0, goals: 0, yellowCards: 0, redCards: 0, cleanSheets: 0 };
  lines.filter((l) => test(l.competition)).forEach((l) => {
    total.appearances += l.appearances;
    total.goals += l.goals;
    total.yellowCards += l.yellowCards;
    total.redCards += l.redCards + l.secondYellows;
    total.cleanSheets += l.cleanSheets;
  });
  return total;
}

/** Year-by-year lines and the matches the player scored in, opened from an all-time row. */
function PlayerHistory({ player, teamId, test, touch, onSeason, onPlayer, onTouch, onSelectMatch }) {
  const goals = useApi(player.playerId ? `/api/players/${player.playerId}/goals` : null);
  const matches = (goals.data ?? []).filter((m) => m.team.id === teamId && m.competition !== "Friendly" && test(m.competition));
  return (
    <div className="alltime__history">
      <div className="alltime__actions">
        {player.playerId && <button type="button" className="link" onClick={() => onPlayer(player.playerId)}>Player page →</button>}
        {touch && <button type="button" className="link" onClick={() => onTouch(touch.statsbombPlayerId)}>Touch map →</button>}
      </div>
      <table className="bern__table alltime__seasons">
        <caption className="caps">Season by season</caption>
        <thead>
          <tr>
            <th scope="col">Season</th>
            <th scope="col">Apps</th>
            <th scope="col">Goals</th>
            <th scope="col">By competition (apps · goals)</th>
            <th scope="col" title="Yellow cards">YC</th>
            <th scope="col" title="Red cards">RC</th>
          </tr>
        </thead>
        <tbody>
          {player.seasons.map((row) => {
            const t = scoped(row.competitions, test);
            if (!t.appearances && !t.goals) return null;
            return (
              <tr key={row.season}>
                <th scope="row"><button type="button" className="link-plain" onClick={() => onSeason(row.season)}>{row.season}</button></th>
                <td className="season__strong">{t.appearances}</td>
                <td className="season__strong">{t.goals}</td>
                <td className="alltime__comps">
                  {row.competitions.filter((c) => test(c.competition)).map((c) => `${SHORT_COMPETITION[c.competition] ?? c.competition} ${c.appearances} · ${c.goals}`).join("   ")}
                </td>
                <td>{t.yellowCards || "–"}</td>
                <td>{t.redCards || "–"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {player.playerId && (
        <div className="alltime__goals">
          <h4 className="caps">Goals by match{matches.length ? ` · ${matches.reduce((n, m) => n + m.minutes.length, 0)} in ${matches.length} matches` : ""}</h4>
          {goals.loading && <p className="muted">Querying…</p>}
          {!goals.loading && !matches.length && <p className="muted">No goals recorded in these competitions.</p>}
          {matches.length > 0 && (
            <ol className="alltime__goal-list">
              {matches.map((m) => (
                <li key={`${m.date}-${m.opponent}`}>
                  <span className="alltime__goal-date">{new Date(`${m.date}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</span>
                  <span className="alltime__goal-comp">{SHORT_COMPETITION[m.competition] ?? m.competition}</span>
                  <span>{m.home ? "v" : "at"} {m.opponent} <strong>{m.teamScore}–{m.opponentScore}</strong></span>
                  <span className="muted">{m.minutes.map((x) => `${x}′`).join(", ")}{m.penalties ? ` · ${m.penalties} pen` : ""}</span>
                  {m.matchId ? <button type="button" className="link" onClick={() => onSelectMatch(m.matchId)}>Match details</button> : <span />}
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </div>
  );
}

/** Every player recorded for the club since the first season article, with totals and year-by-year lines. */
export function AllTimeTab({ teamId, touchByPlayer, onPlayer, onSeason, onTouch, onSelectMatch }) {
  const data = useApi(`/api/clubs/${teamId}/all-time`);
  const [scope, setScope] = useState("all");
  const [sort, setSort] = useState("apps");
  const [query, setQuery] = useState("");
  const [position, setPosition] = useState("");
  const [open, setOpen] = useState(null);
  const [shown, setShown] = useState(PAGE);
  const test = SCOPES.find(([value]) => value === scope)[2];

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    const list = (data.data ?? [])
      .map((p) => ({ ...p, view: scoped(p.competitions, test) }))
      .filter((p) => p.view.appearances > 0 || p.view.goals > 0)
      .filter((p) => !position || group(p.position) === position)
      .filter((p) => !needle || p.name.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").includes(needle));
    if (sort === "goals") list.sort((a, b) => b.view.goals - a.view.goals || b.view.appearances - a.view.appearances);
    else if (sort === "recent") list.sort((a, b) => b.lastSeason.localeCompare(a.lastSeason) || b.view.appearances - a.view.appearances);
    else list.sort((a, b) => b.view.appearances - a.view.appearances || b.view.goals - a.view.goals);
    return list;
  }, [data.data, test, sort, query, position]);

  if (data.loading && !data.data) return <p className="muted">Loading every player since 1996/97…</p>;
  if (data.error) return <p className="error banner">{data.error}</p>;

  return (
    <section className="season">
      <div className="season__bar alltime__bar">
        <label className="season__select alltime__search">
          <span className="caps">Player</span>
          <input type="search" value={query} placeholder="Search name" onChange={(event) => { setQuery(event.target.value); setShown(PAGE); }} />
        </label>
        <label className="season__select">
          <span className="caps">Competitions</span>
          <select value={scope} onChange={(event) => setScope(event.target.value)}>
            {SCOPES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label className="season__select">
          <span className="caps">Position</span>
          <select value={position} onChange={(event) => setPosition(event.target.value)}>
            <option value="">All positions</option>
            {POSITION_ORDER.map((pos) => <option key={pos} value={pos}>{POSITION_LABEL[pos]}</option>)}
          </select>
        </label>
        <div className="segmented" role="group" aria-label="Sort">
          {[["apps", "Appearances"], ["goals", "Goals"], ["recent", "Most recent"]].map(([value, label]) => (
            <button key={value} type="button" className={sort === value ? "is-active" : ""} aria-pressed={sort === value} onClick={() => setSort(value)}>
              {label}
            </button>
          ))}
        </div>
      </div>
      <p className="muted season__count">{rows.length.toLocaleString("en-GB")} players · select a row for season-by-season figures and goals by match</p>
      <div className="season__scroll">
        <table className="bern__table season__table alltime__table">
          <thead>
            <tr>
              <th scope="col">#</th>
              <th scope="col">Player</th>
              <th scope="col">Years</th>
              <th scope="col">Seasons</th>
              <th scope="col">Apps</th>
              <th scope="col">Goals</th>
              <th scope="col" title="Goals per appearance">Per app</th>
              <th scope="col" title="Clean sheets">CS</th>
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, shown).map((p, index) => {
              const key = p.playerId ?? p.name;
              const isOpen = open === key;
              const active = p.seasons.filter((row) => scoped(row.competitions, test).appearances > 0);
              return [
                <tr key={key} className={`alltime__row ${isOpen ? "is-open" : ""}`}>
                  <td className="muted">{index + 1}</td>
                  <th scope="row">
                    <button type="button" className="season__player link-plain" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : key)}>
                      <Portrait player={{ id: p.playerId, name: p.name, hasPhoto: p.hasPhoto }} />
                      <span>
                        <span className="season__name">{p.name}</span>
                        <span className="season__meta">{[p.position, p.nationality].filter(Boolean).join(" · ")}</span>
                      </span>
                      <span className="alltime__chevron" aria-hidden="true">{isOpen ? "−" : "+"}</span>
                    </button>
                  </th>
                  <td>{p.firstSeason.slice(0, 4)}–{p.lastSeason.slice(0, 2)}{p.lastSeason.slice(-2)}</td>
                  <td>{active.length}</td>
                  <td className="season__strong">{p.view.appearances}</td>
                  <td className="season__strong">{p.view.goals}</td>
                  <td>{p.view.appearances ? (p.view.goals / p.view.appearances).toFixed(2) : "–"}</td>
                  <td>{group(p.position) === "GK" ? (p.view.cleanSheets || "–") : ""}</td>
                </tr>,
                isOpen && (
                  <tr key={`${key}-history`} className="alltime__expanded">
                    <td colSpan={8}>
                      <PlayerHistory
                        player={p}
                        teamId={teamId}
                        test={test}
                        touch={p.playerId ? touchByPlayer.get(p.playerId) : null}
                        onSeason={onSeason}
                        onPlayer={onPlayer}
                        onTouch={onTouch}
                        onSelectMatch={onSelectMatch}
                      />
                    </td>
                  </tr>
                ),
              ];
            })}
          </tbody>
        </table>
      </div>
      {shown < rows.length && (
        <button type="button" className="pager__more alltime__more" onClick={() => setShown(shown + PAGE)}>
          Show {Math.min(PAGE, rows.length - shown)} more
        </button>
      )}
      <p className="muted season__key">
        Appearances include substitute appearances. Clean sheets are only recorded in season articles from 2019/20. Players listed under a different spelling in some season articles
        can appear twice when Wikipedia does not link them to the same article.
      </p>
    </section>
  );
}
