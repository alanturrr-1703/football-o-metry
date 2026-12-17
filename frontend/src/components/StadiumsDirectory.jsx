import { useMemo, useState } from "react";
import TeamBadge from "./TeamBadge.jsx";
import { useApi } from "../useApi.js";

const year = (iso) => (iso ? iso.slice(0, 4) : null);
const fold = (text) => (text ?? "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");

/** Every club's home ground, the modelled stadiums first. */
export default function StadiumsDirectory({ onOpen }) {
  const stadiums = useApi("/api/stadiums");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState("capacity");
  const list = useMemo(() => {
    const needle = fold(query.trim());
    const rows = (stadiums.data ?? []).filter((s) => !needle
      || [s.name, s.city, s.team?.name].some((value) => fold(value).includes(needle)));
    rows.sort((a, b) => Number(b.hasModel) - Number(a.hasModel)
      || (sort === "name" ? a.name.localeCompare(b.name) : (b.capacity ?? 0) - (a.capacity ?? 0)));
    return rows;
  }, [stadiums.data, query, sort]);

  if (stadiums.loading && !stadiums.data) return <p className="muted">Loading stadiums…</p>;
  if (stadiums.error) return <p className="error banner">{stadiums.error}</p>;
  if (!stadiums.data?.length) return <p className="empty">No stadiums imported yet.</p>;

  return (
    <section className="stadiums-directory">
      <div className="season__bar">
        <label className="season__select alltime__search">
          <span className="caps">Ground, city or club</span>
          <input type="search" value={query} placeholder="Search" onChange={(event) => setQuery(event.target.value)} />
        </label>
        <div className="segmented" role="group" aria-label="Sort">
          {[["capacity", "Capacity"], ["name", "Name"]].map(([value, label]) => (
            <button key={value} type="button" className={sort === value ? "is-active" : ""} aria-pressed={sort === value} onClick={() => setSort(value)}>
              {label}
            </button>
          ))}
        </div>
      </div>
      <p className="muted season__count">{list.length} {list.length === 1 ? "ground" : "grounds"}</p>
      <ul className="home__grid stadiums">
        {list.map((s) => (
          <li key={s.slug}>
            <button type="button" className={`home__card stadium-card ${s.hasModel ? "stadium-card--model" : ""}`} onClick={() => onOpen(s.slug)}>
              <span className="home__title">{[s.city, s.team?.name].filter(Boolean).join(" · ")}</span>
              <span className="stadium-card__name">
                {s.team && <TeamBadge team={s.team} size={30} />}
                {s.name}
              </span>
              <dl className="stadium-card__facts">
                {s.opened && <div><dt>Opened</dt><dd>{year(s.opened)}</dd></div>}
                {s.capacity && <div><dt>Capacity</dt><dd>{s.capacity.toLocaleString("en-GB")}</dd></div>}
                {s.averageAttendance && <div><dt>Average crowd {s.latestSeason}</dt><dd>{s.averageAttendance.toLocaleString("en-GB")}</dd></div>}
              </dl>
              {s.hasModel && (
                <span className="home__text">
                  A 3D model with a retractable roof and pitch, every season since 1996/97, line-ups and touch maps.
                </span>
              )}
              <span className="home__open">Open →</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
