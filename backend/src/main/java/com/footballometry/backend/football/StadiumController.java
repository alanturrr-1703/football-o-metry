package com.footballometry.backend.football;

import com.footballometry.backend.football.StadiumModels.AllTimePlayer;
import com.footballometry.backend.football.StadiumModels.ClubSeason;
import com.footballometry.backend.football.StadiumModels.PlayerMatchGoals;
import com.footballometry.backend.football.StadiumModels.PlayerSeasonLine;
import com.footballometry.backend.football.StadiumModels.SeasonSummary;
import com.footballometry.backend.football.StadiumModels.Stadium;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.util.List;
import java.util.regex.Pattern;

@RestController
@RequestMapping("/api")
public class StadiumController {

    private static final Pattern SLUG = Pattern.compile("[a-z0-9-]{1,40}");
    private static final Pattern SEASON = Pattern.compile("\\d{4}/\\d{2}");

    private final StadiumRepository repository;

    public StadiumController(StadiumRepository repository) {
        this.repository = repository;
    }

    @GetMapping("/stadiums")
    public List<Stadium> stadiums() {
        return repository.stadiums();
    }

    @GetMapping("/stadiums/{slug}")
    public Stadium stadium(@PathVariable String slug) {
        if (!SLUG.matcher(slug).matches()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "invalid stadium");
        }
        return repository.stadium(slug)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "Stadium not found"));
    }

    /** The club's season from its season article: squad statistics and every match. */
    @GetMapping("/clubs/{id}/season")
    public ClubSeason clubSeason(@PathVariable long id, @RequestParam(required = false) String season) {
        if (season != null && !SEASON.matcher(season).matches()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "invalid season");
        }
        return repository.clubSeason(id, season)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "No season data for this club"));
    }

    @GetMapping("/players/{id}/seasons")
    public List<PlayerSeasonLine> playerSeasons(@PathVariable long id) {
        return repository.playerSeasons(id);
    }

    @GetMapping("/clubs/{id}/seasons")
    public List<SeasonSummary> clubSeasons(@PathVariable long id) {
        return repository.clubSeasons(id);
    }

    @GetMapping("/clubs/{id}/all-time")
    public List<AllTimePlayer> allTimePlayers(@PathVariable long id) {
        return repository.allTimePlayers(id);
    }

    @GetMapping("/players/{id}/goals")
    public List<PlayerMatchGoals> playerGoals(@PathVariable long id) {
        return repository.playerGoals(id);
    }
}
