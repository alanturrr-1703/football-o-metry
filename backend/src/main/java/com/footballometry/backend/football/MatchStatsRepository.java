package com.footballometry.backend.football;

import com.footballometry.backend.football.MatchStatsModels.FixtureDetail;
import com.footballometry.backend.football.MatchStatsModels.PlayerMatchLine;

import java.util.List;
import java.util.Optional;

public interface MatchStatsRepository {

    /** Every match API-Football recorded for the player, newest first. */
    List<PlayerMatchLine> playerMatches(long playerId);

    Optional<FixtureDetail> fixture(int fixtureId);
}
