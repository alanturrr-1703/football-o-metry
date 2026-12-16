package com.footballometry.backend.football;

import com.footballometry.backend.football.FootballModels.CompetitionSummary;
import com.footballometry.backend.football.FootballModels.MatchDetail;
import com.footballometry.backend.football.FootballModels.MatchPage;
import com.footballometry.backend.football.FootballModels.MatchQuery;
import com.footballometry.backend.football.FootballModels.MatchSummary;
import com.footballometry.backend.football.FootballModels.SeasonSummary;
import com.footballometry.backend.football.FootballModels.StandingMatch;
import com.footballometry.backend.football.FootballModels.TeamLogo;
import com.footballometry.backend.football.FootballModels.TeamRef;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

import java.sql.Date;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Time;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

@Repository
public class JdbcFootballRepository implements FootballRepository {

    private static final String MATCH_COLUMNS = """
            m.match_id, m.competition_code, m.competition_name, m.season,
            m.match_date, m.kickoff_time, m.stage, m.status,
            m.home_team, m.away_team, m.home_score, m.away_score,
            m.half_time_home_score, m.half_time_away_score,
            m.penalty_home_score, m.penalty_away_score, m.went_to_extra_time,
            ht.team_id AS home_team_id, ht.logo_image IS NOT NULL AS home_has_logo,
            at.team_id AS away_team_id, at.logo_image IS NOT NULL AS away_has_logo
            """;

    private static final String MATCH_FROM = """
            FROM football.matches m
            LEFT JOIN football.teams ht ON ht.team_name = m.home_team
            LEFT JOIN football.teams at ON at.team_name = m.away_team
            """;

    private final JdbcClient jdbc;

    public JdbcFootballRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    @Override
    public List<CompetitionSummary> competitions() {
        Map<String, String> names = new LinkedHashMap<>();
        Map<String, List<SeasonSummary>> seasons = new HashMap<>();
        jdbc.sql("""
                        SELECT competition_code, max(competition_name) AS competition_name,
                               season, max(season_start_year) AS season_start_year,
                               count(*) AS match_count
                        FROM football.matches
                        GROUP BY competition_code, season
                        ORDER BY competition_code, season_start_year DESC
                        """)
                .query(rs -> {
                    String code = rs.getString("competition_code");
                    names.putIfAbsent(code, rs.getString("competition_name"));
                    seasons.computeIfAbsent(code, key -> new ArrayList<>()).add(new SeasonSummary(
                            rs.getString("season"),
                            rs.getInt("season_start_year"),
                            rs.getLong("match_count")));
                });
        List<CompetitionSummary> result = new ArrayList<>();
        names.forEach((code, name) -> result.add(new CompetitionSummary(code, name, seasons.get(code))));
        result.sort((a, b) -> a.name().compareToIgnoreCase(b.name()));
        return result;
    }

    @Override
    public MatchPage matches(MatchQuery query) {
        StringBuilder where = new StringBuilder(" WHERE true");
        String aliasCte = "";
        Map<String, Object> params = new HashMap<>();
        if (query.competition() != null) {
            where.append(" AND m.competition_code = :competition");
            params.put("competition", query.competition());
        }
        if (query.season() != null) {
            where.append(" AND m.season = :season");
            params.put("season", query.season());
        }
        if (query.teamId() != null) {
            where.append(" AND (ht.team_id = :teamId OR at.team_id = :teamId)");
            params.put("teamId", query.teamId());
        }
        if (query.status() != null) {
            where.append(" AND m.status = :status");
            params.put("status", query.status());
        }
        if (query.team() != null) {
            // Match the canonical name or any former spelling ("Man City").
            where.append("""
                     AND (m.home_team ILIKE :team ESCAPE '\\' OR m.away_team ILIKE :team ESCAPE '\\'
                          OR m.home_team IN (SELECT team_name FROM alias_hits)
                          OR m.away_team IN (SELECT team_name FROM alias_hits))
                    """);
            aliasCte = """
                    WITH alias_hits AS (
                        SELECT t.team_name
                        FROM football.team_aliases a
                        JOIN football.teams t USING (team_id)
                        WHERE a.alias ILIKE :team ESCAPE '\\'
                    )
                    """;
            params.put("team", "%" + escapeLike(query.team()) + "%");
        }

        long total = jdbc.sql(aliasCte + "SELECT count(*) " + MATCH_FROM + where)
                .params(params)
                .query(Long.class)
                .single();

        // Fixtures read naturally soonest-first; everything else newest-first.
        String direction = "scheduled".equals(query.status()) ? "ASC" : "DESC";
        params.put("limit", query.size());
        params.put("offset", (long) query.page() * query.size());
        List<MatchSummary> items = jdbc.sql(aliasCte + "SELECT " + MATCH_COLUMNS + MATCH_FROM + where
                        + " ORDER BY m.match_date " + direction
                        + ", m.kickoff_time " + direction + " NULLS LAST"
                        + ", m.competition_code, m.match_id " + direction
                        + " LIMIT :limit OFFSET :offset")
                .params(params)
                .query((rs, row) -> matchSummary(rs))
                .list();
        return new MatchPage(items, query.page(), query.size(), total);
    }

    @Override
    public Optional<MatchDetail> match(long matchId) {
        // Statistics come from football.match_team_stats via the view that picks
        // the preferred source per match; null values are left out.
        return jdbc.sql("SELECT " + MATCH_COLUMNS
                        + ", " + statsJson("hs") + " AS home_stats"
                        + ", " + statsJson("aws") + " AS away_stats"
                        + ", hs.source_name AS stats_source, hs.source_url AS stats_url"
                        + ", hs.source_license AS stats_license"
                        + ", m.source_name, m.source_url, m.source_license "
                        + MATCH_FROM
                        + " LEFT JOIN football.match_team_stats_preferred hs"
                        + " ON hs.match_id = m.match_id AND hs.side = 'home'"
                        + " LEFT JOIN football.match_team_stats_preferred aws"
                        + " ON aws.match_id = m.match_id AND aws.side = 'away'"
                        + " WHERE m.match_id = :id")
                .param("id", matchId)
                .query((rs, row) -> new MatchDetail(
                        matchSummary(rs),
                        rs.getString("home_stats"),
                        rs.getString("away_stats"),
                        rs.getString("stats_source"),
                        rs.getString("stats_url"),
                        rs.getString("stats_license"),
                        rs.getString("source_name"),
                        rs.getString("source_url"),
                        rs.getString("source_license")))
                .optional();
    }

    private static String statsJson(String alias) {
        return "jsonb_strip_nulls(jsonb_build_object("
                + "'shots', " + alias + ".shots, "
                + "'shots_on_target', " + alias + ".shots_on_target, "
                + "'corners', " + alias + ".corners, "
                + "'fouls', " + alias + ".fouls, "
                + "'offsides', " + alias + ".offsides, "
                + "'yellow_cards', " + alias + ".yellow_cards, "
                + "'red_cards', " + alias + ".red_cards))::text";
    }

    @Override
    public List<StandingMatch> standingMatches(String competition, String season) {
        return jdbc.sql("SELECT " + MATCH_COLUMNS + MATCH_FROM
                        + " WHERE m.competition_code = :competition AND m.season = :season"
                        + " ORDER BY m.match_date, m.match_id")
                .param("competition", competition)
                .param("season", season)
                .query((rs, row) -> {
                    MatchSummary match = matchSummary(rs);
                    return new StandingMatch(match.date(), match.stage(), match.status(),
                            match.home(), match.away(), match.homeScore(), match.awayScore());
                })
                .list();
    }

    @Override
    public Optional<TeamLogo> teamLogo(long teamId) {
        return jdbc.sql("""
                        SELECT logo_image, logo_mime_type, logo_sha256
                        FROM football.teams
                        WHERE team_id = :id AND logo_image IS NOT NULL
                        """)
                .param("id", teamId)
                .query((rs, row) -> new TeamLogo(
                        rs.getBytes("logo_image"),
                        rs.getString("logo_mime_type"),
                        rs.getString("logo_sha256")))
                .optional();
    }

    private static MatchSummary matchSummary(ResultSet rs) throws SQLException {
        Date date = rs.getDate("match_date");
        Time kickoff = rs.getTime("kickoff_time");
        return new MatchSummary(
                rs.getLong("match_id"),
                rs.getString("competition_code"),
                rs.getString("competition_name"),
                rs.getString("season"),
                date.toLocalDate(),
                kickoff == null ? null : kickoff.toLocalTime(),
                blankToNull(rs.getString("stage")),
                rs.getString("status"),
                teamRef(rs, "home_team_id", "home_team", "home_has_logo"),
                teamRef(rs, "away_team_id", "away_team", "away_has_logo"),
                rs.getObject("home_score", Integer.class),
                rs.getObject("away_score", Integer.class),
                rs.getObject("half_time_home_score", Integer.class),
                rs.getObject("half_time_away_score", Integer.class),
                rs.getObject("penalty_home_score", Integer.class),
                rs.getObject("penalty_away_score", Integer.class),
                rs.getBoolean("went_to_extra_time"));
    }

    private static TeamRef teamRef(ResultSet rs, String idColumn, String nameColumn, String logoColumn)
            throws SQLException {
        Long id = rs.getObject(idColumn, Long.class);
        return new TeamRef(id, rs.getString(nameColumn), id != null && rs.getBoolean(logoColumn));
    }

    private static String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value;
    }

    static String escapeLike(String value) {
        return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_");
    }
}
