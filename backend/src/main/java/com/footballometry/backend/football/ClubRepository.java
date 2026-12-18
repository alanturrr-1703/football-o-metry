package com.footballometry.backend.football;

import com.footballometry.backend.football.ClubModels.AlumniPage;
import com.footballometry.backend.football.ClubModels.CareerSpell;
import com.footballometry.backend.football.ClubModels.ClubDetail;
import com.footballometry.backend.football.ClubModels.ClubSummary;
import com.footballometry.backend.football.ClubModels.PlayerPage;
import com.footballometry.backend.football.ClubModels.PlayerPhoto;
import com.footballometry.backend.football.ClubModels.PlayerQuery;
import com.footballometry.backend.football.ClubModels.PlayerSummary;

import java.util.List;
import java.util.Optional;

public interface ClubRepository {

    /** The most recent season in the database, such as "2026/27". */
    Optional<String> latestSeason();

    List<ClubSummary> clubs(String season);

    Optional<ClubDetail> club(long teamId);

    /** Players at the club now, plus its players out on loan elsewhere. */
    List<PlayerSummary> players(long teamId);

    Optional<PlayerPhoto> playerPhoto(long playerId);

    PlayerPage players(PlayerQuery query);

    Optional<PlayerSummary> player(long playerId);

    List<CareerSpell> career(long playerId);

    /** Players who once played for the club and are not there now. */
    AlumniPage alumni(long teamId, int page, int size);
}
