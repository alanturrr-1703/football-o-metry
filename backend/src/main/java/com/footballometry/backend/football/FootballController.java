package com.footballometry.backend.football;

import com.footballometry.backend.football.FootballModels.CompetitionSummary;
import com.footballometry.backend.football.FootballModels.MatchDetail;
import com.footballometry.backend.football.FootballModels.MatchPage;
import com.footballometry.backend.football.FootballModels.MatchQuery;
import com.footballometry.backend.football.FootballModels.StandingsPhase;
import com.footballometry.backend.football.FootballModels.TeamLogo;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.time.Duration;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;

@RestController
@RequestMapping("/api")
public class FootballController {

    static final int MAX_PAGE_SIZE = 100;
    static final int MAX_PAGE = 10_000;
    static final int MAX_TEAM_QUERY_LENGTH = 100;
    private static final Pattern COMPETITION = Pattern.compile("[A-Z0-9]{1,10}");
    private static final Pattern SEASON = Pattern.compile("\\d{4}/\\d{2}");
    private static final Set<String> STATUSES = Set.of("finished", "scheduled", "postponed");

    private final FootballRepository repository;
    private final StandingsService standingsService;

    public FootballController(FootballRepository repository, StandingsService standingsService) {
        this.repository = repository;
        this.standingsService = standingsService;
    }

    @GetMapping("/competitions")
    public List<CompetitionSummary> competitions() {
        return repository.competitions();
    }

    @GetMapping("/matches")
    public MatchPage matches(
            @RequestParam(required = false) String competition,
            @RequestParam(required = false) String season,
            @RequestParam(required = false) String team,
            @RequestParam(required = false) Long teamId,
            @RequestParam(required = false) String status,
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(defaultValue = "50") int size) {
        competition = optional(competition);
        season = optional(season);
        team = optional(team);
        status = optional(status);
        if (competition != null) {
            requireMatch(COMPETITION, competition, "competition");
        }
        if (season != null) {
            requireMatch(SEASON, season, "season");
        }
        if (status != null && !STATUSES.contains(status)) {
            throw badRequest("status must be one of " + STATUSES);
        }
        if (team != null && team.length() > MAX_TEAM_QUERY_LENGTH) {
            throw badRequest("team must be at most " + MAX_TEAM_QUERY_LENGTH + " characters");
        }
        if (page < 0 || page > MAX_PAGE) {
            throw badRequest("page must be between 0 and " + MAX_PAGE);
        }
        if (size < 1 || size > MAX_PAGE_SIZE) {
            throw badRequest("size must be between 1 and " + MAX_PAGE_SIZE);
        }
        return repository.matches(new MatchQuery(competition, season, team, teamId, status, page, size));
    }

    @GetMapping("/matches/{id}")
    public MatchDetail match(@PathVariable long id) {
        return repository.match(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Match not found"));
    }

    @GetMapping("/standings")
    public List<StandingsPhase> standings(@RequestParam String competition, @RequestParam String season) {
        requireMatch(COMPETITION, competition, "competition");
        requireMatch(SEASON, season, "season");
        return standingsService.tables(repository.standingMatches(competition, season));
    }

    @GetMapping("/teams/{id}/logo")
    public ResponseEntity<byte[]> teamLogo(@PathVariable long id) {
        TeamLogo logo = repository.teamLogo(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Logo not found"));
        return ResponseEntity.ok()
                .contentType(MediaType.parseMediaType(logo.mimeType()))
                .cacheControl(CacheControl.maxAge(Duration.ofDays(1)))
                .eTag(logo.sha256())
                // Logos may be SVG; if one is opened directly, never let it run scripts.
                .header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; sandbox")
                .header("X-Content-Type-Options", "nosniff")
                .body(logo.image());
    }

    private static String optional(String value) {
        return value == null || value.isBlank() ? null : value.strip();
    }

    private static void requireMatch(Pattern pattern, String value, String name) {
        if (!pattern.matcher(value).matches()) {
            throw badRequest("invalid " + name);
        }
    }

    private static ResponseStatusException badRequest(String message) {
        return new ResponseStatusException(HttpStatus.BAD_REQUEST, message);
    }
}
