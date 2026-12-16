package com.footballometry.backend.football;

import com.footballometry.backend.football.ClubModels.AlumniPage;
import com.footballometry.backend.football.ClubModels.Alumnus;
import com.footballometry.backend.football.ClubModels.CareerSpell;
import com.footballometry.backend.football.ClubModels.ClubDetail;
import com.footballometry.backend.football.ClubModels.ClubSummary;
import com.footballometry.backend.football.ClubModels.PlayerPage;
import com.footballometry.backend.football.ClubModels.PlayerPhoto;
import com.footballometry.backend.football.ClubModels.PlayerQuery;
import com.footballometry.backend.football.ClubModels.PlayerSummary;
import com.footballometry.backend.football.FootballModels.TeamRef;
import org.junit.jupiter.api.Test;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.time.LocalDate;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class ClubControllerTest {

    private final FakeRepository repository = new FakeRepository();
    private final MockMvc mockMvc = MockMvcBuilders.standaloneSetup(new ClubController(repository)).build();

    @Test
    void listsClubsForTheLatestSeasonByDefault() throws Exception {
        mockMvc.perform(get("/api/clubs"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].name").value("Arsenal FC"))
                .andExpect(jsonPath("$[0].competitions[1]").value("UCL"));
        assertThat(repository.lastSeason).isEqualTo("2026/27");
    }

    @Test
    void rejectsMalformedSeason() throws Exception {
        mockMvc.perform(get("/api/clubs").param("season", "2026"))
                .andExpect(status().isBadRequest());
    }

    @Test
    void returnsClubAndNotFound() throws Exception {
        mockMvc.perform(get("/api/clubs/1"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.leagueCompetition").value("E0"));
        mockMvc.perform(get("/api/clubs/99")).andExpect(status().isNotFound());
    }

    @Test
    void listsPlayersIncludingLoans() throws Exception {
        mockMvc.perform(get("/api/clubs/1/players"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].name").value("Loaned Player"))
                .andExpect(jsonPath("$[0].onLoan").value(true))
                .andExpect(jsonPath("$[0].current.name").value("St Mirren"))
                .andExpect(jsonPath("$[0].loanFrom.id").value(1))
                .andExpect(jsonPath("$[0].dateOfBirth").value("2005-02-01"));
    }

    @Test
    void servesPhotoWithCachingHeaders() throws Exception {
        mockMvc.perform(get("/api/players/5/photo"))
                .andExpect(status().isOk())
                .andExpect(content().contentType("image/jpeg"))
                .andExpect(header().string("ETag", "\"abc\""))
                .andExpect(header().string("X-Content-Type-Options", "nosniff"));
        mockMvc.perform(get("/api/players/6/photo")).andExpect(status().isNotFound());
    }

    @Test
    void searchesPlayersWithNormalisedFilters() throws Exception {
        mockMvc.perform(get("/api/players").param("q", "  saka ").param("position", "fw")
                        .param("onLoan", "false").param("status", "former").param("page", "1").param("size", "24"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].name").value("Loaned Player"));
        assertThat(repository.lastQuery).isEqualTo(new PlayerQuery("saka", null, "FW", false, "former", 1, 24));
    }

    @Test
    void rejectsBadPlayerFilters() throws Exception {
        mockMvc.perform(get("/api/players").param("position", "ST")).andExpect(status().isBadRequest());
        mockMvc.perform(get("/api/players").param("status", "retired")).andExpect(status().isBadRequest());
        mockMvc.perform(get("/api/players").param("size", "500")).andExpect(status().isBadRequest());
        mockMvc.perform(get("/api/players").param("q", "x".repeat(101))).andExpect(status().isBadRequest());
    }

    @Test
    void returnsPlayerAndNotFound() throws Exception {
        mockMvc.perform(get("/api/players/3"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.loanFrom.name").value("Arsenal FC"));
        mockMvc.perform(get("/api/players/4")).andExpect(status().isNotFound());
    }

    @Test
    void returnsCareerWithUnlinkedClubs() throws Exception {
        mockMvc.perform(get("/api/players/3/career"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[1].team.name").value("Inter Miami CF"))
                .andExpect(jsonPath("$[1].team.id").doesNotExist())
                .andExpect(jsonPath("$[1].endYear").doesNotExist());
    }

    @Test
    void listsFormerPlayersOfAClub() throws Exception {
        mockMvc.perform(get("/api/clubs/1/former").param("page", "0"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items[0].fromYear").value(2004))
                .andExpect(jsonPath("$.items[0].player.name").value("Loaned Player"));
        mockMvc.perform(get("/api/clubs/1/former").param("size", "0")).andExpect(status().isBadRequest());
    }

    private static final class FakeRepository implements ClubRepository {
        String lastSeason;
        PlayerQuery lastQuery;

        @Override
        public Optional<String> latestSeason() {
            return Optional.of("2026/27");
        }

        @Override
        public List<ClubSummary> clubs(String season) {
            lastSeason = season;
            return List.of(new ClubSummary(1, "Arsenal FC", true, List.of("E0", "UCL"), 30));
        }

        @Override
        public Optional<ClubDetail> club(long teamId) {
            if (teamId != 1) {
                return Optional.empty();
            }
            return Optional.of(new ClubDetail(1, "Arsenal FC", true, "2026/27", List.of(), "E0",
                    10, 28, 30, null));
        }

        @Override
        public List<PlayerSummary> players(long teamId) {
            return List.of(new PlayerSummary(3, "Loaned Player", "ENG", "FW", LocalDate.of(2005, 2, 1),
                    null, "first_team", new TeamRef(null, "St Mirren", false), true,
                    new TeamRef(1L, "Arsenal FC", true), "30 June 2027", null, false,
                    null, null, null, null));
        }

        @Override
        public PlayerPage players(PlayerQuery query) {
            lastQuery = query;
            return new PlayerPage(players(1), query.page(), query.size(), 1);
        }

        @Override
        public Optional<PlayerSummary> player(long playerId) {
            return playerId == 3 ? Optional.of(players(1).get(0)) : Optional.empty();
        }

        @Override
        public List<CareerSpell> career(long playerId) {
            return List.of(
                    new CareerSpell(new TeamRef(1L, "FC Barcelona", true), 2004, 2021, false),
                    new CareerSpell(new TeamRef(null, "Inter Miami CF", false), 2023, null, false));
        }

        @Override
        public AlumniPage alumni(long teamId, int page, int size) {
            return new AlumniPage(List.of(new Alumnus(players(1).get(0), 2004, 2021)), page, size, 1);
        }

        @Override
        public Optional<PlayerPhoto> playerPhoto(long playerId) {
            return playerId == 5
                    ? Optional.of(new PlayerPhoto(new byte[] {1, 2}, "image/jpeg", "abc"))
                    : Optional.empty();
        }
    }
}
