package com.footballometry.backend.football;

import com.footballometry.backend.football.TouchModels.TouchPlayer;
import com.footballometry.backend.football.TouchModels.TouchProfile;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.util.List;
import java.util.regex.Pattern;

/** Touch maps and per-match event statistics (StatsBomb Open Data). */
@RestController
@RequestMapping("/api/touches")
public class TouchController {

    static final String DEFAULT_TEAM = "Real Madrid";
    private static final Pattern TEAM = Pattern.compile("[\\p{L} .'-]{1,60}");

    private final TouchRepository repository;

    public TouchController(TouchRepository repository) {
        this.repository = repository;
    }

    @GetMapping("/players")
    public List<TouchPlayer> players(@RequestParam(defaultValue = DEFAULT_TEAM) String team) {
        return repository.players(validTeam(team));
    }

    @GetMapping("/players/{statsbombPlayerId}")
    public TouchProfile profile(
            @PathVariable long statsbombPlayerId,
            @RequestParam(defaultValue = DEFAULT_TEAM) String team) {
        return repository.profile(validTeam(team), statsbombPlayerId)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "No event data for this player"));
    }

    private static String validTeam(String team) {
        String value = team.strip();
        if (!TEAM.matcher(value).matches()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "invalid team");
        }
        return value;
    }
}
