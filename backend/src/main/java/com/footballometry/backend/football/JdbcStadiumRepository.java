package com.footballometry.backend.football;

import com.footballometry.backend.football.FootballModels.TeamRef;
import com.footballometry.backend.football.StadiumModels.AllTimePlayer;
import com.footballometry.backend.football.StadiumModels.ClubSeason;
import com.footballometry.backend.football.StadiumModels.PlayerMatchGoals;
import com.footballometry.backend.football.StadiumModels.CompetitionLine;
import com.footballometry.backend.football.StadiumModels.PlayerSeasonLine;
import com.footballometry.backend.football.StadiumModels.SeasonGoal;
import com.footballometry.backend.football.StadiumModels.SeasonLines;
import com.footballometry.backend.football.StadiumModels.SeasonMatch;
import com.footballometry.backend.football.StadiumModels.SquadLine;
import com.footballometry.backend.football.StadiumModels.SeasonSummary;
import com.footballometry.backend.football.StadiumModels.Stadium;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

import java.sql.Date;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

@Repository
public class JdbcStadiumRepository implements StadiumRepository {

    /** Competitions in a stable order for tables. */
    private static final List<String> ORDER = List.of(
            "La Liga", "Champions League", "Copa del Rey", "Supercopa de España");

    private static final String STADIUMS = """
            SELECT s.stadium_id, s.slug, s.name, s.team_id, t.team_name, t.logo_image IS NOT NULL AS has_logo,
                   s.city, s.opened, s.capacity, s.address, s.surface, s.source_url, s.source_license,
                   latest.season AS latest_season,
                   (SELECT count(*) FROM football.club_season_matches m
                     WHERE m.team_id = s.team_id AND m.season = latest.season AND m.home AND m.team_score IS NOT NULL
                       AND m.competition <> 'Friendly') AS home_matches,
                   (SELECT round(avg(m.attendance)) FROM football.club_season_matches m
                     WHERE m.team_id = s.team_id AND m.season = latest.season AND m.home AND m.attendance IS NOT NULL
                       AND m.competition <> 'Friendly') AS average_attendance
            FROM football.stadiums s
            LEFT JOIN football.teams t ON t.team_id = s.team_id
            LEFT JOIN LATERAL (SELECT max(season) AS season FROM football.club_season_matches m
                               WHERE m.team_id = s.team_id) latest ON true
            """;

    private final JdbcClient jdbc;

    public JdbcStadiumRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    @Override
    public List<Stadium> stadiums() {
        return jdbc.sql(STADIUMS + " ORDER BY s.name").query(this::mapStadium).list();
    }

    @Override
    public Optional<Stadium> stadium(String slug) {
        return jdbc.sql(STADIUMS + " WHERE s.slug = :slug").param("slug", slug).query(this::mapStadium).optional();
    }

    private Stadium mapStadium(ResultSet rs, int row) throws SQLException {
        Long teamId = rs.getObject("team_id", Long.class);
        Date opened = rs.getDate("opened");
        Number average = (Number) rs.getObject("average_attendance");
        return new Stadium(
                rs.getLong("stadium_id"),
                rs.getString("slug"),
                rs.getString("name"),
                teamId == null ? null : new TeamRef(teamId, rs.getString("team_name"), rs.getBoolean("has_logo")),
                rs.getString("city"),
                opened == null ? null : opened.toLocalDate(),
                rs.getObject("capacity", Integer.class),
                rs.getString("latest_season"),
                rs.getInt("home_matches"),
                average == null ? null : average.intValue(),
                rs.getString("address"),
                rs.getString("surface"),
                "bernabeu".equals(rs.getString("slug")),
                rs.getString("source_url"),
                rs.getString("source_license"));
    }

    @Override
    public Optional<ClubSeason> clubSeason(long teamId, String season) {
        Optional<TeamRef> team = jdbc.sql("""
                        SELECT team_id, team_name, logo_image IS NOT NULL AS has_logo
                        FROM football.teams WHERE team_id = :id
                        """)
                .param("id", teamId)
                .query((rs, row) -> new TeamRef(rs.getLong("team_id"), rs.getString("team_name"),
                        rs.getBoolean("has_logo")))
                .optional();
        if (team.isEmpty()) {
            return Optional.empty();
        }
        String chosen = season != null ? season : jdbc.sql("""
                        SELECT max(season) FROM football.club_season_matches WHERE team_id = :id
                        """)
                .param("id", teamId).query(String.class).optional().orElse(null);
        if (chosen == null) {
            return Optional.empty();
        }
        Map<String, Object> meta = jdbc.sql("""
                        SELECT max(source_url) AS source_url, max(source_license) AS source_license,
                               max(updated_label) AS updated_label
                        FROM football.player_season_stats WHERE team_id = :id AND season = :season
                        """)
                .param("id", teamId).param("season", chosen).query().singleRow();

        List<SquadLine> players = squad(teamId, chosen);
        List<SeasonMatch> matches = matches(teamId, chosen);
        if (players.isEmpty() && matches.isEmpty()) {
            return Optional.empty();
        }
        return Optional.of(new ClubSeason(team.get(), chosen, (String) meta.get("updated_label"),
                (String) meta.get("source_url"), (String) meta.get("source_license"), players, matches));
    }

    private List<SquadLine> squad(long teamId, String season) {
        record Row(String name, Long playerId, boolean hasPhoto, Integer number, String position, String nationality,
                   CompetitionLine line) {
        }
        List<Row> rows = jdbc.sql("""
                        SELECT s.player_name, s.player_id, p.photo_image IS NOT NULL AS has_photo, s.shirt_number,
                               s.position, s.nationality, s.competition, s.appearances, s.goals, s.yellow_cards,
                               s.second_yellows, s.red_cards, s.clean_sheets
                        FROM football.player_season_stats s
                        LEFT JOIN football.players p ON p.player_id = s.player_id
                        WHERE s.team_id = :id AND s.season = :season
                        ORDER BY s.shirt_number NULLS LAST, s.player_name
                        """)
                .param("id", teamId).param("season", season)
                .query((rs, n) -> new Row(rs.getString("player_name"), rs.getObject("player_id", Long.class),
                        rs.getBoolean("has_photo"), rs.getObject("shirt_number", Integer.class),
                        rs.getString("position"), rs.getString("nationality"), line(rs, rs.getString("competition"))))
                .list();
        Map<String, List<Row>> byPlayer = new LinkedHashMap<>();
        rows.forEach(r -> byPlayer.computeIfAbsent(r.name(), k -> new ArrayList<>()).add(r));
        List<SquadLine> result = new ArrayList<>();
        byPlayer.forEach((name, list) -> {
            Row first = list.getFirst();
            List<CompetitionLine> lines = list.stream().map(Row::line)
                    .sorted((a, b) -> Integer.compare(rank(a.competition()), rank(b.competition())))
                    .toList();
            result.add(new SquadLine(name, first.playerId(), first.hasPhoto(), first.number(), first.position(),
                    first.nationality(), sum(lines), lines));
        });
        return result;
    }

    private static int rank(String competition) {
        int index = ORDER.indexOf(competition);
        return index < 0 ? ORDER.size() : index;
    }

    private static CompetitionLine sum(List<CompetitionLine> lines) {
        int a = 0, g = 0, y = 0, sy = 0, r = 0, cs = 0;
        for (CompetitionLine l : lines) {
            a += l.appearances();
            g += l.goals();
            y += l.yellowCards();
            sy += l.secondYellows();
            r += l.redCards();
            cs += l.cleanSheets();
        }
        return new CompetitionLine("All competitions", a, g, y, sy, r, cs);
    }

    private static CompetitionLine line(ResultSet rs, String competition) throws SQLException {
        return new CompetitionLine(competition, rs.getInt("appearances"), rs.getInt("goals"),
                rs.getInt("yellow_cards"), rs.getInt("second_yellows"), rs.getInt("red_cards"),
                rs.getInt("clean_sheets"));
    }

    private List<SeasonMatch> matches(long teamId, String season) {
        Map<String, List<SeasonGoal>> goals = new LinkedHashMap<>();
        jdbc.sql("""
                        SELECT g.match_date, g.opponent, g.scorer, g.player_id, g.minute, g.own_goal, g.penalty,
                               g.for_team
                        FROM football.club_season_goals g
                        JOIN football.club_season_matches m USING (team_id, match_date, opponent)
                        WHERE g.team_id = :id AND m.season = :season
                        ORDER BY g.match_date, g.opponent, g.ordinal
                        """)
                .param("id", teamId).param("season", season)
                .query(rs -> {
                    String key = rs.getDate("match_date") + "|" + rs.getString("opponent");
                    goals.computeIfAbsent(key, k -> new ArrayList<>()).add(new SeasonGoal(
                            rs.getString("scorer"), rs.getObject("player_id", Long.class), rs.getString("minute"),
                            rs.getBoolean("own_goal"), rs.getBoolean("penalty"), rs.getBoolean("for_team")));
                });
        return jdbc.sql("""
                        SELECT m.match_date, m.kickoff, m.competition, m.round, m.opponent, m.home, m.team_score,
                               m.opponent_score, m.result, m.stadium, m.attendance, m.referee, m.note, m.match_id,
                               m.report_url,
                               (SELECT f.fixture_id FROM football.api_fixtures f
                                 JOIN football.api_teams t ON t.api_team_id IN (f.home_api_team_id, f.away_api_team_id)
                                WHERE t.team_id = m.team_id
                                  AND f.kickoff::date BETWEEN m.match_date - 1 AND m.match_date + 1
                                ORDER BY abs(f.kickoff::date - m.match_date) LIMIT 1) AS fixture_id
                        FROM football.club_season_matches m
                        WHERE m.team_id = :id AND m.season = :season
                        ORDER BY m.match_date
                        """)
                .param("id", teamId).param("season", season)
                .query((rs, n) -> {
                    LocalDate date = rs.getDate("match_date").toLocalDate();
                    return new SeasonMatch(date, rs.getString("kickoff"), rs.getString("competition"),
                            rs.getString("round"), rs.getString("opponent"), rs.getBoolean("home"),
                            rs.getObject("team_score", Integer.class), rs.getObject("opponent_score", Integer.class),
                            rs.getString("result"), rs.getString("stadium"), rs.getObject("attendance", Integer.class),
                            rs.getString("referee"), rs.getString("note"), rs.getObject("match_id", Long.class),
                            rs.getObject("fixture_id", Integer.class), rs.getString("report_url"),
                            goals.getOrDefault(date + "|" + rs.getString("opponent"), List.of()));
                })
                .list();
    }

    @Override
    public List<PlayerSeasonLine> playerSeasons(long playerId) {
        return jdbc.sql("""
                        SELECT s.season, s.team_id, t.team_name, t.logo_image IS NOT NULL AS has_logo, s.competition,
                               s.appearances, s.goals, s.yellow_cards, s.second_yellows, s.red_cards, s.clean_sheets
                        FROM football.player_season_stats s
                        JOIN football.teams t ON t.team_id = s.team_id
                        WHERE s.player_id = :id
                        ORDER BY s.season DESC, s.competition
                        """)
                .param("id", playerId)
                .query((rs, n) -> new PlayerSeasonLine(rs.getString("season"),
                        new TeamRef(rs.getLong("team_id"), rs.getString("team_name"), rs.getBoolean("has_logo")),
                        line(rs, rs.getString("competition"))))
                .list()
                .stream()
                .sorted((a, b) -> a.season().equals(b.season())
                        ? Integer.compare(rank(a.line().competition()), rank(b.line().competition()))
                        : b.season().compareTo(a.season()))
                .toList();
    }

    @Override
    public List<SeasonSummary> clubSeasons(long teamId) {
        return jdbc.sql("""
                        WITH games AS (
                            SELECT season,
                                   count(*) AS played,
                                   count(*) FILTER (WHERE team_score > opponent_score) AS won,
                                   count(*) FILTER (WHERE team_score = opponent_score) AS drawn,
                                   count(*) FILTER (WHERE team_score < opponent_score) AS lost,
                                   coalesce(sum(team_score), 0) AS goals_for,
                                   coalesce(sum(opponent_score), 0) AS goals_against,
                                   count(*) FILTER (WHERE home) AS home_played,
                                   round(avg(attendance) FILTER (WHERE home)) AS average_attendance
                            FROM football.club_season_matches
                            WHERE team_id = :id AND team_score IS NOT NULL AND competition <> 'Friendly'
                            GROUP BY season),
                        scorers AS (
                            SELECT DISTINCT ON (season) season, player_name, player_id, sum(goals) AS goals
                            FROM football.player_season_stats
                            WHERE team_id = :id
                            GROUP BY season, player_name, player_id
                            ORDER BY season, sum(goals) DESC, player_name),
                        squads AS (
                            SELECT season, count(DISTINCT player_name) AS players
                            FROM football.player_season_stats WHERE team_id = :id GROUP BY season),
                        seasons AS (
                            SELECT season FROM football.club_season_matches WHERE team_id = :id
                            UNION SELECT season FROM football.player_season_stats WHERE team_id = :id)
                        SELECT s.season, g.played, g.won, g.drawn, g.lost, g.goals_for, g.goals_against,
                               g.home_played, g.average_attendance, sc.player_name, sc.player_id, sc.goals,
                               sq.players
                        FROM seasons s
                        LEFT JOIN games g USING (season)
                        LEFT JOIN scorers sc USING (season)
                        LEFT JOIN squads sq USING (season)
                        ORDER BY s.season DESC
                        """)
                .param("id", teamId)
                .query((rs, n) -> {
                    Number average = (Number) rs.getObject("average_attendance");
                    return new SeasonSummary(rs.getString("season"), rs.getInt("played"), rs.getInt("won"),
                            rs.getInt("drawn"), rs.getInt("lost"), rs.getInt("goals_for"),
                            rs.getInt("goals_against"), rs.getInt("home_played"),
                            average == null ? null : average.intValue(), rs.getString("player_name"),
                            rs.getObject("player_id", Long.class), rs.getInt("goals"), rs.getInt("players"));
                })
                .list();
    }

    @Override
    public List<AllTimePlayer> allTimePlayers(long teamId) {
        record Row(String key, String name, Long playerId, boolean hasPhoto, String position, String nationality,
                   String season, CompetitionLine line) {
        }
        List<Row> rows = jdbc.sql("""
                        SELECT coalesce(s.player_id::text, s.player_name) AS key, s.player_name, s.player_id,
                               p.photo_image IS NOT NULL AS has_photo, s.position, s.nationality, s.season,
                               s.competition, s.appearances, s.goals, s.yellow_cards, s.second_yellows,
                               s.red_cards, s.clean_sheets
                        FROM football.player_season_stats s
                        LEFT JOIN football.players p ON p.player_id = s.player_id
                        WHERE s.team_id = :id
                        ORDER BY s.season DESC
                        """)
                .param("id", teamId)
                .query((rs, n) -> new Row(rs.getString("key"), rs.getString("player_name"),
                        rs.getObject("player_id", Long.class), rs.getBoolean("has_photo"), rs.getString("position"),
                        rs.getString("nationality"), rs.getString("season"),
                        line(rs, rs.getString("competition"))))
                .list();
        Map<String, List<Row>> byPlayer = new LinkedHashMap<>();
        rows.forEach(r -> byPlayer.computeIfAbsent(r.key(), k -> new ArrayList<>()).add(r));
        List<AllTimePlayer> result = new ArrayList<>();
        byPlayer.values().forEach(list -> {
            Row latest = list.getFirst();
            Map<String, List<CompetitionLine>> bySeason = new LinkedHashMap<>();
            Map<String, List<CompetitionLine>> byCompetition = new LinkedHashMap<>();
            for (Row r : list) {
                bySeason.computeIfAbsent(r.season(), k -> new ArrayList<>()).add(r.line());
                byCompetition.computeIfAbsent(r.line().competition(), k -> new ArrayList<>()).add(r.line());
            }
            List<SeasonLines> seasons = new ArrayList<>();
            bySeason.forEach((season, lines) -> {
                List<CompetitionLine> ordered = lines.stream()
                        .sorted(Comparator.comparingInt(l -> rank(l.competition()))).toList();
                seasons.add(new SeasonLines(season, sum(ordered), ordered));
            });
            List<CompetitionLine> competitions = new ArrayList<>();
            byCompetition.forEach((competition, lines) -> {
                CompetitionLine total = sum(lines);
                competitions.add(new CompetitionLine(competition, total.appearances(), total.goals(),
                        total.yellowCards(), total.secondYellows(), total.redCards(), total.cleanSheets()));
            });
            competitions.sort(Comparator.comparingInt(l -> rank(l.competition())));
            String position = list.stream().map(Row::position).filter(p -> p != null && !p.isBlank())
                    .findFirst().orElse(null);
            result.add(new AllTimePlayer(latest.name(), latest.playerId(), latest.hasPhoto(), position,
                    latest.nationality(), seasons.getLast().season(), seasons.getFirst().season(),
                    sum(competitions), competitions, seasons));
        });
        result.sort(Comparator.comparingInt((AllTimePlayer p) -> p.total().appearances()).reversed()
                .thenComparing(AllTimePlayer::name));
        return result;
    }

    @Override
    public List<PlayerMatchGoals> playerGoals(long playerId) {
        return jdbc.sql("""
                        SELECT m.match_date, m.season, m.team_id, t.team_name, t.logo_image IS NOT NULL AS has_logo,
                               m.competition, m.round, m.opponent, m.home, m.stadium, m.team_score,
                               m.opponent_score, m.result, m.match_id,
                               string_agg(coalesce(g.minute, '?'), ',' ORDER BY g.ordinal) AS minutes,
                               count(*) FILTER (WHERE g.penalty) AS penalties
                        FROM football.club_season_goals g
                        JOIN football.club_season_matches m USING (team_id, match_date, opponent)
                        JOIN football.teams t ON t.team_id = m.team_id
                        WHERE g.player_id = :id AND g.for_team AND NOT g.own_goal
                        GROUP BY m.team_id, t.team_name, t.logo_image, m.match_date, m.opponent
                        ORDER BY m.match_date DESC
                        """)
                .param("id", playerId)
                .query((rs, n) -> new PlayerMatchGoals(rs.getDate("match_date").toLocalDate(),
                        rs.getString("season"),
                        new TeamRef(rs.getLong("team_id"), rs.getString("team_name"), rs.getBoolean("has_logo")),
                        rs.getString("competition"), rs.getString("round"), rs.getString("opponent"),
                        rs.getBoolean("home"), rs.getString("stadium"), rs.getObject("team_score", Integer.class),
                        rs.getObject("opponent_score", Integer.class), rs.getString("result"),
                        rs.getObject("match_id", Long.class),
                        Arrays.asList(rs.getString("minutes").split(",")), rs.getInt("penalties")))
                .list();
    }
}
