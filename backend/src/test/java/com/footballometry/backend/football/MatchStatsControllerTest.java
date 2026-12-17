package com.footballometry.backend.football;

import com.footballometry.backend.football.FootballModels.TeamRef;
import com.footballometry.backend.football.MatchStatsModels.FixtureDetail;
import com.footballometry.backend.football.MatchStatsModels.LineupPlayer;
import com.footballometry.backend.football.MatchStatsModels.LineupSide;
import com.footballometry.backend.football.MatchStatsModels.MatchEvent;
import com.footballometry.backend.football.MatchStatsModels.PlayerMatchLine;
import com.footballometry.backend.football.MatchStatsModels.PlayerNumbers;
import org.junit.jupiter.api.Test;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class MatchStatsControllerTest {

    private static final TeamRef MADRID = new TeamRef(440L, "Real Madrid CF", true);
    private static final PlayerNumbers JUDE = new PlayerNumbers(true, false, 90, "M", 5, new BigDecimal("8.4"), 2, 0,
            3, 2, 51, 2, 45, 1, 2, null, 12, 7, 3, 2, 2, 1, null, 1, 0, null, null, 0, 0);
    private static final OffsetDateTime KICKOFF = OffsetDateTime.parse("2023-08-25T19:30:00Z");

    private final MockMvc mockMvc = MockMvcBuilders.standaloneSetup(new MatchStatsController(new MatchStatsRepository() {
        @Override
        public List<PlayerMatchLine> playerMatches(long playerId) {
            return List.of(new PlayerMatchLine(1035, KICKOFF, "2023/24", "La Liga", "Regular Season - 3", MADRID,
                    "Celta Vigo", true, 3, 1, 77L, JUDE));
        }

        @Override
        public Optional<FixtureDetail> fixture(int fixtureId) {
            if (fixtureId != 1035) {
                return Optional.empty();
            }
            LineupSide home = new LineupSide("Real Madrid", MADRID, "4-3-1-2", 3,
                    List.of(new LineupPlayer(18907, 9L, true, "J. Bellingham", "3:2", JUDE)));
            LineupSide away = new LineupSide("Celta Vigo", null, "4-4-2", 1, List.of());
            return Optional.of(new FixtureDetail(1035, KICKOFF, "2023/24", "La Liga", "Regular Season - 3",
                    "Estadio Santiago Bernabéu", "J. Martínez", 77L, home, away,
                    List.of(new MatchEvent(51, null, "home", "J. Bellingham", 9L, null, "Goal", "Normal Goal")),
                    "API-Football (api-sports.io)"));
        }
    })).build();

    @Test
    void listsAPlayersMatches() throws Exception {
        mockMvc.perform(get("/api/players/9/matches"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].opponent").value("Celta Vigo"))
                .andExpect(jsonPath("$[0].numbers.rating").value(8.4))
                .andExpect(jsonPath("$[0].numbers.goals").value(2));
    }

    @Test
    void returnsLineupsAndEvents() throws Exception {
        mockMvc.perform(get("/api/fixtures/1035"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.home.formation").value("4-3-1-2"))
                .andExpect(jsonPath("$.home.players[0].grid").value("3:2"))
                .andExpect(jsonPath("$.events[0].type").value("Goal"));
        mockMvc.perform(get("/api/fixtures/1")).andExpect(status().isNotFound());
    }
}
