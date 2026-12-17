import { useApi } from "../useApi.js";
import { numberFormat } from "../format.js";

function count(value) {
  return value === undefined || value === null ? "…" : numberFormat.format(value);
}

/** A plain overview of what the app holds, with a way into each section. */
export default function Home({ coverage, competitions, onOpen }) {
  const clubs = useApi("/api/clubs");
  const current = useApi("/api/players", { status: "current", size: 1 });
  const former = useApi("/api/players", { status: "former", size: 1 });
  const stadiums = useApi("/api/stadiums");
  const seasons = coverage
    ? `${coverage.first}/${String(coverage.first + 1).slice(2)} – ${coverage.last}/${String(coverage.last + 1).slice(2)}`
    : "…";

  const sections = [
    {
      view: "matches",
      title: "Matches",
      figure: count(coverage?.matches),
      unit: "matches",
      text: `Every result and fixture since ${coverage?.first ?? "1996"}, with half-time scores, penalties and team statistics where recorded.`,
    },
    {
      view: "standings",
      title: "Standings",
      figure: count(competitions.length || null),
      unit: "competitions",
      text: "League tables for every season, Champions League groups and the league phase, computed from the results.",
    },
    {
      view: "clubs",
      title: "Clubs",
      figure: count(clubs.data?.length),
      unit: "clubs this season",
      text: "A page for each club: fixtures and results, its table, the current squad and former players.",
    },
    {
      view: "players",
      title: "Players",
      figure: count(current.data && former.data ? current.data.total + former.data.total : null),
      unit: "players",
      text: `${count(current.data?.total)} in current squads and ${count(former.data?.total)} former players, with loans and club careers.`,
    },
    {
      view: "stadiums",
      title: "Stadiums",
      figure: count(stadiums.data?.length),
      unit: stadiums.data?.length === 1 ? "stadium" : "stadiums",
      text: "The Estadio Santiago Bernabéu in 3D, with its retractable roof and pitch, Real Madrid's current squad and season, and touch maps from StatsBomb event data.",
    },
  ];

  return (
    <div className="home">
      <dl className="coverage">
        <div><dt>Matches</dt><dd>{count(coverage?.matches)}</dd></div>
        <div><dt>Competitions</dt><dd>{coverage?.competitions ?? "…"}</dd></div>
        <div><dt>Seasons</dt><dd>{seasons}</dd></div>
        <div><dt>Players</dt><dd>{sections[3].figure}</dd></div>
      </dl>

      <ul className="home__grid">
        {sections.map((section) => (
          <li key={section.view}>
            <button type="button" className="home__card" onClick={() => onOpen(section.view)}>
              <span className="home__title">{section.title}</span>
              <span className="home__figure">{section.figure}<small>{section.unit}</small></span>
              <span className="home__text">{section.text}</span>
              <span className="home__open">Open →</span>
            </button>
          </li>
        ))}
      </ul>

      <section className="home__competitions">
        <h2 className="ribbon ribbon--small">
          <span className="ribbon__main">Competitions covered</span>
        </h2>
        <ul>
          {competitions.map((item) => (
            <li key={item.code}>
              <span>{item.name}</span>
              <span className="home__range">
                {item.seasons.at(-1)?.season} – {item.seasons[0]?.season}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
