package com.footballometry.backend.football;

import com.footballometry.backend.football.TouchModels.MatchTouches;
import com.footballometry.backend.football.TouchModels.SeasonTouches;
import com.footballometry.backend.football.TouchModels.TouchPlayer;
import com.footballometry.backend.football.TouchModels.TouchProfile;
import org.junit.jupiter.api.Test;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.time.LocalDate;
import java.util.Collections;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class TouchControllerTest {

    private static final TouchPlayer PLAYER = new TouchPlayer(5503, "Cristiano Ronaldo", 9L, true,
            37, 3398, "2015/2016", "2015/2016", "Left Wing");

    private final FakeRepository repository = new FakeRepository();
    private final MockMvc mockMvc = MockMvcBuilders.standaloneSetup(new TouchController(repository)).build();

    @Test
    void listsPlayersForRealMadridByDefault() throws Exception {
        mockMvc.perform(get("/api/touches/players"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].name").value("Cristiano Ronaldo"));
        assertThat(repository.lastTeam).isEqualTo("Real Madrid");
    }

    @Test
    void rejectsOddTeamNames() throws Exception {
        mockMvc.perform(get("/api/touches/players").param("team", "x; drop table"))
                .andExpect(status().isBadRequest());
    }

    @Test
    void returnsProfileWithRawJsonAndNotFound() throws Exception {
        mockMvc.perform(get("/api/touches/players/5503"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.seasons[0].touchesByPosition['Left Wing'].touches").value(40))
                .andExpect(jsonPath("$.matches[0].touchPoints[0][0]").value(80.5))
                .andExpect(jsonPath("$.matches[0].grid.length()").value(96));
        mockMvc.perform(get("/api/touches/players/1")).andExpect(status().isNotFound());
    }

    private static final class FakeRepository implements TouchRepository {
        String lastTeam;

        @Override
        public List<TouchPlayer> players(String team) {
            lastTeam = team;
            return List.of(PLAYER);
        }

        @Override
        public Optional<TouchProfile> profile(String team, long statsbombPlayerId) {
            if (statsbombPlayerId != 5503) {
                return Optional.empty();
            }
            List<Integer> grid = Collections.nCopies(96, 1);
            String byPosition = "{\"Left Wing\": {\"touches\": 40, \"avg_x\": 80.1, \"avg_y\": 20.2}}";
            SeasonTouches season = new SeasonTouches("2015/2016", 1, 1, 90, 40, 30, 25, 5, 2, 1, 3, 2,
                    20, 2, 0, 1, 0, 2, 80.1, 20.2, grid, byPosition);
            MatchTouches match = new MatchTouches(1, LocalDate.of(2016, 5, 28), "Champions League", "2015/2016",
                    "Atlético Madrid", false, 1, 1, true, 120, List.of("Left Wing"), 40, 30, 25, 5, 0, 1, 3, 2,
                    20, 2, 0, 1, 0, 2, 80.1, 20.2, grid, byPosition, "[[80.5, 20.0]]", "https://example.org");
            return Optional.of(new TouchProfile(PLAYER, List.of(season), List.of(match), "StatsBomb"));
        }
    }
}
