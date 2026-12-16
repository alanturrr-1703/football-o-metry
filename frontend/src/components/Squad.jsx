import PlayerCard from "./PlayerCard.jsx";

const POSITIONS = [
  ["GK", "Goalkeepers"],
  ["DF", "Defenders"],
  ["MF", "Midfielders"],
  ["FW", "Forwards"],
  [null, "Position not listed"],
];

function PositionGroups({ players, onPlayer, onClub }) {
  return POSITIONS.map(([code, label]) => {
    const group = players.filter((player) => (player.position ?? null) === code);
    if (!group.length) return null;
    return (
      <section key={label} className="squad-group">
        <h4 className="squad-group__title">{label}<span>{group.length}</span></h4>
        <ul className="player-grid">
          {group.map((player) => <PlayerCard key={player.id} player={player} onPlayer={onPlayer} onClub={onClub} />)}
        </ul>
      </section>
    );
  });
}

export default function Squad({ players, clubId, onPlayer, onClub }) {
  const here = players.filter((player) => player.current?.id === clubId);
  const firstTeam = here.filter((player) => player.squad === "first_team");
  const academy = here.filter((player) => player.squad === "academy");
  const outOnLoan = players.filter((player) => player.current?.id !== clubId);
  const credited = players.filter((player) => player.hasPhoto);

  if (!players.length) {
    return <p className="empty">No squad on record for this club yet.</p>;
  }
  return (
    <div className="squad">
      <h3 className="ribbon ribbon--small">
        <span className="ribbon__main">First team</span>
        <span className="ribbon__tail">{firstTeam.length} players</span>
      </h3>
      <PositionGroups players={firstTeam} onPlayer={onPlayer} onClub={onClub} />

      {academy.length > 0 && (
        <>
          <h3 className="ribbon ribbon--small">
            <span className="ribbon__main">Academy &amp; reserves</span>
            <span className="ribbon__tail">{academy.length} players</span>
          </h3>
          <ul className="player-grid">
            {academy.map((player) => <PlayerCard key={player.id} player={player} onPlayer={onPlayer} onClub={onClub} />)}
          </ul>
        </>
      )}

      {outOnLoan.length > 0 && (
        <>
          <h3 className="ribbon ribbon--small">
            <span className="ribbon__main">Out on loan</span>
            <span className="ribbon__tail">{outOnLoan.length} players</span>
          </h3>
          <ul className="player-grid">
            {outOnLoan.map((player) => <PlayerCard key={player.id} player={player} showClub showNumber={false} onPlayer={onPlayer} onClub={onClub} />)}
          </ul>
        </>
      )}

      {credited.length > 0 && (
        <details className="credits">
          <summary>Photo credits ({credited.length})</summary>
          <ul>
            {credited.map((player) => (
              <li key={player.id}>
                {player.name}: {player.photoAttribution}, {player.photoLicense}
                {player.photoSourceUrl && (
                  <> · <a href={player.photoSourceUrl} target="_blank" rel="noreferrer">Wikimedia Commons</a></>
                )}
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className="footnote-plain">
        Squads from each club&apos;s English Wikipedia article (CC BY-SA 4.0); photos from Wikimedia Commons,
        credited above. Dates of birth from Wikidata.
      </p>
    </div>
  );
}
