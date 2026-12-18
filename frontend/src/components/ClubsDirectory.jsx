import TeamBadge from "./TeamBadge.jsx";

const ORDER = ["E0", "SP1", "I1", "F1", "P1"];

/**
 * Every club in the current season, grouped by domestic league. Clubs that
 * only appear in the Champions League here get their own group.
 */
export default function ClubsDirectory({ clubs, competitions, onOpen }) {
  const names = Object.fromEntries(competitions.map((item) => [item.code, item.name]));
  const groups = new Map();
  for (const club of clubs) {
    const league = club.competitions.find((code) => code !== "UCL") ?? "UCL";
    if (!groups.has(league)) groups.set(league, []);
    groups.get(league).push(club);
  }
  const ordered = [...groups.keys()].sort(
    (a, b) => (ORDER.indexOf(a) + 1 || 99) - (ORDER.indexOf(b) + 1 || 99),
  );

  return ordered.map((code) => (
    <section key={code} className="directory">
      <h2 className="ribbon">
        <span className="ribbon__main">{code === "UCL" ? "Champions League only" : names[code] ?? code}</span>
        <span className="ribbon__tail">{groups.get(code).length} clubs</span>
      </h2>
      <ul className="club-grid">
        {groups.get(code).map((club) => (
          <li key={club.id}>
            <button type="button" className="club-card" onClick={() => onOpen(club.id)}>
              <TeamBadge team={club} size={52} />
              <span className="club-card__name">{club.name}</span>
              <span className="club-card__meta">
                {club.competitions.includes("UCL") && code !== "UCL" && <span className="club-card__ucl">UCL</span>}
                <span>{club.playerCount ? `${club.playerCount} players` : "Squad pending"}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  ));
}
