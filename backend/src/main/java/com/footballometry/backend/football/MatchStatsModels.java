package com.footballometry.backend.football;

import com.footballometry.backend.football.FootballModels.TeamRef;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.List;

/** Per-match player data from API-Football. */
public final class MatchStatsModels {

    private MatchStatsModels() {
    }

    /** One player's numbers in one match. Null means API-Football did not record the figure. */
    public record PlayerNumbers(
            boolean started, boolean captain, Integer minutes, String position, Integer shirtNumber,
            BigDecimal rating, int goals, int assists, Integer shots, Integer shotsOnTarget, Integer passes,
            Integer keyPasses, Integer passAccuracy, Integer tackles, Integer interceptions, Integer blocks,
            Integer duels, Integer duelsWon, Integer dribbles, Integer dribblesWon, Integer foulsDrawn,
            Integer foulsCommitted, Integer offsides, int yellowCards, int redCards, Integer saves,
            Integer goalsConceded, Integer penaltiesScored, Integer penaltiesMissed) {
    }

    /** A match in a player's log, seen from his team's side. */
    public record PlayerMatchLine(
            int fixtureId, OffsetDateTime kickoff, String season, String competition, String round,
            TeamRef team, String opponent, boolean home, Integer teamGoals, Integer opponentGoals, Long matchId,
            PlayerNumbers numbers) {
    }

    public record LineupPlayer(
            int apiPlayerId, Long playerId, boolean hasPhoto, String name, String grid, PlayerNumbers numbers) {
    }

    public record LineupSide(String name, TeamRef team, String formation, Integer goals, List<LineupPlayer> players) {
    }

    public record MatchEvent(
            Integer elapsed, Integer extra, String side, String player, Long playerId, String assist, String type,
            String detail) {
    }

    public record FixtureDetail(
            int fixtureId, OffsetDateTime kickoff, String season, String competition, String round, String venue,
            String referee, Long matchId, LineupSide home, LineupSide away, List<MatchEvent> events,
            String sourceLicense) {
    }
}
