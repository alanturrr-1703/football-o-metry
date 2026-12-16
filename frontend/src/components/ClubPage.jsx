import { useApi } from "../useApi.js";
import MatchList from "./MatchList.jsx";
import Standings from "./Standings.jsx";
import Squad from "./Squad.jsx";
import TeamBadge from "./TeamBadge.jsx";

const TABS = [
  ["fixtures", "Fixtures"],
  ["table", "Table"],
  ["squad", "Squad"],
];

function Fixtures({ club, onSelect }) {
  const upcoming = useApi("/api/matches", { teamId: club.id, season: club.season, status: "scheduled", size: 100 });
  const results = useApi("/api/matches", { teamId: club.id, season: club.season, status: "finished", size: 100 });
  return (
    <>
      <h3 className="ribbon">
        <span className="ribbon__main">Upcoming</span>
        <span className="ribbon__tail">{upcoming.data?.total ?? "…"} scheduled</span>
      </h3>
      {upcoming.data?.items.length
        ? <MatchList matches={upcoming.data.items} showCompetition onSelect={onSelect} />
        : !upcoming.loading && <p className="empty">No scheduled matches.</p>}
      <h3 className="ribbon">
        <span className="ribbon__main">Results</span>
        <span className="ribbon__tail">{results.data?.total ?? "…"} played</span>
      </h3>
      {results.data?.items.length
        ? <MatchList matches={results.data.items} showCompetition onSelect={onSelect} />
        : !results.loading && <p className="empty">No results yet this season.</p>}
    </>
  );
}

function CompetitionTable({ competition, season, clubId, onClub }) {
  const standings = useApi("/api/standings", { competition: competition.code, season });
  if (standings.loading) return <p className="muted">Computing standings…</p>;
  if (standings.error) return <p className="error banner">{standings.error}</p>;
  if (!standings.data?.length) return null;
  // For group-stage seasons, show only this club's group.
  const phases = standings.data
    .map((phase) => ({
      ...phase,
      groups: phase.groups.filter((group) => group.rows.some((row) => row.team.id === clubId)),
    }))
    .filter((phase) => phase.groups.length);
  return (
    <Standings
      phases={phases}
      competitionName={competition.name}
      season={season}
      highlightId={clubId}
      onTeam={(name, id) => id && onClub(id)}
    />
  );
}

export default function ClubPage({ clubId, tab, onTab, onClub, onPlayer, onSelect, onBack }) {
  const club = useApi(`/api/clubs/${clubId}`);
  const players = useApi(tab === "squad" ? `/api/clubs/${clubId}/players` : null);
  const data = club.data;

  if (club.error) return <p className="error banner">{club.error}</p>;
  if (!data) return <p className="muted">Loading club…</p>;

  return (
    <article className="club">
      <button type="button" className="back" onClick={onBack}>← All clubs</button>
      <header className="club__head">
        <TeamBadge team={data} size={96} />
        <div className="club__title">
          <h2>{data.name}</h2>
          <p>{data.competitions.map((item) => item.name).join(" · ")} · {data.season}</p>
        </div>
        <dl className="club__figures">
          <div><dt>Played</dt><dd>{data.played}</dd></div>
          <div><dt>To play</dt><dd>{data.upcoming}</dd></div>
          <div><dt>Squad</dt><dd>{data.playerCount || "—"}</dd></div>
        </dl>
      </header>

      <nav className="subtabs" aria-label="Club sections">
        {TABS.map(([value, label]) => (
          <button
            key={value}
            type="button"
            className={tab === value ? "is-active" : ""}
            aria-pressed={tab === value}
            onClick={() => onTab(value)}
          >
            {label}
          </button>
        ))}
        {data.wikipediaUrl && (
          <a className="subtabs__ext" href={data.wikipediaUrl} target="_blank" rel="noreferrer">Wikipedia ↗</a>
        )}
      </nav>

      {tab === "fixtures" && <Fixtures club={data} onSelect={onSelect} />}
      {tab === "table" && (
        data.competitions.length
          ? data.competitions.map((competition) => (
            <CompetitionTable
              key={competition.code}
              competition={competition}
              season={data.season}
              clubId={data.id}
              onClub={onClub}
            />
          ))
          : <p className="empty">No competitions this season.</p>
      )}
      {tab === "squad" && (
        players.error
          ? <p className="error banner">{players.error}</p>
          : players.data
            ? <Squad players={players.data} clubId={data.id} onPlayer={onPlayer} onClub={onClub} />
            : <p className="muted">Loading squad…</p>
      )}
    </article>
  );
}
