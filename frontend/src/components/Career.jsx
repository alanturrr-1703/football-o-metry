import { ClubLink } from "./PlayerCard.jsx";

function years(spell) {
  const from = spell.startYear ?? "?";
  if (spell.endYear === null) return spell.startYear ? `${from} –` : "Years unknown";
  return spell.endYear === spell.startYear ? `${from}` : `${from} – ${spell.endYear}`;
}

/**
 * A player's club career, oldest first. Clubs with a page in the app are
 * links; everything else is plain text.
 */
export default function Career({ spells, onClub }) {
  if (!spells.length) {
    return <p className="muted">No club career on record.</p>;
  }
  return (
    <ol className="career">
      {spells.map((spell, index) => (
        <li key={`${spell.team.name}-${spell.startYear}-${index}`} className={spell.endYear === null && spell.startYear ? "is-open" : ""}>
          <span className="career__years">{years(spell)}</span>
          <span className="career__club">
            <ClubLink team={spell.team} onClub={onClub} badge={22} />
            {spell.onLoan && <span className="career__loan">Loan</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}
