package com.footballometry.backend.football;

import com.footballometry.backend.football.FootballModels.TeamRef;

import java.time.LocalDate;
import java.util.List;

/** Stadiums and a club's season as recorded in its Wikipedia season article. */
public final class StadiumModels {

    private StadiumModels() {
    }

    public record Stadium(
            long id,
            String slug,
            String name,
            TeamRef team,
            String city,
            LocalDate opened,
            Integer capacity,
            String latestSeason,
            int homeMatches,
            Integer averageAttendance,
            String address,
            String surface,
            boolean hasModel,
            String sourceUrl,
            String sourceLicense) {
    }

    public record CompetitionLine(
            String competition, int appearances, int goals, int yellowCards, int secondYellows, int redCards,
            int cleanSheets) {
    }

    public record SquadLine(
            String name,
            Long playerId,
            boolean hasPhoto,
            Integer shirtNumber,
            String position,
            String nationality,
            CompetitionLine total,
            List<CompetitionLine> competitions) {
    }

    public record SeasonGoal(String scorer, Long playerId, String minute, boolean ownGoal, boolean penalty,
                             boolean forTeam) {
    }

    public record SeasonMatch(
            LocalDate date,
            String kickoff,
            String competition,
            String round,
            String opponent,
            boolean home,
            Integer teamScore,
            Integer opponentScore,
            String result,
            String stadium,
            Integer attendance,
            String referee,
            String note,
            Long matchId,
            Integer fixtureId,
            String reportUrl,
            List<SeasonGoal> goals) {
    }

    public record ClubSeason(
            TeamRef team,
            String season,
            String updatedLabel,
            String sourceUrl,
            String sourceLicense,
            List<SquadLine> players,
            List<SeasonMatch> matches) {
    }

    public record PlayerSeasonLine(String season, TeamRef team, CompetitionLine line) {
    }

    /** One season's record in competitive matches; friendlies are left out. */
    public record SeasonSummary(
            String season, int played, int won, int drawn, int lost, int goalsFor, int goalsAgainst,
            int homePlayed, Integer averageAttendance, String topScorer, Long topScorerId, int topScorerGoals,
            int players) {
    }

    public record SeasonLines(String season, CompetitionLine total, List<CompetitionLine> competitions) {
    }

    /** A player across every recorded season for one club. */
    public record AllTimePlayer(
            String name,
            Long playerId,
            boolean hasPhoto,
            String position,
            String nationality,
            String firstSeason,
            String lastSeason,
            CompetitionLine total,
            List<CompetitionLine> competitions,
            List<SeasonLines> seasons) {
    }

    /** A match in which the player scored for the club, from the club's season articles. */
    public record PlayerMatchGoals(
            LocalDate date, String season, TeamRef team, String competition, String round, String opponent,
            boolean home, String stadium, Integer teamScore, Integer opponentScore, String result, Long matchId,
            List<String> minutes, int penalties) {
    }
}
