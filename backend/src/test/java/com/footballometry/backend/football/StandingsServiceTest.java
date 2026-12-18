package com.footballometry.backend.football;

import com.footballometry.backend.football.FootballModels.StandingMatch;
import com.footballometry.backend.football.FootballModels.StandingsPhase;
import com.footballometry.backend.football.FootballModels.TeamRef;
import org.junit.jupiter.api.Test;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class StandingsServiceTest {

    private final StandingsService service = new StandingsService();

    private static StandingMatch match(String stage, String home, String away, Integer hs, Integer as, int day) {
        return new StandingMatch(LocalDate.of(2005, 9, day), stage, hs == null ? "scheduled" : "finished",
                new TeamRef(null, home, false), new TeamRef(null, away, false), hs, as);
    }

    @Test
    void classifiesEveryStageFormatTheSourcesUse() {
        assertThat(StandingsService.classify(null).phase()).isEqualTo(StandingsService.LEAGUE);
        assertThat(StandingsService.classify("Matchday 16").phase()).isEqualTo(StandingsService.LEAGUE);
        assertThat(StandingsService.classify("League, Matchday 3").phase()).isEqualTo(StandingsService.LEAGUE);
        assertThat(StandingsService.classify("league_phase_matchday_7").phase()).isEqualTo(StandingsService.LEAGUE);
        assertThat(StandingsService.classify("Gruppe G").group()).isEqualTo("Group G");
        assertThat(StandingsService.classify("Group, Matchday 2").derive()).isTrue();
        assertThat(StandingsService.classify("second_group_stage").phase()).isEqualTo(StandingsService.SECOND_GROUP_STAGE);
        assertThat(StandingsService.classify("Finals, Semifinals")).isNull();
        assertThat(StandingsService.classify("Playoffs, Matchday 1")).isNull();
        assertThat(StandingsService.classify("knockout_stage")).isNull();
    }

    @Test
    void ordersByPointsGoalDifferenceThenGoalsScored() {
        List<StandingsPhase> phases = service.tables(List.of(
                match(null, "A", "B", 2, 0, 1),
                match(null, "C", "D", 3, 1, 1),
                match(null, "B", "D", 1, 1, 8),
                match(null, "A", "C", null, null, 15)));
        var rows = phases.get(0).groups().get(0).rows();
        assertThat(rows).extracting(r -> r.team().name()).containsExactly("C", "A", "D", "B"); // D and B level on points and GD; D scored more
        assertThat(rows.get(0).points()).isEqualTo(3);
        assertThat(rows.get(1).played()).isEqualTo(1); // the unplayed fixture does not count
    }

    @Test
    void derivesUnletteredGroupsFromWhoPlayedWhom() {
        List<StandingMatch> matches = new ArrayList<>();
        String[][] groups = {{"Real", "Lyon", "Rosenborg", "Olympiacos"}, {"Arsenal", "Ajax", "Sparta", "Thun"}};
        int day = 1;
        for (String[] group : groups) {
            for (int i = 0; i < group.length; i++) {
                for (int j = i + 1; j < group.length; j++) {
                    matches.add(match("group_stage", group[i], group[j], 1, 0, day));
                }
            }
            day++;
        }
        matches.add(match("knockout_stage", "Real", "Arsenal", 0, 1, 20));

        List<StandingsPhase> phases = service.tables(matches);
        assertThat(phases).hasSize(1);
        assertThat(phases.get(0).name()).isEqualTo(StandingsService.GROUP_STAGE);
        assertThat(phases.get(0).groups()).extracting(g -> g.name()).containsExactly("Group 1", "Group 2");
        assertThat(phases.get(0).groups().get(0).rows())
                .extracting(r -> r.team().name())
                .containsExactlyInAnyOrder("Real", "Lyon", "Rosenborg", "Olympiacos");
    }

    @Test
    void keepsLetteredGroupsInLetterOrderAndSeparatesPhases() {
        List<StandingsPhase> phases = service.tables(List.of(
                match("Group B", "C", "D", 1, 0, 1),
                match("Group A", "A", "B", 1, 0, 1),
                match("second_group_stage", "A", "C", 2, 2, 20)));
        assertThat(phases).extracting(StandingsPhase::name)
                .containsExactly(StandingsService.GROUP_STAGE, StandingsService.SECOND_GROUP_STAGE);
        assertThat(phases.get(0).groups()).extracting(g -> g.name()).containsExactly("Group A", "Group B");
    }
}
