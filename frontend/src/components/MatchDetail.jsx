import { useEffect, useRef } from "react";
import TeamBadge from "./TeamBadge.jsx";
import { useApi } from "../useApi.js";
import { formatDate, formatKickoff, hasScore, stageLabel, winner } from "../format.js";

const STATS = [
  ["shots", "Shots"],
  ["shots_on_target", "Shots on target"],
  ["corners", "Corners"],
  ["fouls", "Fouls"],
  ["offsides", "Offsides"],
  ["yellow_cards", "Yellow cards"],
  ["red_cards", "Red cards"],
];

/** Home/away share of one statistic; values are printed, so colour is never the only cue. */
function StatRow({ label, home, away }) {
  const total = home + away;
  const homeShare = total ? (home / total) * 100 : 50;
  return (
    <div className="stat">
      <div className="stat__values">
        <span className="stat__num">{home}</span>
        <span className="stat__label">{label}</span>
        <span className="stat__num">{away}</span>
      </div>
      <div className="stat__bar" aria-hidden="true">
        <span className="stat__home" style={{ flexGrow: total ? homeShare : 1 }} />
        <span className="stat__away" style={{ flexGrow: total ? 100 - homeShare : 1 }} />
      </div>
    </div>
  );
}

function safeHttpUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
  } catch {
    return null;
  }
}

function SourceLine({ label, name, url, licence }) {
  const href = safeHttpUrl(url);
  return (
    <p className="detail__source">
      {label}:{" "}
      {href ? <a href={href} target="_blank" rel="noreferrer noopener">{name}</a> : name}
      {licence && ` — ${licence}`}
    </p>
  );
}

export default function MatchDetail({ matchId, onClose, onTeam }) {
  const { data, error, loading } = useApi(`/api/matches/${matchId}`);
  const closeButton = useRef(null);

  useEffect(() => {
    closeButton.current?.focus();
    const onKey = (event) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const match = data?.match;
  const stats = data
    ? STATS.filter(([key]) => data.homeStats?.[key] != null && data.awayStats?.[key] != null)
    : [];
  const won = match && winner(match);

  return (
    <div className="overlay" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div className="detail" role="dialog" aria-modal="true" aria-label="Match centre">
        <button ref={closeButton} type="button" className="detail__close" onClick={onClose} aria-label="Close">
          ×
        </button>
        {loading && <p className="muted pad">Loading match…</p>}
        {error && <p className="error pad">{error}</p>}
        {match && (
          <>
            <header className="detail__banner">
              <span className="detail__flag">
                {hasScore(match) ? "Final score" : match.status === "postponed" ? "Postponed" : "Kick-off"}
              </span>
              <span className="detail__meta">
                {match.competitionName} · {match.season}
                {match.stage && ` · ${stageLabel(match.stage)}`}
              </span>
            </header>
            <p className="detail__date">
              {formatDate(match.date)}
              {match.kickoff && ` · ${formatKickoff(match.kickoff)}`}
            </p>
            <div className="detail__scoreline">
              {[match.home, match.away].map((team, index) => (
                <button
                  key={team.name}
                  type="button"
                  className={`detail__team ${won === (index ? "away" : "home") ? "is-winner" : ""}`}
                  onClick={() => onTeam(team.name, team.id)}
                  title={`Show all matches for ${team.name}`}
                  style={{ order: index === 0 ? 0 : 2 }}
                >
                  <TeamBadge team={team} size={64} />
                  <span className="detail__team-name">
                    <span className={`key key--${index ? "away" : "home"}`} aria-hidden="true" />
                    {team.name}
                  </span>
                </button>
              ))}
              <div className="detail__score" style={{ order: 1 }}>
                {hasScore(match) ? (
                  <span className="scorebug scorebug--big">
                    <span>{match.homeScore}</span>
                    <span>{match.awayScore}</span>
                  </span>
                ) : (
                  <span className="scorebug scorebug--big scorebug--pending">
                    {formatKickoff(match.kickoff) || "TBC"}
                  </span>
                )}
                <small>
                  {match.halfTimeHomeScore !== null && `HT ${match.halfTimeHomeScore}–${match.halfTimeAwayScore}`}
                  {match.extraTime && " · AET"}
                  {match.penaltyHomeScore !== null && ` · Pens ${match.penaltyHomeScore}–${match.penaltyAwayScore}`}
                </small>
              </div>
            </div>
            {stats.length > 0 ? (
              <div className="stats">
                <h3 className="stats__title">Team statistics</h3>
                {stats.map(([key, label]) => (
                  <StatRow key={key} label={label} home={data.homeStats[key]} away={data.awayStats[key]} />
                ))}
              </div>
            ) : (
              <p className="muted center pad">No team statistics on record for this match.</p>
            )}
            <footer className="detail__footer">
              <SourceLine label="Source" name={data.sourceName} url={data.sourceUrl} licence={data.sourceLicense} />
              {data.statsSource && data.statsSource !== data.sourceName && (
                <SourceLine label="Statistics" name={data.statsSource} url={data.statsUrl} licence={data.statsLicense} />
              )}
            </footer>
          </>
        )}
      </div>
    </div>
  );
}
