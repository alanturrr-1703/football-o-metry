import TeamBadge from "./TeamBadge.jsx";

/**
 * Zone stripes, chosen per table shape. Labels are deliberately generic
 * ("Top four") because qualification rules changed across eras.
 */
function zonesFor(phaseName, groupCount, rowCount) {
  if (phaseName === "League" && groupCount === 1 && rowCount === 36) {
    return [
      { from: 1, to: 8, kind: "top", label: "Round of 16" },
      { from: 9, to: 24, kind: "mid", label: "Knockout play-offs" },
    ];
  }
  if (phaseName !== "League") {
    return [{ from: 1, to: 2, kind: "top", label: "Advance" }];
  }
  return [
    { from: 1, to: 4, kind: "top", label: "Top four" },
    { from: rowCount - 2, to: rowCount, kind: "low", label: "Bottom three" },
  ];
}

function zoneOf(position, zones) {
  return zones.find((zone) => position >= zone.from && position <= zone.to)?.kind ?? "";
}

function Table({ title, rows, zones, compact, onTeam, highlightId }) {
  return (
    <section className={`board ${compact ? "board--compact" : ""}`}>
      {title && (
        <header className="board__head">
          <span>{title}</span>
        </header>
      )}
      <div className="board__scroll">
        <table className="standings">
          <thead>
            <tr>
              <th scope="col" className="num">Pos</th>
              <th scope="col">Club</th>
              <th scope="col" className="num" title="Played">P</th>
              <th scope="col" className="num" title="Won">W</th>
              <th scope="col" className="num" title="Drawn">D</th>
              <th scope="col" className="num" title="Lost">L</th>
              {!compact && <th scope="col" className="num hide-sm" title="Goals for">GF</th>}
              {!compact && <th scope="col" className="num hide-sm" title="Goals against">GA</th>}
              <th scope="col" className="num" title="Goal difference">GD</th>
              <th scope="col" className="num" title="Points">Pts</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.team.name} className={`zone-${zoneOf(row.position, zones)} ${row.team.id && row.team.id === highlightId ? "is-highlight" : ""}`}>
                <td className="num pos">{row.position}</td>
                <td>
                  <button type="button" className="team-link" onClick={() => onTeam(row.team.name, row.team.id)}>
                    <TeamBadge team={row.team} size={compact ? 22 : 28} />
                    <span>{row.team.name}</span>
                  </button>
                </td>
                <td className="num">{row.played}</td>
                <td className="num">{row.won}</td>
                <td className="num">{row.drawn}</td>
                <td className="num">{row.lost}</td>
                {!compact && <td className="num hide-sm">{row.goalsFor}</td>}
                {!compact && <td className="num hide-sm">{row.goalsAgainst}</td>}
                <td className="num">{row.goalDifference > 0 ? `+${row.goalDifference}` : row.goalDifference}</td>
                <td className="num pts">{row.points}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function Standings({ phases, competitionName, season, onTeam, highlightId }) {
  return phases.map((phase) => {
    const grouped = phase.groups.length > 1;
    const zones = zonesFor(phase.name, phase.groups.length, phase.groups[0]?.rows.length ?? 0);
    return (
      <section key={phase.name} className="phase">
        <h2 className="ribbon">
          <span className="ribbon__main">{competitionName}</span>
          <span className="ribbon__tail">{season} · {phase.name === "League" && !grouped ? "League table" : phase.name}</span>
        </h2>
        <div className={grouped ? "group-grid" : ""}>
          {phase.groups.map((group) => (
            <Table
              key={group.name ?? "table"}
              title={group.name}
              rows={group.rows}
              zones={zones}
              compact={grouped}
              onTeam={onTeam}
              highlightId={highlightId}
            />
          ))}
        </div>
        <ul className="legend">
          {zones.map((zone) => (
            <li key={zone.label}><span className={`swatch swatch--${zone.kind}`} />{zone.label}</li>
          ))}
        </ul>
      </section>
    );
  });
}
