import TeamBadge from "./TeamBadge.jsx";
import { formatDate, formatKickoff, hasScore, stageLabel, winner } from "../format.js";

function groupByDate(matches) {
  const groups = [];
  for (const match of matches) {
    const last = groups.at(-1);
    if (last?.date === match.date) last.matches.push(match);
    else groups.push({ date: match.date, matches: [match] });
  }
  return groups;
}

function ScoreBox({ match }) {
  if (hasScore(match)) {
    return (
      <span className="scorebug">
        <span>{match.homeScore}</span>
        <span>{match.awayScore}</span>
      </span>
    );
  }
  return (
    <span className="scorebug scorebug--pending">
      {match.status === "postponed" ? "PP" : formatKickoff(match.kickoff) || "vs"}
    </span>
  );
}

function Notes({ match }) {
  const notes = [];
  if (match.halfTimeHomeScore !== null) {
    notes.push(`HT ${match.halfTimeHomeScore}–${match.halfTimeAwayScore}`);
  }
  if (match.penaltyHomeScore !== null) {
    notes.push(`Pens ${match.penaltyHomeScore}–${match.penaltyAwayScore}`);
  } else if (match.extraTime) {
    notes.push("AET");
  }
  return <span className="match-row__notes">{notes.join(" · ")}</span>;
}

export default function MatchList({ matches, showCompetition, onSelect }) {
  return (
    <div className="match-list">
      {groupByDate(matches).map((group) => (
        <section key={group.date} className="match-day">
          <h3 className="ribbon ribbon--small">
            <span className="ribbon__main">{formatDate(group.date)}</span>
            <span className="ribbon__tail">{group.matches.length} {group.matches.length === 1 ? "match" : "matches"}</span>
          </h3>
          <ul>
            {group.matches.map((match) => {
              const won = winner(match);
              return (
                <li key={match.id}>
                  <button type="button" className="match-row" onClick={() => onSelect(match.id)}>
                    <span className="match-row__meta">
                      {showCompetition && <span className="tag">{match.competitionName}</span>}
                      {match.stage && <span className="match-row__stage">{stageLabel(match.stage)}</span>}
                    </span>
                    <span className={`match-row__team match-row__team--home ${won === "home" ? "is-winner" : ""}`}>
                      <span className="team-name">{match.home.name}</span>
                      <TeamBadge team={match.home} size={34} />
                    </span>
                    <ScoreBox match={match} />
                    <span className={`match-row__team ${won === "away" ? "is-winner" : ""}`}>
                      <TeamBadge team={match.away} size={34} />
                      <span className="team-name">{match.away.name}</span>
                    </span>
                    <Notes match={match} />
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </div>
  );
}
