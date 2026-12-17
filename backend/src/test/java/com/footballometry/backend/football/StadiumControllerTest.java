package com.footballometry.backend.football;

import com.footballometry.backend.football.FootballModels.TeamRef;
import com.footballometry.backend.football.StadiumModels.AllTimePlayer;
import com.footballometry.backend.football.StadiumModels.ClubSeason;
import com.footballometry.backend.football.StadiumModels.PlayerMatchGoals;
import com.footballometry.backend.football.StadiumModels.CompetitionLine;
import com.footballometry.backend.football.StadiumModels.PlayerSeasonLine;
import com.footballometry.backend.football.StadiumModels.SeasonGoal;
import com.footballometry.backend.football.StadiumModels.SeasonLines;
import com.footballometry.backend.football.StadiumModels.SeasonMatch;
import com.footballometry.backend.football.StadiumModels.SeasonSummary;
import com.footballometry.backend.football.StadiumModels.SquadLine;
import com.footballometry.backend.football.StadiumModels.Stadium;
import org.junit.jupiter.api.Test;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.time.LocalDate;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class StadiumControllerTest {

    private static final TeamRef MADRID = new TeamRef(440L, "Real Madrid CF", true);
    private static final Stadium BERNABEU = new Stadium(1, "bernabeu", "Estadio Santiago Bernabéu", MADRID, "Madrid",
            LocalDate.of(1947, 12, 14), 83186, "2026/27", 11, 72000, "Av. de Concha Espina 1", "grass", true,
            "https://en.wikipedia.org/wiki/x", "CC BY-SA 4.0");

    private final FakeRepository repository = new FakeRepository();
    private final MockMvc mockMvc = MockMvcBuilders.standaloneSetup(new StadiumController(repository)).build();

    @Test
    void listsAndFindsStadiums() throws Exception {
        mockMvc.perform(get("/api/stadiums"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].slug").value("bernabeu"))
                .andExpect(jsonPath("$[0].capacity").value(83186));
        mockMvc.perform(get("/api/stadiums/bernabeu")).andExpect(jsonPath("$.team.id").value(440));
        mockMvc.perform(get("/api/stadiums/camp-nou")).andExpect(status().isNotFound());
        mockMvc.perform(get("/api/stadiums/Bad Slug!")).andExpect(status().isBadRequest());
    }

    @Test
    void returnsTheClubSeasonAndValidatesTheSeason() throws Exception {
        mockMvc.perform(get("/api/clubs/440/season"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.players[0].total.goals").value(23))
                .andExpect(jsonPath("$.matches[0].goals[0].minute").value("40"));
        assertThat(repository.lastSeason).isNull();
        mockMvc.perform(get("/api/clubs/440/season").param("season", "2026/27")).andExpect(status().isOk());
        assertThat(repository.lastSeason).isEqualTo("2026/27");
        mockMvc.perform(get("/api/clubs/440/season").param("season", "x")).andExpect(status().isBadRequest());
        mockMvc.perform(get("/api/clubs/1/season")).andExpect(status().isNotFound());
    }

    @Test
    void listsAPlayersSeasons() throws Exception {
        mockMvc.perform(get("/api/players/7/seasons"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].line.competition").value("La Liga"));
    }

    @Test
    void listsSeasonsAllTimePlayersAndGoals() throws Exception {
        mockMvc.perform(get("/api/clubs/440/seasons"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].season").value("2026/27"))
                .andExpect(jsonPath("$[0].topScorer").value("Kylian Mbappé"));
        mockMvc.perform(get("/api/clubs/440/all-time"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].firstSeason").value("1999/00"))
                .andExpect(jsonPath("$[0].seasons[0].total.appearances").value(50));
        mockMvc.perform(get("/api/players/7/goals"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].minutes[1]").value("90+2"));
    }

    private static final class FakeRepository implements StadiumRepository {
        String lastSeason = "unset";

        @Override
        public List<Stadium> stadiums() {
            return List.of(BERNABEU);
        }

        @Override
        public Optional<Stadium> stadium(String slug) {
            return "bernabeu".equals(slug) ? Optional.of(BERNABEU) : Optional.empty();
        }

        @Override
        public Optional<ClubSeason> clubSeason(long teamId, String season) {
            lastSeason = season;
            if (teamId != 440) {
                return Optional.empty();
            }
            CompetitionLine line = new CompetitionLine("La Liga", 17, 15, 3, 0, 0, 0);
            SquadLine mbappe = new SquadLine("Kylian Mbappé", 7L, true, 10, "FW", "FRA",
                    new CompetitionLine("All competitions", 23, 23, 3, 0, 0, 0), List.of(line));
            SeasonMatch match = new SeasonMatch(LocalDate.of(2026, 8, 26), "21:00", "La Liga", "2", "Real Sociedad",
                    true, 4, 1, "W", "Bernabéu", 72226, "Mateo Busquets Ferrer", null, 99L, 1035, null,
                    List.of(new SeasonGoal("Mbappé", 7L, "40", false, false, true)));
            return Optional.of(new ClubSeason(MADRID, "2026/27", "13 December 2026", "https://x", "CC BY-SA 4.0",
                    List.of(mbappe), List.of(match)));
        }

        @Override
        public List<PlayerSeasonLine> playerSeasons(long playerId) {
            return List.of(new PlayerSeasonLine("2026/27", MADRID, new CompetitionLine("La Liga", 17, 15, 3, 0, 0, 0)));
        }

        @Override
        public List<SeasonSummary> clubSeasons(long teamId) {
            return List.of(new SeasonSummary("2026/27", 23, 19, 1, 3, 66, 24, 11, 73047, "Kylian Mbappé", 7L, 23,
                    26));
        }

        @Override
        public List<AllTimePlayer> allTimePlayers(long teamId) {
            CompetitionLine line = new CompetitionLine("All competitions", 50, 2, 1, 0, 0, 20);
            return List.of(new AllTimePlayer("Iker Casillas", 9L, true, "GK", "ESP", "1999/00", "2014/15", line,
                    List.of(line), List.of(new SeasonLines("2014/15", line, List.of(line)))));
        }

        @Override
        public List<PlayerMatchGoals> playerGoals(long playerId) {
            return List.of(new PlayerMatchGoals(LocalDate.of(2026, 12, 6), "2026/27", MADRID, "La Liga", "15",
                    "Girona FC", true, "Santiago Bernabéu", 3, 0, "W", null, List.of("12", "90+2"), 1));
        }
    }
}
