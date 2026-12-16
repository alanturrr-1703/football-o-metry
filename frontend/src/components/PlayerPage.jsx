import { useApi } from "../useApi.js";
import Career from "./Career.jsx";
import PlayerCard, { ClubLink, POSITION_NAMES, Portrait, age } from "./PlayerCard.jsx";

function formatBirth(date) {
  if (!date) return null;
  return new Date(`${date}T00:00:00`).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
}

export default function PlayerPage({ playerId, onPlayer, onClub, onBack }) {
  const { data: player, error } = useApi(`/api/players/${playerId}`);
  const clubId = player?.current?.id;
  const squad = useApi(clubId ? `/api/clubs/${clubId}/players` : null);
  const career = useApi(`/api/players/${playerId}/career`);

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
