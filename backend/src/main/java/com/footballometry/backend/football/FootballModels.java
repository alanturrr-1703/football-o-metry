package com.footballometry.backend.football;

import com.fasterxml.jackson.annotation.JsonRawValue;

import java.time.LocalDate;
import java.time.LocalTime;
import java.util.List;

/** API response and query types for match, competition and standings data. */
public final class FootballModels {

    private FootballModels() {
    }

    public record SeasonSummary(String season, int startYear, long matchCount) {
    }

    public record CompetitionSummary(String code, String name, List<SeasonSummary> seasons) {
    }

    /** A team as shown next to a score; {@code id} is null if the team is not in football.teams. */
    public record TeamRef(Long id, String name, boolean hasLogo) {
    }

    public record MatchSummary(
            long id,
            String competitionCode,
            String competitionName,
            String season,
            LocalDate date,
            LocalTime kickoff,
            String stage,
            String status,
            TeamRef home,
            TeamRef away,
            Integer homeScore,
            Integer awayScore,
            Integer halfTimeHomeScore,
            Integer halfTimeAwayScore,
            Integer penaltyHomeScore,
            Integer penaltyAwayScore,
            boolean extraTime) {
    }

    public record MatchPage(List<MatchSummary> items, int page, int size, long total) {
    }

    public record MatchDetail(
            MatchSummary match,
            @JsonRawValue String homeStats,
            @JsonRawValue String awayStats,
            String statsSource,
            String statsUrl,
            String statsLicense,
            String sourceName,
            String sourceUrl,
            String sourceLicense) {
    }

    public record StandingRow(
            int position,
            TeamRef team,
            int played,
            int won,
            int drawn,
            int lost,
            int goalsFor,
            int goalsAgainst,
            int goalDifference,
            int points) {
    }

    /** A match as needed to build tables: stage label, status and score. */
    public record StandingMatch(
            LocalDate date,
            String stage,
            String status,
            TeamRef home,
            TeamRef away,
            Integer homeScore,
            Integer awayScore) {
    }

    /** One table; {@code name} is null for a single league table. */
    public record StandingsGroup(String name, List<StandingRow> rows) {
    }

    /** A stage that produces tables, e.g. "League", "Group stage". */
    public record StandingsPhase(String name, List<StandingsGroup> groups) {
    }

    public record TeamLogo(byte[] image, String mimeType, String sha256) {
    }

    /** Validated match-list filters; null fields mean "no filter". */
    public record MatchQuery(
            String competition,
            String season,
            String team,
            Long teamId,
            String status,
            int page,
            int size) {
    }
}
