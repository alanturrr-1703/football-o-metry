BEGIN;

-- One row per player per match, aggregated from StatsBomb Open Data event
-- files (research use, credit StatsBomb, no redistribution of the raw data).
--
-- Coordinates use StatsBomb's 120 x 80 pitch, always seen from the player's
-- team attacking left to right: x = 0 is his own goal line, y = 0 the left
-- touchline. A "touch" is an on-ball event (see import_statsbomb_player_events.py).
CREATE TABLE IF NOT EXISTS football.player_match_events (
    statsbomb_match_id integer NOT NULL,
    statsbomb_player_id integer NOT NULL,
    player_id bigint REFERENCES football.players (player_id) ON DELETE SET NULL,
    player_name text NOT NULL,
    team_name text NOT NULL,
    opponent_name text NOT NULL,
    competition_name text NOT NULL,
    season_name text NOT NULL,
    match_date date NOT NULL,
    home boolean NOT NULL,
    team_score smallint,
    opponent_score smallint,
    started boolean NOT NULL,
    minutes smallint NOT NULL CHECK (minutes >= 0),
    positions text[] NOT NULL,
    touches integer NOT NULL CHECK (touches >= 0),
    passes integer NOT NULL,
    passes_completed integer NOT NULL,
    shots integer NOT NULL,
    goals integer NOT NULL,
    key_passes integer NOT NULL,
    dribbles integer NOT NULL,
    dribbles_completed integer NOT NULL,
    carries integer NOT NULL,
    ball_recoveries integer NOT NULL,
    interceptions integer NOT NULL,
    tackles integer NOT NULL,
    clearances integer NOT NULL,
    fouls_won integer NOT NULL,
    avg_x real,
    avg_y real,
    -- Touch counts on a 12 x 8 grid of 10-yard squares, row by row from y = 0.
    touch_grid smallint[] NOT NULL,
    -- {"Right Center Back": {"touches": 40, "avg_x": 31.2, "avg_y": 62.0}, ...}
    touches_by_position jsonb NOT NULL,
    -- Every touch as [x, y], for drawing a single match.
    touch_points jsonb NOT NULL,
    source_url text NOT NULL,
    source_license text NOT NULL,
    source_retrieved_at timestamptz NOT NULL,
    PRIMARY KEY (statsbomb_match_id, statsbomb_player_id),
    CONSTRAINT player_match_events_grid_check CHECK (cardinality(touch_grid) = 96)
);

CREATE INDEX IF NOT EXISTS player_match_events_player_idx ON football.player_match_events (statsbomb_player_id);
CREATE INDEX IF NOT EXISTS player_match_events_our_player_idx ON football.player_match_events (player_id);
CREATE INDEX IF NOT EXISTS player_match_events_team_idx ON football.player_match_events (team_name);

COMMIT;
