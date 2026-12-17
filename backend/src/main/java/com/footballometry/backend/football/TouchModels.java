package com.footballometry.backend.football;

import com.fasterxml.jackson.annotation.JsonRawValue;

import java.time.LocalDate;
import java.util.List;

/**
 * Per-player touch data from StatsBomb Open Data. Coordinates use a 120 x 80
 * pitch seen from the player's team attacking left to right.
 */
public final class TouchModels {

    private TouchModels() {
    }

    /** A player with event data for the team; {@code playerId} links to our player page. */
    public record TouchPlayer(
            long statsbombPlayerId,
            String name,
            Long playerId,
            boolean hasPhoto,
            int matches,
            int minutes,
            String firstSeason,
            String lastSeason,
            String mainPosition) {
    }

    /** Totals for one season; averages are weighted by touches. */
    public record SeasonTouches(
            String season,
            int matches,
            int starts,
            int minutes,
            int touches,
            int passes,
            int passesCompleted,
            int shots,
            int goals,
            int keyPasses,
            int dribbles,
            int dribblesCompleted,
            int carries,
            int ballRecoveries,
            int interceptions,
            int tackles,
            int clearances,
            int foulsWon,
            Double avgX,
            Double avgY,
            List<Integer> grid,
            @JsonRawValue String touchesByPosition) {
    }

    public record MatchTouches(
            long matchId,
            LocalDate date,
            String competition,
            String season,
            String opponent,
            boolean home,
            Integer teamScore,
            Integer opponentScore,
            boolean started,
            int minutes,
            List<String> positions,
            int touches,
            int passes,
            int passesCompleted,
            int shots,
            int goals,
            int keyPasses,
            int dribbles,
            int dribblesCompleted,
            int carries,
            int ballRecoveries,
            int interceptions,
            int tackles,
            int clearances,
            int foulsWon,
            Double avgX,
            Double avgY,
            List<Integer> grid,
            @JsonRawValue String touchesByPosition,
            @JsonRawValue String touchPoints,
            String sourceUrl) {
    }

    public record TouchProfile(TouchPlayer player, List<SeasonTouches> seasons, List<MatchTouches> matches,
                               String sourceLicense) {
    }
}
