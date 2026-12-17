package com.footballometry.backend.football;

import com.footballometry.backend.football.StadiumModels.AllTimePlayer;
import com.footballometry.backend.football.StadiumModels.ClubSeason;
import com.footballometry.backend.football.StadiumModels.PlayerMatchGoals;
import com.footballometry.backend.football.StadiumModels.PlayerSeasonLine;
import com.footballometry.backend.football.StadiumModels.SeasonSummary;
import com.footballometry.backend.football.StadiumModels.Stadium;

import java.util.List;
import java.util.Optional;

public interface StadiumRepository {

    List<Stadium> stadiums();

    Optional<Stadium> stadium(String slug);

    /** The club's season; the latest recorded season when {@code season} is null. */
    Optional<ClubSeason> clubSeason(long teamId, String season);

    List<PlayerSeasonLine> playerSeasons(long playerId);

    /** Every recorded season for the club, newest first. */
    List<SeasonSummary> clubSeasons(long teamId);

    /** Every player recorded for the club, with season-by-season lines. */
    List<AllTimePlayer> allTimePlayers(long teamId);

    /** Matches in which the player scored, newest first. */
    List<PlayerMatchGoals> playerGoals(long playerId);
}
