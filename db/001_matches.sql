BEGIN;

CREATE SCHEMA IF NOT EXISTS football;

CREATE TABLE IF NOT EXISTS football.matches (
    match_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    competition_code text NOT NULL,
    competition_name text NOT NULL,
    season text NOT NULL,
    season_start_year smallint NOT NULL,
    match_date date NOT NULL,
    kickoff_time time,
    stage text,
    status text NOT NULL,
    home_team text NOT NULL,
    away_team text NOT NULL,
    home_score smallint,
    away_score smallint,
    half_time_home_score smallint,
    half_time_away_score smallint,
    penalty_home_score smallint,
    penalty_away_score smallint,
    went_to_extra_time boolean NOT NULL DEFAULT false,
    home_stats jsonb NOT NULL DEFAULT '{}'::jsonb,
    away_stats jsonb NOT NULL DEFAULT '{}'::jsonb,
    raw_payload jsonb NOT NULL,
    source_name text NOT NULL,
    source_match_key text NOT NULL,
    source_url text NOT NULL,
    source_license text NOT NULL,
    source_revision_id text,
    source_retrieved_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT matches_source_key_unique UNIQUE (source_name, source_match_key),
    CONSTRAINT matches_score_nonnegative CHECK (
        home_score IS NULL OR home_score >= 0
    ),
    CONSTRAINT matches_away_score_nonnegative CHECK (
        away_score IS NULL OR away_score >= 0
    ),
    CONSTRAINT matches_half_time_pair CHECK (
        (half_time_home_score IS NULL) = (half_time_away_score IS NULL)
    ),
    CONSTRAINT matches_penalty_pair CHECK (
        (penalty_home_score IS NULL) = (penalty_away_score IS NULL)
    )
);

CREATE INDEX IF NOT EXISTS matches_competition_season_date_idx
    ON football.matches (competition_code, season_start_year, match_date);
CREATE INDEX IF NOT EXISTS matches_home_team_date_idx
    ON football.matches (home_team, match_date);
CREATE INDEX IF NOT EXISTS matches_away_team_date_idx
    ON football.matches (away_team, match_date);

CREATE UNLOGGED TABLE IF NOT EXISTS football.match_import_stage (
    competition_code text NOT NULL,
    competition_name text NOT NULL,
    season text NOT NULL,
    season_start_year smallint NOT NULL,
    match_date date NOT NULL,
    kickoff_time time,
    stage text,
    status text NOT NULL,
    home_team text NOT NULL,
    away_team text NOT NULL,
    home_score smallint,
    away_score smallint,
    half_time_home_score smallint,
    half_time_away_score smallint,
    penalty_home_score smallint,
    penalty_away_score smallint,
    went_to_extra_time boolean NOT NULL,
    home_stats jsonb NOT NULL,
    away_stats jsonb NOT NULL,
    raw_payload jsonb NOT NULL,
    source_name text NOT NULL,
    source_match_key text NOT NULL,
    source_url text NOT NULL,
    source_license text NOT NULL,
    source_revision_id text,
    source_retrieved_at timestamptz NOT NULL
);

COMMIT;
