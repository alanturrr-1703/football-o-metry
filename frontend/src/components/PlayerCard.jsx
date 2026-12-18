import { useState } from "react";
import TeamBadge from "./TeamBadge.jsx";

export const POSITION_NAMES = { GK: "Goalkeeper", DF: "Defender", MF: "Midfielder", FW: "Forward" };

export function age(dateOfBirth) {
  if (!dateOfBirth) return null;
  const born = new Date(dateOfBirth);
  const now = new Date();
  let years = now.getFullYear() - born.getFullYear();
  if (now < new Date(now.getFullYear(), born.getMonth(), born.getDate())) years -= 1;
  return years;
}

function initials(name) {
  const words = name.split(/\s+/).filter(Boolean);
  return ((words[0]?.[0] ?? "") + (words.length > 1 ? words.at(-1)[0] : "")).toUpperCase();
}

export function Portrait({ player, large = false }) {
  const [failed, setFailed] = useState(false);
  const className = `portrait ${large ? "portrait--large" : ""}`;
  if (player.hasPhoto && !failed) {
    return (
      <img
        className={className}
        src={`/api/players/${player.id}/photo`}
        alt={large ? `Photo of ${player.name}` : ""}
        loading="lazy"
        onError={() => setFailed(true)}
      />
    );
  }
  return <span className={`${className} portrait--empty`} aria-hidden="true">{initials(player.name)}</span>;
}

/** A club name that opens the club page when the club is in the database. */
export function ClubLink({ team, onClub, badge = 18 }) {
  if (!team) return null;
  const content = (
    <>
      <TeamBadge team={team} size={badge} />
      <span>{team.name}</span>
    </>
  );
  return team.id
    ? <button type="button" className="club-link" onClick={() => onClub(team.id)}>{content}</button>
    : <span className="club-link club-link--plain">{content}</span>;
}

/**
 * One player. A loan always reads the same way: the club he plays for now,
 * then "On loan from" the club that owns him.
 */
export default function PlayerCard({ player, showClub = false, showNumber = true, spell, onPlayer, onClub }) {
  const years = age(player.dateOfBirth);
  return (
    <li className="player">
      <button type="button" className="player__photo" onClick={() => onPlayer(player.id)} aria-label={`Open ${player.name}`}>
        <Portrait player={player} />
      </button>
      <div className="player__body">
        <span className="player__top">
          {showNumber && player.shirtNumber !== null && <span className="player__number">{player.shirtNumber}</span>}
          <button type="button" className="player__name" onClick={() => onPlayer(player.id)}>{player.name}</button>
        </span>
        <span className="player__facts">
          {[player.position, player.nationality, years !== null ? `${years} yrs` : null].filter(Boolean).join(" · ")}
        </span>
        {spell && <span className="player__spell">{spell}</span>}
        {showClub && (player.current
          ? <ClubLink team={player.current} onClub={onClub} />
          : <span className="player__note">No current club on record</span>)}
        {player.onLoan && player.loanFrom && (
          <span className="player__loan">
            On loan from{" "}
            {player.loanFrom.id
              ? <button type="button" className="link" onClick={() => onClub(player.loanFrom.id)}>{player.loanFrom.name}</button>
              : player.loanFrom.name}
            {player.loanUntil ? ` · until ${player.loanUntil}` : ""}
          </span>
        )}
        {player.roleNote && !player.onLoan && <span className="player__note">{player.roleNote}</span>}
      </div>
    </li>
  );
}
