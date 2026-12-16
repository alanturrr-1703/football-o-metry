package com.footballometry.backend.football;

import com.footballometry.backend.football.FootballModels.CompetitionSummary;
import com.footballometry.backend.football.FootballModels.MatchDetail;
import com.footballometry.backend.football.FootballModels.MatchPage;
import com.footballometry.backend.football.FootballModels.MatchQuery;
import com.footballometry.backend.football.FootballModels.StandingMatch;
import com.footballometry.backend.football.FootballModels.TeamLogo;

import java.util.List;
import java.util.Optional;

public interface FootballRepository {

    List<CompetitionSummary> competitions();

    MatchPage matches(MatchQuery query);

    Optional<MatchDetail> match(long matchId);

    /** All matches of a competition season, oldest first, for building tables. */
    List<StandingMatch> standingMatches(String competition, String season);

    Optional<TeamLogo> teamLogo(long teamId);
}
