import TeamBadge from "./TeamBadge.jsx";
import { formatDate, hasScore, stageLabel, winner } from "../format.js";

/** The big "match of the day" scoreboard shown above the list. */
export default function FeaturedMatch({ match, onSelect }) {
  const won = winner(match);
  return (
    <button type="button" className="hero" onClick={() => onSelect(match.id)}>
      <span className="hero__eyebrow">{hasScore(match) ? "Most recent result" : "Next scheduled"}</span>
      <span className="hero__strap">
        {match.competitionName}{match.stage ? ` · ${stageLabel(match.stage)}` : ""} · {formatDate(match.date)}
      </span>
      <span className="hero__board">
        <span className={`hero__team ${won === "home" ? "is-winner" : ""}`}>
          <TeamBadge team={match.home} size={72} />
          <span>{match.home.name}</span>
        </span>
        <span className="hero__score">
          {hasScore(match) ? (
            <>
              <span>{match.homeScore}</span>
              <span className="hero__dash" />
              <span>{match.awayScore}</span>
            </>
          ) : (
            <span className="hero__kickoff">{match.kickoff ? match.kickoff.slice(0, 5) : "TBC"}</span>
          )}
        </span>
        <span className={`hero__team ${won === "away" ? "is-winner" : ""}`}>
          <TeamBadge team={match.away} size={72} />
          <span>{match.away.name}</span>
        </span>
      </span>
      <span className="hero__cta">Match details →</span>
    </button>
  );
}
