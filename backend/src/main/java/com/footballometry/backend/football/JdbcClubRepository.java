package com.footballometry.backend.football;

import com.footballometry.backend.football.ClubModels.AlumniPage;
import com.footballometry.backend.football.ClubModels.Alumnus;
import com.footballometry.backend.football.ClubModels.CareerSpell;
import com.footballometry.backend.football.ClubModels.ClubCompetition;
import com.footballometry.backend.football.ClubModels.ClubDetail;
import com.footballometry.backend.football.ClubModels.ClubSummary;
import com.footballometry.backend.football.ClubModels.PlayerPage;
import com.footballometry.backend.football.ClubModels.PlayerPhoto;
import com.footballometry.backend.football.ClubModels.PlayerQuery;
import com.footballometry.backend.football.ClubModels.PlayerSummary;
import com.footballometry.backend.football.FootballModels.TeamRef;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.sql.Date;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

@Repository
public class JdbcClubRepository implements ClubRepository {

    /** Clubs with a match in the season, and the competitions they play in. */
    private static final String SEASON_CLUBS = """
            WITH season_clubs AS (
                SELECT home_team AS team_name, competition_code, competition_name
                FROM football.matches WHERE season = :season
                UNION
                SELECT away_team, competition_code, competition_name
                FROM football.matches WHERE season = :season
            )
            """;

    private static final String PLAYER_SELECT = """
            SELECT p.player_id, p.full_name, p.nationality, p.position, p.date_of_birth,
                   p.shirt_number, p.squad, p.on_loan, p.loan_until, p.role_note,
                   p.current_team_id, p.current_team_name,
                   ct.logo_image IS NOT NULL AS current_has_logo,
                   p.loan_from_team_id, p.loan_from_team_name,
                   lt.logo_image IS NOT NULL AS loan_from_has_logo,
                   p.photo_image IS NOT NULL AS has_photo,
                   p.photo_license, p.photo_attribution, p.photo_source_url,
                   p.wikipedia_title
            """;

    private static final String PLAYER_FROM = """
            FROM football.players p
            LEFT JOIN football.teams ct ON ct.team_id = p.current_team_id
            LEFT JOIN football.teams lt ON lt.team_id = p.loan_from_team_id
            """;

    private static final String POSITION_ORDER =
            "array_position(ARRAY['GK', 'DF', 'MF', 'FW'], p.position) NULLS LAST";

    private final JdbcClient jdbc;

    public JdbcClubRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    @Override
    public Optional<String> latestSeason() {
        return jdbc.sql("""
                        SELECT season FROM football.matches
                        ORDER BY season_start_year DESC LIMIT 1
                        """)
                .query(String.class)
                .optional();
    }

    @Override
    public List<ClubSummary> clubs(String season) {
        return jdbc.sql(SEASON_CLUBS + """
                        SELECT t.team_id, t.team_name, t.logo_image IS NOT NULL AS has_logo,
                               string_agg(DISTINCT c.competition_code, ',' ORDER BY c.competition_code) AS codes,
                               (SELECT count(*) FROM football.players p
                                WHERE p.current_team_id = t.team_id) AS player_count
                        FROM season_clubs c
                        JOIN football.teams t ON t.team_name = c.team_name
                        GROUP BY t.team_id, t.team_name, has_logo
                        ORDER BY t.team_name
                        """)
                .param("season", season)
                .query((rs, row) -> new ClubSummary(
                        rs.getLong("team_id"),
                        rs.getString("team_name"),
                        rs.getBoolean("has_logo"),
                        Arrays.asList(rs.getString("codes").split(",")),
                        rs.getInt("player_count")))
                .list();
    }

    @Override
    public Optional<ClubDetail> club(long teamId) {
        Optional<String> season = jdbc.sql("""
                        SELECT m.season
                        FROM football.matches m
                        JOIN football.teams t ON t.team_name IN (m.home_team, m.away_team)
                        WHERE t.team_id = :id
                        ORDER BY m.season_start_year DESC LIMIT 1
                        """)
                .param("id", teamId)
                .query(String.class)
                .optional();
        if (season.isEmpty()) {
            return Optional.empty();
        }
        List<ClubCompetition> competitions = jdbc.sql(SEASON_CLUBS + """
                        SELECT c.competition_code, max(c.competition_name) AS competition_name
                        FROM season_clubs c
                        JOIN football.teams t ON t.team_name = c.team_name
                        WHERE t.team_id = :id
                        GROUP BY c.competition_code
                        ORDER BY (c.competition_code = 'UCL'), c.competition_code
                        """)
                .param("season", season.get())
                .param("id", teamId)
                .query((rs, row) -> new ClubCompetition(rs.getString(1), rs.getString(2)))
                .list();
        String league = competitions.stream()
                .map(ClubCompetition::code)
                .filter(code -> !"UCL".equals(code))
                .findFirst()
                .orElse(null);
        return jdbc.sql("""
                        SELECT t.team_id, t.team_name, t.logo_image IS NOT NULL AS has_logo,
                               s.wikipedia_title,
                               (SELECT count(*) FILTER (WHERE m.status = 'finished')
                                FROM football.matches m
                                WHERE m.season = :season AND t.team_name IN (m.home_team, m.away_team)) AS played,
                               (SELECT count(*) FILTER (WHERE m.status = 'scheduled')
                                FROM football.matches m
                                WHERE m.season = :season AND t.team_name IN (m.home_team, m.away_team)) AS upcoming,
                               (SELECT count(*) FROM football.players p
                                WHERE p.current_team_id = t.team_id) AS player_count
                        FROM football.teams t
                        LEFT JOIN football.team_sources s ON s.team_id = t.team_id
                        WHERE t.team_id = :id
                        """)
                .param("season", season.get())
                .param("id", teamId)
                .query((rs, row) -> new ClubDetail(
                        rs.getLong("team_id"),
                        rs.getString("team_name"),
                        rs.getBoolean("has_logo"),
                        season.get(),
                        competitions,
                        league,
                        rs.getInt("played"),
                        rs.getInt("upcoming"),
                        rs.getInt("player_count"),
                        wikipediaUrl(rs.getString("wikipedia_title"))))
                .optional();
    }

    @Override
    public List<PlayerSummary> players(long teamId) {
        return jdbc.sql(PLAYER_SELECT + PLAYER_FROM
                        + " WHERE p.current_team_id = :id OR p.loan_from_team_id = :id"
                        + " ORDER BY " + POSITION_ORDER + ", p.shirt_number NULLS LAST, p.full_name")
                .param("id", teamId)
                .query((rs, row) -> playerSummary(rs))
                .list();
    }

    @Override
    public Optional<PlayerPhoto> playerPhoto(long playerId) {
        return jdbc.sql("""
                        SELECT photo_image, photo_mime_type, photo_sha256
                        FROM football.players
                        WHERE player_id = :id AND photo_image IS NOT NULL
                        """)
                .param("id", playerId)
                .query((rs, row) -> new PlayerPhoto(
                        rs.getBytes(1), rs.getString(2), rs.getString(3)))
                .optional();
    }

    @Override
    public PlayerPage players(PlayerQuery query) {
        StringBuilder where = new StringBuilder(" WHERE true");
        Map<String, Object> params = new HashMap<>();
        if (query.text() != null) {
            // Accent-insensitive match on the player's name or current club.
            where.append(" AND (unaccent(p.full_name) ILIKE unaccent(:text) ESCAPE '\\'"
                    + " OR unaccent(p.current_team_name) ILIKE unaccent(:text) ESCAPE '\\')");
            params.put("text", "%" + query.text().replace("\\", "\\\\")
                    .replace("%", "\\%").replace("_", "\\_") + "%");
        }
        if (query.teamId() != null) {
            where.append(" AND (p.current_team_id = :teamId OR p.loan_from_team_id = :teamId)");
            params.put("teamId", query.teamId());
        }
        if (query.position() != null) {
            where.append(" AND p.position = :position");
            params.put("position", query.position());
        }
        if (query.onLoan() != null) {
            where.append(" AND p.on_loan = :onLoan");
            params.put("onLoan", query.onLoan());
        }
        if ("current".equals(query.status())) {
            where.append(" AND p.squad <> 'former'");
        } else if ("former".equals(query.status())) {
            where.append(" AND p.squad = 'former'");
        }
        long total = jdbc.sql("SELECT count(*) " + PLAYER_FROM + where)
                .params(params)
                .query(Long.class)
                .single();
        params.put("limit", query.size());
        params.put("offset", (long) query.page() * query.size());
        // Players with photos first reads better on the landing page; then by name.
        List<PlayerSummary> items = jdbc.sql(PLAYER_SELECT + PLAYER_FROM + where
                        + " ORDER BY (p.photo_image IS NULL), unaccent(p.full_name), p.player_id"
                        + " LIMIT :limit OFFSET :offset")
                .params(params)
                .query((rs, row) -> playerSummary(rs))
                .list();
        return new PlayerPage(items, query.page(), query.size(), total);
    }

    @Override
    public Optional<PlayerSummary> player(long playerId) {
        return jdbc.sql(PLAYER_SELECT + PLAYER_FROM + " WHERE p.player_id = :id")
                .param("id", playerId)
                .query((rs, row) -> playerSummary(rs))
                .optional();
    }

    @Override
    public List<CareerSpell> career(long playerId) {
        return jdbc.sql("""
                        SELECT c.team_id, c.team_name, t.logo_image IS NOT NULL AS has_logo,
                               c.start_year, c.end_year, c.on_loan
                        FROM football.player_career c
                        LEFT JOIN football.teams t ON t.team_id = c.team_id
                        WHERE c.player_id = :id
                        ORDER BY c.start_year NULLS FIRST, c.end_year NULLS LAST, c.team_name
                        """)
                .param("id", playerId)
                .query((rs, row) -> new CareerSpell(
                        new TeamRef(rs.getObject("team_id", Long.class), rs.getString("team_name"),
                                rs.getBoolean("has_logo")),
                        rs.getObject("start_year", Integer.class),
                        rs.getObject("end_year", Integer.class),
                        rs.getBoolean("on_loan")))
                .list();
    }

    @Override
    public AlumniPage alumni(long teamId, int page, int size) {
        String spells = """
                WITH spells AS (
                    SELECT c.player_id, min(c.start_year) AS from_year,
                           CASE WHEN bool_or(c.end_year IS NULL) THEN NULL ELSE max(c.end_year) END AS to_year
                    FROM football.player_career c
                    JOIN football.players p ON p.player_id = c.player_id
                    WHERE c.team_id = :id
                      AND p.current_team_id IS DISTINCT FROM :id
                      AND p.loan_from_team_id IS DISTINCT FROM :id
                    GROUP BY c.player_id
                )
                """;
        long total = jdbc.sql(spells + "SELECT count(*) FROM spells")
                .param("id", teamId)
                .query(Long.class)
                .single();
        List<Alumnus> items = jdbc.sql(spells + PLAYER_SELECT + ", s.from_year, s.to_year " + PLAYER_FROM
                        + " JOIN spells s ON s.player_id = p.player_id"
                        + " ORDER BY s.to_year DESC NULLS LAST, s.from_year DESC NULLS LAST, p.full_name"
                        + " LIMIT :limit OFFSET :offset")
                .param("id", teamId)
                .param("limit", size)
                .param("offset", (long) page * size)
                .query((rs, row) -> new Alumnus(
                        playerSummary(rs),
                        rs.getObject("from_year", Integer.class),
                        rs.getObject("to_year", Integer.class)))
                .list();
        return new AlumniPage(items, page, size, total);
    }

    private static PlayerSummary playerSummary(ResultSet rs) throws SQLException {
        Date born = rs.getDate("date_of_birth");
        int number = rs.getInt("shirt_number");
        boolean hasNumber = !rs.wasNull();
        String loanFromName = rs.getString("loan_from_team_name");
        return new PlayerSummary(
                rs.getLong("player_id"),
                rs.getString("full_name"),
                rs.getString("nationality"),
                rs.getString("position"),
                born == null ? null : born.toLocalDate(),
                hasNumber ? number : null,
                rs.getString("squad"),
                rs.getString("current_team_name") == null ? null
                        : new TeamRef(rs.getObject("current_team_id", Long.class),
                        rs.getString("current_team_name"), rs.getBoolean("current_has_logo")),
                rs.getBoolean("on_loan"),
                loanFromName == null ? null : new TeamRef(rs.getObject("loan_from_team_id", Long.class),
                        loanFromName, rs.getBoolean("loan_from_has_logo")),
                rs.getString("loan_until"),
                rs.getString("role_note"),
                rs.getBoolean("has_photo"),
                rs.getString("photo_license"),
                rs.getString("photo_attribution"),
                rs.getString("photo_source_url"),
                wikipediaUrl(rs.getString("wikipedia_title")));
    }

    private static String wikipediaUrl(String title) {
        if (title == null) {
            return null;
        }
        return "https://en.wikipedia.org/wiki/"
                + URLEncoder.encode(title.replace(' ', '_'), StandardCharsets.UTF_8).replace("+", "%20");
    }
}
