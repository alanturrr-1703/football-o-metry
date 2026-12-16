package com.footballometry.backend.football;

import com.footballometry.backend.football.FootballModels.StandingMatch;
import com.footballometry.backend.football.FootballModels.StandingRow;
import com.footballometry.backend.football.FootballModels.StandingsGroup;
import com.footballometry.backend.football.FootballModels.StandingsPhase;
import com.footballometry.backend.football.FootballModels.TeamRef;
import org.springframework.stereotype.Service;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Builds league and group tables from match results.
 *
 * <p>Sources label stages differently, so each stage is classified first:
 * <ul>
 *   <li>no stage, "Matchday 5", "League, Matchday 5", "league_phase_matchday_5"
 *       &rarr; one league table;</li>
 *   <li>"Group A" (or OpenFootball's "Gruppe A") &rarr; that group's table;</li>
 *   <li>"group_stage", "Group, Matchday 2", "second_group_stage" have no group
 *       letter. In a group stage every team plays only its group-mates, so the
 *       teams connected by matches form exactly one group each; those groups
 *       are numbered in order of their first match.</li>
 * </ul>
 * Knockout, play-off and final matches produce no table. Rows are ordered by
 * points (3 for a win, 1 for a draw), goal difference, goals scored, then name;
 * competition-specific tie-breakers are not applied.
 */
@Service
public class StandingsService {

    static final String LEAGUE = "League";
    static final String GROUP_STAGE = "Group stage";
    static final String SECOND_GROUP_STAGE = "Second group stage";
    private static final List<String> PHASE_ORDER = List.of(LEAGUE, GROUP_STAGE, SECOND_GROUP_STAGE);

    private static final Pattern LEAGUE_STAGE = Pattern.compile(
            "(?i)((League, )?Matchday \\d+|league_phase_matchday_\\d+)?");
    private static final Pattern LETTERED_GROUP = Pattern.compile("(?i)(?:Group|Gruppe) ([A-Z])");
    private static final Pattern UNLETTERED_GROUP = Pattern.compile("(?i)group_stage|Group, Matchday \\d+");
    private static final Pattern SECOND_GROUP = Pattern.compile("(?i)second_group_stage");

    /** Where a match belongs; {@code group} is null when it must be derived or is a single table. */
    record Placement(String phase, String group, boolean derive) {
    }

    static Placement classify(String stage) {
        String label = stage == null ? "" : stage.strip();
        if (LEAGUE_STAGE.matcher(label).matches()) {
            return new Placement(LEAGUE, null, false);
        }
        Matcher lettered = LETTERED_GROUP.matcher(label);
        if (lettered.matches()) {
            return new Placement(GROUP_STAGE, "Group " + lettered.group(1).toUpperCase(), false);
        }
        if (SECOND_GROUP.matcher(label).matches()) {
            return new Placement(SECOND_GROUP_STAGE, null, true);
        }
        if (UNLETTERED_GROUP.matcher(label).matches()) {
            return new Placement(GROUP_STAGE, null, true);
        }
        return null;
    }

    public List<StandingsPhase> tables(List<StandingMatch> matches) {
        // phase -> group name -> matches
        Map<String, Map<String, List<StandingMatch>>> byPhase = new HashMap<>();
        Map<String, List<StandingMatch>> toDerive = new HashMap<>();
        for (StandingMatch match : matches) {
            Placement placement = classify(match.stage());
            if (placement == null) {
                continue;
            }
            if (placement.derive()) {
                toDerive.computeIfAbsent(placement.phase(), key -> new ArrayList<>()).add(match);
            } else {
                byPhase.computeIfAbsent(placement.phase(), key -> new TreeMap<>())
                        .computeIfAbsent(placement.group() == null ? "" : placement.group(),
                                key -> new ArrayList<>())
                        .add(match);
            }
        }
        toDerive.forEach((phase, phaseMatches) ->
                byPhase.computeIfAbsent(phase, key -> new LinkedHashMap<>()).putAll(deriveGroups(phaseMatches)));

        List<StandingsPhase> result = new ArrayList<>();
        for (String phase : PHASE_ORDER) {
            Map<String, List<StandingMatch>> groups = byPhase.get(phase);
            if (groups == null) {
                continue;
            }
            List<StandingsGroup> tables = new ArrayList<>();
            groups.forEach((name, groupMatches) ->
                    tables.add(new StandingsGroup(name.isEmpty() ? null : name, table(groupMatches))));
            result.add(new StandingsPhase(phase, tables));
        }
        return result;
    }

    /** Splits matches into groups by which teams played each other. */
    static Map<String, List<StandingMatch>> deriveGroups(List<StandingMatch> matches) {
        Map<String, String> parent = new HashMap<>();
        for (StandingMatch match : matches) {
            union(parent, match.home().name(), match.away().name());
        }
        Map<String, List<StandingMatch>> byRoot = new HashMap<>();
        for (StandingMatch match : matches) {
            byRoot.computeIfAbsent(find(parent, match.home().name()), key -> new ArrayList<>()).add(match);
        }
        List<List<StandingMatch>> components = new ArrayList<>(byRoot.values());
        components.sort(Comparator
                .comparing((List<StandingMatch> group) -> group.stream()
                        .map(StandingMatch::date).min(LocalDate::compareTo).orElseThrow())
                .thenComparing(group -> group.stream()
                        .map(m -> m.home().name()).min(String::compareTo).orElseThrow()));
        Map<String, List<StandingMatch>> named = new LinkedHashMap<>();
        for (int index = 0; index < components.size(); index++) {
            named.put("Group " + (index + 1), components.get(index));
        }
        return named;
    }

    private static String find(Map<String, String> parent, String name) {
        parent.putIfAbsent(name, name);
        String root = name;
        while (!parent.get(root).equals(root)) {
            root = parent.get(root);
        }
        parent.put(name, root);
        return root;
    }

    private static void union(Map<String, String> parent, String a, String b) {
        String rootA = find(parent, a);
        String rootB = find(parent, b);
        if (!rootA.equals(rootB)) {
            if (rootA.compareTo(rootB) < 0) {
                parent.put(rootB, rootA);
            } else {
                parent.put(rootA, rootB);
            }
        }
    }

    /** One table; every team that appears is listed, even before playing. */
    static List<StandingRow> table(List<StandingMatch> matches) {
        Map<String, Tally> tallies = new LinkedHashMap<>();
        for (StandingMatch match : matches) {
            Tally home = tallies.computeIfAbsent(match.home().name(), key -> new Tally(match.home()));
            Tally away = tallies.computeIfAbsent(match.away().name(), key -> new Tally(match.away()));
            if (!"finished".equals(match.status()) || match.homeScore() == null || match.awayScore() == null) {
                continue;
            }
            home.add(match.homeScore(), match.awayScore());
            away.add(match.awayScore(), match.homeScore());
        }
        List<Tally> ordered = new ArrayList<>(tallies.values());
        ordered.sort(Comparator
                .comparingInt(Tally::points).reversed()
                .thenComparing(Comparator.comparingInt(Tally::goalDifference).reversed())
                .thenComparing(Comparator.comparingInt((Tally t) -> t.goalsFor).reversed())
                .thenComparing(t -> t.team.name()));
        List<StandingRow> rows = new ArrayList<>();
        for (int index = 0; index < ordered.size(); index++) {
            Tally t = ordered.get(index);
            rows.add(new StandingRow(index + 1, t.team, t.played, t.won, t.drawn, t.lost,
                    t.goalsFor, t.goalsAgainst, t.goalDifference(), t.points()));
        }
        return rows;
    }

    private static final class Tally {
        final TeamRef team;
        int played;
        int won;
        int drawn;
        int lost;
        int goalsFor;
        int goalsAgainst;

        Tally(TeamRef team) {
            this.team = team;
        }

        void add(int scored, int conceded) {
            played++;
            goalsFor += scored;
            goalsAgainst += conceded;
            if (scored > conceded) {
                won++;
            } else if (scored == conceded) {
                drawn++;
            } else {
                lost++;
            }
        }

        int points() {
            return won * 3 + drawn;
        }

        int goalDifference() {
            return goalsFor - goalsAgainst;
        }
    }
}
