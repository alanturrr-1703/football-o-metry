package com.footballometry.backend.football;

import com.footballometry.backend.football.FootballModels.CompetitionSummary;
import com.footballometry.backend.football.FootballModels.MatchDetail;
import com.footballometry.backend.football.FootballModels.MatchPage;
import com.footballometry.backend.football.FootballModels.MatchQuery;
import com.footballometry.backend.football.FootballModels.MatchSummary;
import com.footballometry.backend.football.FootballModels.SeasonSummary;
import com.footballometry.backend.football.FootballModels.StandingMatch;
import com.footballometry.backend.football.FootballModels.TeamLogo;
import com.footballometry.backend.football.FootballModels.TeamRef;
import org.junit.jupiter.api.Test;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;

import java.time.LocalDate;
import java.time.LocalTime;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

class FootballControllerTest {

    private static final MatchSummary MATCH = new MatchSummary(
            7L, "E0", "Premier League", "2025/26",
            LocalDate.of(2026, 5, 24), LocalTime.of(16, 0), null, "finished",
            new TeamRef(1L, "Arsenal", true), new TeamRef(2L, "Chelsea", false),
            2, 1, 1, 0, null, null, false);

    private final FakeRepository repository = new FakeRepository();
    private final MockMvc mockMvc = MockMvcBuilders
            .standaloneSetup(new FootballController(repository, new StandingsService()))
            .build();

    @Test
    void listsMatchesWithNormalisedFilters() throws Exception {
        mockMvc.perform(get("/api/matches")
                        .param("competition", "E0")
                        .param("season", "2025/26")
                        .param("team", "  arsenal ")
                        .param("status", "")
                        .param("page", "2")
                        .param("size", "25"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].home.name").value("Arsenal"))
                .andExpect(jsonPath("$.items[0].date").value("2026-05-24"))
                .andExpect(jsonPath("$.items[0].homeScore").value(2));

        assertThat(repository.lastQuery)
                .isEqualTo(new MatchQuery("E0", "2025/26", "arsenal", null, null, 2, 25));
    }

    @Test
    void rejectsInvalidMatchFilters() throws Exception {
        mockMvc.perform(get("/api/matches").param("size", "500")).andExpect(status().isBadRequest());
        mockMvc.perform(get("/api/matches").param("page", "-1")).andExpect(status().isBadRequest());
        mockMvc.perform(get("/api/matches").param("status", "live")).andExpect(status().isBadRequest());
        mockMvc.perform(get("/api/matches").param("season", "2025")).andExpect(status().isBadRequest());
        mockMvc.perform(get("/api/matches").param("competition", "e0; drop")).andExpect(status().isBadRequest());
        mockMvc.perform(get("/api/matches").param("team", "x".repeat(101))).andExpect(status().isBadRequest());
        assertThat(repository.lastQuery).isNull();
    }

    @Test
    void returnsMatchDetailWithRawStats() throws Exception {
        mockMvc.perform(get("/api/matches/7"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.match.id").value(7))
                .andExpect(jsonPath("$.homeStats.shots").value(11))
                .andExpect(jsonPath("$.statsSource").value("StatsBomb"));
        mockMvc.perform(get("/api/matches/8")).andExpect(status().isNotFound());
    }

    @Test
    void servesLogoWithSafeHeaders() throws Exception {
        mockMvc.perform(get("/api/teams/1/logo"))
                .andExpect(status().isOk())
                .andExpect(content().contentType("image/svg+xml"))
                .andExpect(header().string("X-Content-Type-Options", "nosniff"))
                .andExpect(header().string("Content-Security-Policy",
                        org.hamcrest.Matchers.containsString("sandbox")));
        mockMvc.perform(get("/api/teams/2/logo")).andExpect(status().isNotFound());
    }

    @Test
    void standingsRequireValidCompetitionAndSeason() throws Exception {
        mockMvc.perform(get("/api/standings").param("competition", "E0").param("season", "2025/26"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].name").value("League"))
                .andExpect(jsonPath("$[0].groups[0].rows[0].team.name").value("Arsenal"))
                .andExpect(jsonPath("$[0].groups[0].rows[0].points").value(3));
        mockMvc.perform(get("/api/standings").param("competition", "E0").param("season", "bad"))
                .andExpect(status().isBadRequest());
    }

    private static final class FakeRepository implements FootballRepository {
        MatchQuery lastQuery;

        @Override
        public List<CompetitionSummary> competitions() {
            return List.of(new CompetitionSummary("E0", "Premier League",
                    List.of(new SeasonSummary("2025/26", 2025, 380))));
        }

        @Override
        public MatchPage matches(MatchQuery query) {
            lastQuery = query;
            return new MatchPage(List.of(MATCH), query.page(), query.size(), 1);
        }

        @Override
        public Optional<MatchDetail> match(long matchId) {
            return matchId == 7
                    ? Optional.of(new MatchDetail(MATCH, "{\"shots\": 11}", "{\"shots\": 4}",
                            "StatsBomb", "https://example.test/events/1.json", "research use",
                            "football-data", "https://example.test", "terms"))
                    : Optional.empty();
        }

        @Override
        public List<StandingMatch> standingMatches(String competition, String season) {
            return List.of(new StandingMatch(MATCH.date(), null, "finished",
                    MATCH.home(), MATCH.away(), 2, 1));
        }

        @Override
        public Optional<TeamLogo> teamLogo(long teamId) {
            return teamId == 1
                    ? Optional.of(new TeamLogo("<svg/>".getBytes(), "image/svg+xml", "abc"))
                    : Optional.empty();
        }
    }
}
