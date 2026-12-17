package com.footballometry.backend.football;

import com.footballometry.backend.football.MatchStatsModels.FixtureDetail;
import com.footballometry.backend.football.MatchStatsModels.PlayerMatchLine;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.util.List;

@RestController
@RequestMapping("/api")
public class MatchStatsController {

    private final MatchStatsRepository repository;

    public MatchStatsController(MatchStatsRepository repository) {
        this.repository = repository;
    }

    @GetMapping("/players/{id}/matches")
    public List<PlayerMatchLine> playerMatches(@PathVariable long id) {
        return repository.playerMatches(id);
    }

    /** Line-ups, events and every player's numbers for one API-Football fixture. */
    @GetMapping("/fixtures/{id}")
    public FixtureDetail fixture(@PathVariable int id) {
        return repository.fixture(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "No line-ups for this match"));
    }
}
