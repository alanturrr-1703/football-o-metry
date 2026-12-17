package com.footballometry.backend.football;

import com.footballometry.backend.football.FootballModels.TeamRef;
import com.footballometry.backend.football.MatchStatsModels.FixtureDetail;
import com.footballometry.backend.football.MatchStatsModels.LineupPlayer;
import com.footballometry.backend.football.MatchStatsModels.LineupSide;
import com.footballometry.backend.football.MatchStatsModels.MatchEvent;
import com.footballometry.backend.football.MatchStatsModels.PlayerMatchLine;
import com.footballometry.backend.football.MatchStatsModels.PlayerNumbers;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Optional;

@Repository
public class JdbcMatchStatsRepository implements MatchStatsRepository {

    private static final String NUMBERS = """
            s.started, s.captain, s.minutes, s.position, s.shirt_number, s.rating, s.goals, s.assists, s.shots_total,
            s.shots_on, s.passes_total, s.passes_key, s.pass_accuracy, s.tackles, s.interceptions, s.blocks,
            s.duels_total, s.duels_won, s.dribbles_attempts, s.dribbles_success, s.fouls_drawn, s.fouls_committed,
            s.offsides, s.yellow_cards, s.red_cards, s.saves, s.goals_conceded, s.penalties_scored,
            s.penalties_missed
            """;

    private final JdbcClient jdbc;

    public JdbcMatchStatsRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    private static Integer integer(ResultSet rs, String column) throws SQLException {
        return rs.getObject(column, Integer.class);
    }

    private static PlayerNumbers numbers(ResultSet rs) throws SQLException {
        return new PlayerNumbers(rs.getBoolean("started"), rs.getBoolean("captain"), integer(rs, "minutes"),
                rs.getString("position"), integer(rs, "shirt_number"), rs.getBigDecimal("rating"), rs.getInt("goals"),
                rs.getInt("assists"), integer(rs, "shots_total"), integer(rs, "shots_on"), integer(rs, "passes_total"),
                integer(rs, "passes_key"), integer(rs, "pass_accuracy"), integer(rs, "tackles"),
                integer(rs, "interceptions"), integer(rs, "blocks"), integer(rs, "duels_total"),
                integer(rs, "duels_won"), integer(rs, "dribbles_attempts"), integer(rs, "dribbles_success"),
                integer(rs, "fouls_drawn"), integer(rs, "fouls_committed"), integer(rs, "offsides"),
                rs.getInt("yellow_cards"), rs.getInt("red_cards"), integer(rs, "saves"),
                integer(rs, "goals_conceded"), integer(rs, "penalties_scored"), integer(rs, "penalties_missed"));
    }

    @Override
    public List<PlayerMatchLine> playerMatches(long playerId) {
        return jdbc.sql("""
                        SELECT f.fixture_id, f.kickoff, f.season, f.league_name, f.round, f.match_id,
                               f.home_api_team_id = s.api_team_id AS home,
                               CASE WHEN f.home_api_team_id = s.api_team_id THEN f.away_name ELSE f.home_name END
                                 AS opponent,
                               CASE WHEN f.home_api_team_id = s.api_team_id THEN f.home_goals ELSE f.away_goals END
                                 AS team_goals,
                               CASE WHEN f.home_api_team_id = s.api_team_id THEN f.away_goals ELSE f.home_goals END
                                 AS opponent_goals,
                               t.team_id, coalesce(t.team_name, at.api_name) AS team_name,
                               t.logo_image IS NOT NULL AS has_logo,
                        """ + NUMBERS + """
                        FROM football.api_players ap
                        JOIN football.player_match_stats s ON s.api_player_id = ap.api_player_id
                        JOIN football.api_fixtures f ON f.fixture_id = s.fixture_id
                        LEFT JOIN football.api_teams at ON at.api_team_id = s.api_team_id
                        LEFT JOIN football.teams t ON t.team_id = at.team_id
                        WHERE ap.player_id = :id
                        ORDER BY f.kickoff DESC
                        """)
                .param("id", playerId)
                .query((rs, n) -> new PlayerMatchLine(rs.getInt("fixture_id"),
                        rs.getObject("kickoff", OffsetDateTime.class), rs.getString("season"),
                        rs.getString("league_name"), rs.getString("round"),
                        new TeamRef(rs.getObject("team_id", Long.class), rs.getString("team_name"),
                                rs.getBoolean("has_logo")),
                        rs.getString("opponent"), rs.getBoolean("home"), integer(rs, "team_goals"),
                        integer(rs, "opponent_goals"), rs.getObject("match_id", Long.class), numbers(rs)))
                .list();
    }

    @Override
    public Optional<FixtureDetail> fixture(int fixtureId) {
        Optional<Map<String, Object>> head = jdbc.sql("""
                        SELECT f.*, ht.team_id AS home_team_id, ht2.team_name AS home_team_name,
                               ht2.logo_image IS NOT NULL AS home_has_logo,
                               awt.team_id AS away_team_id, awt2.team_name AS away_team_name,
                               awt2.logo_image IS NOT NULL AS away_has_logo
                        FROM football.api_fixtures f
                        LEFT JOIN football.api_teams ht ON ht.api_team_id = f.home_api_team_id
                        LEFT JOIN football.teams ht2 ON ht2.team_id = ht.team_id
                        LEFT JOIN football.api_teams awt ON awt.api_team_id = f.away_api_team_id
                        LEFT JOIN football.teams awt2 ON awt2.team_id = awt.team_id
                        WHERE f.fixture_id = :id
                        """)
                .param("id", fixtureId).query().listOfRows().stream().findFirst();
        if (head.isEmpty()) {
            return Optional.empty();
        }
        Map<String, Object> f = head.get();
        int homeApi = ((Number) f.get("home_api_team_id")).intValue();
        record Row(int apiTeamId, LineupPlayer player) {
        }
        List<Row> players = jdbc.sql("""
                        SELECT s.api_team_id, s.api_player_id, s.player_name, s.grid, ap.player_id,
                               p.photo_image IS NOT NULL AS has_photo,
                        """ + NUMBERS + """
                        FROM football.player_match_stats s
                        LEFT JOIN football.api_players ap ON ap.api_player_id = s.api_player_id
                        LEFT JOIN football.players p ON p.player_id = ap.player_id
                        WHERE s.fixture_id = :id
                        ORDER BY s.started DESC, s.minutes DESC NULLS LAST, s.shirt_number
                        """)
                .param("id", fixtureId)
                .query((rs, n) -> new Row(rs.getInt("api_team_id"), new LineupPlayer(rs.getInt("api_player_id"),
                        rs.getObject("player_id", Long.class), rs.getBoolean("has_photo"),
                        rs.getString("player_name"), rs.getString("grid"), numbers(rs))))
                .list();
        List<MatchEvent> events = jdbc.sql("""
                        SELECT e.elapsed, e.extra, e.api_team_id, e.player_name, ap.player_id, e.assist_name,
                               e.event_type, e.detail
                        FROM football.api_match_events e
                        LEFT JOIN football.api_players ap ON ap.api_player_id = e.api_player_id
                        WHERE e.fixture_id = :id ORDER BY e.ordinal
                        """)
                .param("id", fixtureId)
                .query((rs, n) -> new MatchEvent(integer(rs, "elapsed"), integer(rs, "extra"),
                        rs.getInt("api_team_id") == homeApi ? "home" : "away", rs.getString("player_name"),
                        rs.getObject("player_id", Long.class), rs.getString("assist_name"),
                        rs.getString("event_type"), rs.getString("detail")))
                .list();
        List<LineupPlayer> home = new ArrayList<>();
        List<LineupPlayer> away = new ArrayList<>();
        players.forEach(r -> (r.apiTeamId() == homeApi ? home : away).add(r.player()));
        return Optional.of(new FixtureDetail(fixtureId, ((java.sql.Timestamp) f.get("kickoff")).toInstant()
                .atOffset(java.time.ZoneOffset.UTC), (String) f.get("season"), (String) f.get("league_name"),
                (String) f.get("round"), (String) f.get("venue_name"), (String) f.get("referee"),
                f.get("match_id") == null ? null : ((Number) f.get("match_id")).longValue(),
                side(f, "home", home), side(f, "away", away), events,
                "API-Football (api-sports.io)"));
    }

    private static LineupSide side(Map<String, Object> f, String which, List<LineupPlayer> players) {
        Object teamId = f.get(which + "_team_id");
        TeamRef team = teamId == null ? null : new TeamRef(((Number) teamId).longValue(),
                (String) f.get(which + "_team_name"), Boolean.TRUE.equals(f.get(which + "_has_logo")));
        Object goals = f.get(which + "_goals");
        return new LineupSide((String) f.get(which + "_name"), team, (String) f.get(which + "_formation"),
                goals == null ? null : ((Number) goals).intValue(), players);
    }
}
