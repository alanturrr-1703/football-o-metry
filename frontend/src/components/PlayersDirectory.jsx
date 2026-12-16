import { useEffect, useState } from "react";
import { useApi } from "../useApi.js";
import { numberFormat } from "../format.js";
import PlayerCard from "./PlayerCard.jsx";

const PAGE_SIZE = 48;
const POSITIONS = [["", "All"], ["GK", "GK"], ["DF", "DF"], ["MF", "MF"], ["FW", "FW"]];
const LOAN = [["", "All"], ["true", "On loan"], ["false", "Permanent"]];
const STATUS = [["current", "Current squads"], ["former", "Former"], ["", "All"]];

/** Every player at every club, searchable by name or club. */
export default function PlayersDirectory({ filters, onFilters, onPlayer, onClub, searchRef }) {
  const { q, pos, loan, pclub, ppage, pstatus } = filters;
  const [text, setText] = useState(q);
  const clubs = useApi("/api/clubs");

  useEffect(() => {
    const timer = setTimeout(() => {
      if (text.trim() !== q) onFilters({ q: text.trim(), ppage: 0 });
    }, 250);
    return () => clearTimeout(timer);
  }, [text, q, onFilters]);

  const players = useApi("/api/players", {
    q, position: pos, onLoan: loan, status: pstatus, teamId: pclub || undefined, page: ppage, size: PAGE_SIZE,
  });
  const total = players.data?.total ?? 0;
  const lastPage = Math.max(0, Math.ceil(total / PAGE_SIZE) - 1);

  return (
    <>
      <section className="filters filters--inline" aria-label="Player filters">
        <label className="filters__search">
          <span>Player or club</span>
          <input
            ref={searchRef}
            type="search"
            placeholder="e.g. Saka, Ødegaard, Benfica"
            value={text}
            maxLength={100}
            onChange={(event) => setText(event.target.value)}
          />
          <kbd className="filters__kbd" aria-hidden="true">/</kbd>
        </label>
        <label>
          <span>Club</span>
          <select value={pclub || ""} onChange={(event) => onFilters({ pclub: Number(event.target.value) || null, ppage: 0 })}>
            <option value="">All clubs</option>
            {(clubs.data ?? []).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </label>
        <div className="segmented" role="group" aria-label="Status">
          {STATUS.map(([value, label]) => (
            <button key={value || "all"} type="button" className={pstatus === value ? "is-active" : ""}
              aria-pressed={pstatus === value} onClick={() => onFilters({ pstatus: value, ppage: 0 })}>{label}</button>
          ))}
        </div>
        <div className="segmented" role="group" aria-label="Position">
          {POSITIONS.map(([value, label]) => (
            <button key={value || "all"} type="button" className={pos === value ? "is-active" : ""}
              aria-pressed={pos === value} onClick={() => onFilters({ pos: value, ppage: 0 })}>{label}</button>
          ))}
        </div>
        <div className="segmented" role="group" aria-label="Contract">
          {LOAN.map(([value, label]) => (
            <button key={value || "all"} type="button" className={loan === value ? "is-active" : ""}
              aria-pressed={loan === value} onClick={() => onFilters({ loan: value, ppage: 0 })}>{label}</button>
          ))}
        </div>
      </section>

      <div className="content-inner">
        <div className="summary">
          <span>
            {players.loading && !players.data
              ? "Querying…"
              : `${numberFormat.format(total ? ppage * PAGE_SIZE + 1 : 0)}–${numberFormat.format(Math.min(total, (ppage + 1) * PAGE_SIZE))} of ${numberFormat.format(total)} players`}
          </span>
        </div>
        {players.error && <p className="error banner">{players.error}</p>}
        {players.data && players.data.items.length === 0 && <p className="empty">No players match.</p>}
        {players.data && (
          <ul className={`player-grid ${players.loading ? "is-stale" : ""}`}>
            {players.data.items.map((player) => (
              <PlayerCard key={player.id} player={player} showClub showNumber={false} onPlayer={onPlayer} onClub={onClub} />
            ))}
          </ul>
        )}
        {total > PAGE_SIZE && (
          <nav className="pager" aria-label="Pages">
            <button type="button" disabled={ppage === 0} onClick={() => onFilters({ ppage: ppage - 1 })}>‹ Previous</button>
            <span>Page {ppage + 1} of {lastPage + 1}</span>
            <button type="button" disabled={ppage >= lastPage} onClick={() => onFilters({ ppage: ppage + 1 })}>Next ›</button>
          </nav>
        )}
        <p className="footnote-plain">
          Squads from English Wikipedia (CC BY-SA 4.0) · photos from Wikimedia Commons, credited on each player page.
        </p>
      </div>
    </>
  );
}
