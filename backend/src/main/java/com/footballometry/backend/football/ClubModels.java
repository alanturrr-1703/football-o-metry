package com.footballometry.backend.football;

import com.footballometry.backend.football.FootballModels.TeamRef;

import java.time.LocalDate;
import java.util.List;

/** Response shapes for clubs and their squads. */
public final class ClubModels {

    private ClubModels() {
    }

    /** A club playing in the given season, for the clubs directory. */
    public record ClubSummary(long id, String name, boolean hasLogo, List<String> competitions, int playerCount) {
    }

    public record ClubCompetition(String code, String name) {
    }

    /**
     * One club's landing page header. {@code leagueCompetition} is the domestic
     * league to show a table for, or null if the club only plays in Europe here.
     */
    public record ClubDetail(
            long id,
            String name,
            boolean hasLogo,
            String season,
            List<ClubCompetition> competitions,
            String leagueCompetition,
            int played,
            int upcoming,
            int playerCount,
            String wikipediaUrl) {
    }

    /**
     * A player listed with a club: either playing there now ({@code current}
     * is the club) or owned by it and out on loan ({@code loanFrom} is the club).
     */
    public record PlayerSummary(
            long id,
            String name,
            String nationality,
            String position,
            LocalDate dateOfBirth,
            Integer shirtNumber,
            String squad,
            TeamRef current,
            boolean onLoan,
            TeamRef loanFrom,
            String loanUntil,
            String roleNote,
            boolean hasPhoto,
            String photoLicense,
            String photoAttribution,
            String photoSourceUrl,
            String wikipediaUrl) {
    }

    public record PlayerPhoto(byte[] image, String mimeType, String sha256) {
    }

    /**
     * Validated player-search filters; null fields mean "no filter".
     * {@code status} is "current" (in a tracked squad) or "former".
     */
    public record PlayerQuery(
            String text, Long teamId, String position, Boolean onLoan, String status, int page, int size) {
    }

    /** One club spell; {@code team.id} is null when the club has no page in the app. */
    public record CareerSpell(TeamRef team, Integer startYear, Integer endYear, boolean onLoan) {
    }

    /** A former player of a club, with the years of his spell(s) there. */
    public record Alumnus(PlayerSummary player, Integer fromYear, Integer toYear) {
    }

    public record AlumniPage(List<Alumnus> items, int page, int size, long total) {
    }

    public record PlayerPage(List<PlayerSummary> items, int page, int size, long total) {
    }
}
