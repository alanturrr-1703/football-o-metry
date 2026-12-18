package com.footballometry.backend.football;

import com.footballometry.backend.football.TouchModels.TouchPlayer;
import com.footballometry.backend.football.TouchModels.TouchProfile;

import java.util.List;
import java.util.Optional;

public interface TouchRepository {

    /** Players of the team with event data, most minutes first. */
    List<TouchPlayer> players(String team);

    Optional<TouchProfile> profile(String team, long statsbombPlayerId);
}
