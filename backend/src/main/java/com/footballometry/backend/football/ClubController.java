package com.footballometry.backend.football;

import com.footballometry.backend.football.ClubModels.AlumniPage;
import com.footballometry.backend.football.ClubModels.CareerSpell;
import com.footballometry.backend.football.ClubModels.ClubDetail;
import com.footballometry.backend.football.ClubModels.ClubSummary;
import com.footballometry.backend.football.ClubModels.PlayerPage;
import com.footballometry.backend.football.ClubModels.PlayerPhoto;
import com.footballometry.backend.football.ClubModels.PlayerQuery;
import com.footballometry.backend.football.ClubModels.PlayerSummary;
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
public class ClubController {

    private static final Pattern SEASON = Pattern.compile("\\d{4}/\\d{2}");
    private static final Set<String> POSITIONS = Set.of("GK", "DF", "MF", "FW");
    private static final Set<String> STATUSES = Set.of("current", "former");
    static final int MAX_QUERY_LENGTH = 100;
    static final int MAX_PAGE_SIZE = 100;

    private final ClubRepository repository;

    public ClubController(ClubRepository repository) {
        this.repository = repository;
    }

    /** Clubs in a season (the latest one by default). */
    @GetMapping("/clubs")
    public List<ClubSummary> clubs(@RequestParam(required = false) String season) {
        if (season == null || season.isBlank()) {
            season = repository.latestSeason().orElse(null);
            if (season == null) {
                return List.of();
            }
        } else if (!SEASON.matcher(season.strip()).matches()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "invalid season");
        }
        return repository.clubs(season.strip());
    }

    @GetMapping("/clubs/{id}")
    public ClubDetail club(@PathVariable long id) {
        return repository.club(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Club not found"));
    }

    @GetMapping("/clubs/{id}/players")
    public List<PlayerSummary> players(@PathVariable long id) {
        return repository.players(id);
    }

    /** Search all players by name or club, with optional filters. */
    @GetMapping("/players")
    public PlayerPage searchPlayers(
            @RequestParam(required = false) String q,
            @RequestParam(required = false) Long teamId,
            @RequestParam(required = false) String position,
            @RequestParam(required = false) Boolean onLoan,
            @RequestParam(required = false) String status,
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(defaultValue = "48") int size) {
        String text = q == null || q.isBlank() ? null : q.strip();
        String pos = position == null || position.isBlank() ? null : position.strip().toUpperCase();
        if (text != null && text.length() > MAX_QUERY_LENGTH) {
            throw badRequest("q must be at most " + MAX_QUERY_LENGTH + " characters");
        }
        if (pos != null && !POSITIONS.contains(pos)) {
            throw badRequest("position must be one of " + POSITIONS);
        }
        String state = status == null || status.isBlank() ? null : status.strip();
        if (state != null && !STATUSES.contains(state)) {
            throw badRequest("status must be one of " + STATUSES);
        }
        checkPage(page, size);
        return repository.players(new PlayerQuery(text, teamId, pos, onLoan, state, page, size));
    }

    @GetMapping("/players/{id}")
    public PlayerSummary player(@PathVariable long id) {
        return repository.player(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Player not found"));
    }

    @GetMapping("/players/{id}/career")
    public List<CareerSpell> career(@PathVariable long id) {
        return repository.career(id);
    }

    @GetMapping("/clubs/{id}/former")
    public AlumniPage alumni(
            @PathVariable long id,
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(defaultValue = "48") int size) {
        checkPage(page, size);
        return repository.alumni(id, page, size);
    }

    @GetMapping("/players/{id}/photo")
    public ResponseEntity<byte[]> playerPhoto(@PathVariable long id) {
        PlayerPhoto photo = repository.playerPhoto(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Photo not found"));
        return ResponseEntity.ok()
                .contentType(MediaType.parseMediaType(photo.mimeType()))
                .cacheControl(CacheControl.maxAge(Duration.ofDays(1)))
                .eTag(photo.sha256())
                .header("X-Content-Type-Options", "nosniff")
                .body(photo.image());
    }

    private static void checkPage(int page, int size) {
        if (page < 0 || page > 10_000) {
            throw badRequest("page must be between 0 and 10000");
        }
        if (size < 1 || size > MAX_PAGE_SIZE) {
            throw badRequest("size must be between 1 and " + MAX_PAGE_SIZE);
        }
    }

    private static ResponseStatusException badRequest(String message) {
        return new ResponseStatusException(HttpStatus.BAD_REQUEST, message);
    }
}
