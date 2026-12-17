BEGIN;

-- Per-match player data from API-Football (api-sports.io), fetched with the user's own free key.
-- Raw responses stay in the SSD cache; these tables hold the parsed rows.

-- API-Football team ids mapped onto football.teams.
CREATE TABLE IF NOT EXISTS football.api_teams (
    api_team_id integer PRIMARY KEY,
    api_name text NOT NULL,
    team_id bigint REFERENCES football.teams (team_id) ON DELETE SET NULL,
    matched_by text,
    api_venue_id integer,
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Home grounds, one per venue.
ALTER TABLE football.stadiums ADD COLUMN IF NOT EXISTS api_venue_id integer UNIQUE;
ALTER TABLE football.stadiums ADD COLUMN IF NOT EXISTS address text;
ALTER TABLE football.stadiums ADD COLUMN IF NOT EXISTS surface text;
ALTER TABLE football.stadiums ADD COLUMN IF NOT EXISTS country text;

-- One row per fixture fetched in detail.
CREATE TABLE IF NOT EXISTS football.api_fixtures (
    fixture_id integer PRIMARY KEY,
    season text NOT NULL,
    league_id integer NOT NULL,
    league_name text NOT NULL,
    round text,
    kickoff timestamptz NOT NULL,
    referee text,
    api_venue_id integer,
    venue_name text,
    home_api_team_id integer NOT NULL,
    away_api_team_id integer NOT NULL,
    home_name text NOT NULL,
    away_name text NOT NULL,
    home_goals integer,
    away_goals integer,
    status text NOT NULL,
    home_formation text,
    away_formation text,
    match_id bigint REFERENCES football.matches (match_id) ON DELETE SET NULL,
    source_url text NOT NULL,
    retrieved_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS api_fixtures_season ON football.api_fixtures (season);

-- API-Football player ids mapped onto football.players.
CREATE TABLE IF NOT EXISTS football.api_players (
    api_player_id integer PRIMARY KEY,
    api_name text NOT NULL,
    player_id bigint REFERENCES football.players (player_id) ON DELETE SET NULL,
    matched_by text,
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Every player in the match-day squad, with the match statistics API-Football records.
CREATE TABLE IF NOT EXISTS football.player_match_stats (
    fixture_id integer NOT NULL REFERENCES football.api_fixtures (fixture_id) ON DELETE CASCADE,
    api_player_id integer NOT NULL,
    api_team_id integer NOT NULL,
    player_name text NOT NULL,
    shirt_number integer,
    position text,
    grid text,
    started boolean NOT NULL,
    captain boolean NOT NULL DEFAULT false,
    minutes integer,
    rating numeric(4, 2),
    goals integer NOT NULL DEFAULT 0,
    assists integer NOT NULL DEFAULT 0,
    goals_conceded integer,
    saves integer,
    shots_total integer,
    shots_on integer,
    passes_total integer,
    passes_key integer,
    pass_accuracy integer,
    tackles integer,
    blocks integer,
    interceptions integer,
    duels_total integer,
    duels_won integer,
    dribbles_attempts integer,
    dribbles_success integer,
    dribbled_past integer,
    fouls_drawn integer,
    fouls_committed integer,
    offsides integer,
    yellow_cards integer NOT NULL DEFAULT 0,
    red_cards integer NOT NULL DEFAULT 0,
    penalties_won integer,
    penalties_committed integer,
    penalties_scored integer,
    penalties_missed integer,
    penalties_saved integer,
    PRIMARY KEY (fixture_id, api_player_id)
);
CREATE INDEX IF NOT EXISTS player_match_stats_player ON football.player_match_stats (api_player_id);

-- Goals, cards and substitutions in order.
CREATE TABLE IF NOT EXISTS football.api_match_events (
    fixture_id integer NOT NULL REFERENCES football.api_fixtures (fixture_id) ON DELETE CASCADE,
    ordinal integer NOT NULL,
    elapsed integer,
    extra integer,
    api_team_id integer,
    api_player_id integer,
    player_name text,
    assist_api_player_id integer,
    assist_name text,
    event_type text NOT NULL,
    detail text,
    comments text,
    PRIMARY KEY (fixture_id, ordinal)
);

COMMIT;
