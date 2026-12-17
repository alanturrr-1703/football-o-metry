BEGIN;

-- Stadiums shown in the app. Facts come from the stadium's Wikipedia infobox.
CREATE TABLE IF NOT EXISTS football.stadiums (
    stadium_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    slug text NOT NULL UNIQUE,
    name text NOT NULL,
    team_id bigint REFERENCES football.teams (team_id) ON DELETE SET NULL,
    city text,
    opened date,
    capacity integer,
    wikipedia_title text,
    source_url text,
    source_license text,
    source_retrieved_at timestamptz
);

-- A club's season from its Wikipedia season article: per-player, per-competition totals.
CREATE TABLE IF NOT EXISTS football.player_season_stats (
    team_id bigint NOT NULL REFERENCES football.teams (team_id) ON DELETE CASCADE,
    season text NOT NULL,
    competition text NOT NULL,
    player_name text NOT NULL,
    player_id bigint REFERENCES football.players (player_id) ON DELETE SET NULL,
    wikipedia_title text,
    shirt_number smallint,
    position text,
    nationality text,
    appearances smallint NOT NULL DEFAULT 0,
    goals smallint NOT NULL DEFAULT 0,
    yellow_cards smallint NOT NULL DEFAULT 0,
    second_yellows smallint NOT NULL DEFAULT 0,
    red_cards smallint NOT NULL DEFAULT 0,
    clean_sheets smallint NOT NULL DEFAULT 0,
    updated_label text,
    source_url text NOT NULL,
    source_license text NOT NULL,
    source_retrieved_at timestamptz NOT NULL,
    PRIMARY KEY (team_id, season, competition, player_name)
);
CREATE INDEX IF NOT EXISTS player_season_stats_player_idx ON football.player_season_stats (player_id);

-- The club's matches that season, as the article records them (scorers, venue, attendance).
CREATE TABLE IF NOT EXISTS football.club_season_matches (
    team_id bigint NOT NULL REFERENCES football.teams (team_id) ON DELETE CASCADE,
    season text NOT NULL,
    competition text NOT NULL,
    round text,
    match_date date NOT NULL,
    kickoff text,
    opponent text NOT NULL,
    home boolean NOT NULL,
    team_score smallint,
    opponent_score smallint,
    result text,
    stadium text,
    attendance integer,
    referee text,
    note text,
    match_id bigint REFERENCES football.matches (match_id) ON DELETE SET NULL,
    report_url text,
    source_url text NOT NULL,
    source_license text NOT NULL,
    source_retrieved_at timestamptz NOT NULL,
    PRIMARY KEY (team_id, match_date, opponent)
);
CREATE INDEX IF NOT EXISTS club_season_matches_season_idx ON football.club_season_matches (team_id, season);

CREATE TABLE IF NOT EXISTS football.club_season_goals (
    team_id bigint NOT NULL,
    match_date date NOT NULL,
    opponent text NOT NULL,
    ordinal smallint NOT NULL,
    for_team boolean NOT NULL,
    scorer text NOT NULL,
    player_id bigint REFERENCES football.players (player_id) ON DELETE SET NULL,
    minute text,
    own_goal boolean NOT NULL DEFAULT false,
    penalty boolean NOT NULL DEFAULT false,
    PRIMARY KEY (team_id, match_date, opponent, ordinal),
    FOREIGN KEY (team_id, match_date, opponent)
        REFERENCES football.club_season_matches (team_id, match_date, opponent) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS club_season_goals_player_idx ON football.club_season_goals (player_id);

COMMIT;
