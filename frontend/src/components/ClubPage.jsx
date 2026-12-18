import { useState } from "react";
import { useApi } from "../useApi.js";
import PlayerCard from "./PlayerCard.jsx";
import MatchList from "./MatchList.jsx";
import Standings from "./Standings.jsx";
import Squad from "./Squad.jsx";
import TeamBadge from "./TeamBadge.jsx";

const TABS = [
  ["fixtures", "Fixtures"],
  ["table", "Table"],
  ["squad", "Squad"],
  ["former", "Former players"],
];

const ALUMNI_PAGE = 48;

function FormerPlayers({ clubId, onPlayer, onClub }) {
  const [page, setPage] = useState(0);
  const alumni = useApi(`/api/clubs/${clubId}/former`, { page, size: ALUMNI_PAGE });
  if (alumni.error) return <p className="error banner">{alumni.error}</p>;
  if (!alumni.data) return <p className="muted">Loading former players…</p>;
  const { items, total } = alumni.data;
  const lastPage = Math.max(0, Math.ceil(total / ALUMNI_PAGE) - 1);
  if (!total) return <p className="empty">No former players on record.</p>;
  return (
    <>
      <h3 className="ribbon ribbon--small">
        <span className="ribbon__main">Former players since 1996</span>
        <span className="ribbon__tail">{total} players · most recent first</span>
      </h3>
      <ul className={`player-grid ${alumni.loading ? "is-stale" : ""}`}>
        {items.map(({ player, fromYear, toYear }) => (
          <PlayerCard
            key={player.id}
            player={player}
            showClub
            showNumber={false}
            spell={`Here ${fromYear ?? "?"}${toYear === fromYear ? "" : `–${toYear ?? ""}`}`}
            onPlayer={onPlayer}
            onClub={onClub}
          />
        ))}
      </ul>
      {total > ALUMNI_PAGE && (
        <nav className="pager" aria-label="Pages">
          <button type="button" disabled={page === 0} onClick={() => setPage(page - 1)}>‹ Previous</button>
          <span>Page {page + 1} of {lastPage + 1}</span>
          <button type="button" disabled={page >= lastPage} onClick={() => setPage(page + 1)}>Next ›</button>
        </nav>
      )}
      <p className="footnote-plain">From Wikidata club histories (CC0); men with an English Wikipedia article.</p>
    </>
  );
}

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
      {tab === "former" && <FormerPlayers clubId={data.id} onPlayer={onPlayer} onClub={onClub} />}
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
