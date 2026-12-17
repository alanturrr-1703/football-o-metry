package com.footballometry.backend.football;

import com.footballometry.backend.football.TouchModels.MatchTouches;
import com.footballometry.backend.football.TouchModels.SeasonTouches;
import com.footballometry.backend.football.TouchModels.TouchPlayer;
import com.footballometry.backend.football.TouchModels.TouchProfile;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

import java.sql.Array;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Optional;

@Repository
public class JdbcTouchRepository implements TouchRepository {

    private static final String COUNTS = """
            touches, passes, passes_completed, shots, goals, key_passes, dribbles,
            dribbles_completed, carries, ball_recoveries, interceptions, tackles,
            clearances, fouls_won
            """;

    private final JdbcClient jdbc;

    public JdbcTouchRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    @Override
    public List<TouchPlayer> players(String team) {
        return jdbc.sql(PLAYERS_SQL + " ORDER BY sum(e.minutes) DESC, e.statsbomb_player_id")
                .param("team", team)
                .query((rs, row) -> touchPlayer(rs))
                .list();
    }

    @Override
    public Optional<TouchProfile> profile(String team, long statsbombPlayerId) {
        Optional<TouchPlayer> player = jdbc.sql(PLAYERS_SQL.replace("GROUP BY",
                        "AND e.statsbomb_player_id = :sbId GROUP BY"))
                .param("team", team)
                .param("sbId", statsbombPlayerId)
                .query((rs, row) -> touchPlayer(rs))
                .optional();
        if (player.isEmpty()) {
            return Optional.empty();
        }
        List<SeasonTouches> seasons = jdbc.sql(SEASONS_SQL)
                .param("team", team)
                .param("sbId", statsbombPlayerId)
                .query((rs, row) -> new SeasonTouches(
                        rs.getString("season_name"),
                        rs.getInt("matches"),
                        rs.getInt("starts"),
                        rs.getInt("minutes"),
                        rs.getInt("touches"), rs.getInt("passes"), rs.getInt("passes_completed"),
                        rs.getInt("shots"), rs.getInt("goals"), rs.getInt("key_passes"),
                        rs.getInt("dribbles"), rs.getInt("dribbles_completed"), rs.getInt("carries"),
                        rs.getInt("ball_recoveries"), rs.getInt("interceptions"), rs.getInt("tackles"),
                        rs.getInt("clearances"), rs.getInt("fouls_won"),
                        rs.getObject("avg_x", Double.class),
                        rs.getObject("avg_y", Double.class),
                        integers(rs.getArray("grid")),
                        rs.getString("by_position")))
                .list();
        List<MatchTouches> matches = jdbc.sql("""
                        SELECT statsbomb_match_id, match_date, competition_name, season_name, opponent_name,
                               home, team_score, opponent_score, started, minutes, positions,
                        """ + COUNTS + """
                               , avg_x::float8 AS avg_x, avg_y::float8 AS avg_y, touch_grid, touches_by_position::text AS by_position,
                               touch_points::text AS points, source_url
                        FROM football.player_match_events
                        WHERE team_name = :team AND statsbomb_player_id = :sbId
                        ORDER BY match_date DESC
                        """)
                .param("team", team)
                .param("sbId", statsbombPlayerId)
                .query((rs, row) -> new MatchTouches(
                        rs.getLong("statsbomb_match_id"),
                        rs.getDate("match_date").toLocalDate(),
                        rs.getString("competition_name"),
                        rs.getString("season_name"),
                        rs.getString("opponent_name"),
                        rs.getBoolean("home"),
                        rs.getObject("team_score", Integer.class),
                        rs.getObject("opponent_score", Integer.class),
                        rs.getBoolean("started"),
                        rs.getInt("minutes"),
                        Arrays.asList((String[]) rs.getArray("positions").getArray()),
                        rs.getInt("touches"), rs.getInt("passes"), rs.getInt("passes_completed"),
                        rs.getInt("shots"), rs.getInt("goals"), rs.getInt("key_passes"),
                        rs.getInt("dribbles"), rs.getInt("dribbles_completed"), rs.getInt("carries"),
                        rs.getInt("ball_recoveries"), rs.getInt("interceptions"), rs.getInt("tackles"),
                        rs.getInt("clearances"), rs.getInt("fouls_won"),
                        rs.getObject("avg_x", Double.class),
                        rs.getObject("avg_y", Double.class),
                        integers(rs.getArray("touch_grid")),
                        rs.getString("by_position"),
                        rs.getString("points"),
                        rs.getString("source_url")))
                .list();
        return Optional.of(new TouchProfile(player.get(), seasons, matches,
                "StatsBomb Open Data: research use, no redistribution, credit StatsBomb"));
    }

    private static final String PLAYERS_SQL = """
            SELECT e.statsbomb_player_id,
                   (array_agg(e.player_name ORDER BY e.match_date DESC))[1] AS player_name,
                   max(e.player_id) AS player_id,
                   bool_or(p.photo_image IS NOT NULL) AS has_photo,
                   count(*) AS matches, sum(e.minutes) AS minutes,
                   min(e.season_name) AS first_season, max(e.season_name) AS last_season,
                   mode() WITHIN GROUP (ORDER BY e.positions[1]) AS main_position
            FROM football.player_match_events e
            LEFT JOIN football.players p ON p.player_id = e.player_id
            WHERE e.team_name = :team
            GROUP BY e.statsbomb_player_id
            """;

    /** Season totals; average position and per-position splits are weighted by touches. */
    private static final String SEASONS_SQL = """
            WITH m AS (
                SELECT * FROM football.player_match_events
                WHERE team_name = :team AND statsbomb_player_id = :sbId
            ),
            grid AS (
                SELECT m.season_name, u.i, sum(u.g) AS g
                FROM m, unnest(m.touch_grid) WITH ORDINALITY AS u(g, i)
                GROUP BY m.season_name, u.i
            ),
            pos AS (
                SELECT m.season_name, p.key AS position,
                       sum((p.value->>'touches')::int) AS t,
                       sum((p.value->>'touches')::int * (p.value->>'avg_x')::numeric) AS sx,
                       sum((p.value->>'touches')::int * (p.value->>'avg_y')::numeric) AS sy
                FROM m, jsonb_each(m.touches_by_position) AS p
                GROUP BY m.season_name, p.key
            )
            SELECT m.season_name, count(*) AS matches, count(*) FILTER (WHERE m.started) AS starts,
                   sum(m.minutes) AS minutes,
                   sum(m.touches) AS touches, sum(m.passes) AS passes,
                   sum(m.passes_completed) AS passes_completed, sum(m.shots) AS shots,
                   sum(m.goals) AS goals, sum(m.key_passes) AS key_passes, sum(m.dribbles) AS dribbles,
                   sum(m.dribbles_completed) AS dribbles_completed, sum(m.carries) AS carries,
                   sum(m.ball_recoveries) AS ball_recoveries, sum(m.interceptions) AS interceptions,
                   sum(m.tackles) AS tackles, sum(m.clearances) AS clearances,
                   sum(m.fouls_won) AS fouls_won,
                   round((sum(m.avg_x * m.touches) / nullif(sum(m.touches), 0))::numeric, 1)::float8 AS avg_x,
                   round((sum(m.avg_y * m.touches) / nullif(sum(m.touches), 0))::numeric, 1)::float8 AS avg_y,
                   (SELECT array_agg(g.g ORDER BY g.i)::int[] FROM grid g WHERE g.season_name = m.season_name) AS grid,
                   coalesce((SELECT jsonb_object_agg(pos.position, jsonb_build_object(
                                 'touches', pos.t,
                                 'avg_x', round(pos.sx / nullif(pos.t, 0), 1),
                                 'avg_y', round(pos.sy / nullif(pos.t, 0), 1)))
                             FROM pos WHERE pos.season_name = m.season_name), '{}'::jsonb)::text AS by_position
            FROM m
            GROUP BY m.season_name
            ORDER BY m.season_name DESC
            """;

    private static TouchPlayer touchPlayer(ResultSet rs) throws SQLException {
        return new TouchPlayer(
                rs.getLong("statsbomb_player_id"),
                rs.getString("player_name"),
                rs.getObject("player_id", Long.class),
                rs.getBoolean("has_photo"),
                rs.getInt("matches"),
                rs.getInt("minutes"),
                rs.getString("first_season"),
                rs.getString("last_season"),
                rs.getString("main_position"));
    }

    private static List<Integer> integers(Array array) throws SQLException {
        List<Integer> values = new ArrayList<>();
        if (array == null) {
            return values;
        }
        for (Object value : (Object[]) array.getArray()) {
            values.add(value == null ? 0 : ((Number) value).intValue());
        }
        return values;
    }
}
