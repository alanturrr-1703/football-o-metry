BEGIN;

-- Accent-insensitive player search ("Odegaard" finds "Ødegaard").
CREATE EXTENSION IF NOT EXISTS unaccent;

-- Each club's Wikipedia article, found once and reused by the squad import.
CREATE TABLE IF NOT EXISTS football.team_sources (
    team_id bigint PRIMARY KEY REFERENCES football.teams (team_id) ON DELETE CASCADE,
    wikipedia_title text NOT NULL UNIQUE,
    wikidata_id text UNIQUE,
    matched_by text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- One row per player, holding where they play now.
--
-- A player on loan plays for current_team and still belongs to
-- loan_from_team. Clubs outside the database (for example a Scottish club
-- borrowing an Arsenal player) keep their name in the *_name column with a
-- NULL id.
CREATE TABLE IF NOT EXISTS football.players (
    player_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- Natural key: the player's article, or "<club article>#<name>" for
    -- players without one.
    player_key text NOT NULL UNIQUE,
    wikipedia_title text UNIQUE,
    wikidata_id text UNIQUE,
    full_name text NOT NULL,
    nationality char(3),
    position text CHECK (position IS NULL OR position IN ('GK', 'DF', 'MF', 'FW')),
    date_of_birth date,
    shirt_number smallint CHECK (shirt_number IS NULL OR shirt_number BETWEEN 0 AND 999),
    squad text NOT NULL CHECK (squad IN ('first_team', 'academy')),
    current_team_id bigint REFERENCES football.teams (team_id) ON DELETE SET NULL,
    current_team_name text NOT NULL,
    on_loan boolean NOT NULL DEFAULT false,
    loan_from_team_id bigint REFERENCES football.teams (team_id) ON DELETE SET NULL,
    loan_from_team_name text,
    loan_until text,
    role_note text,
    photo_image bytea,
    photo_mime_type text CHECK (
        photo_mime_type IS NULL OR photo_mime_type IN ('image/jpeg', 'image/png', 'image/webp')
    ),
    photo_source_url text,
    photo_license text,
    photo_attribution text,
    photo_sha256 char(64),
    source_url text NOT NULL,
    source_license text NOT NULL,
    source_retrieved_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT players_loan_check CHECK (on_loan OR loan_from_team_name IS NULL),
    CONSTRAINT players_photo_check CHECK (
        (photo_image IS NULL AND photo_mime_type IS NULL AND photo_sha256 IS NULL)
        OR (photo_image IS NOT NULL AND photo_mime_type IS NOT NULL
            AND photo_sha256 IS NOT NULL AND photo_license IS NOT NULL)
    )
);

CREATE INDEX IF NOT EXISTS players_current_team_idx ON football.players (current_team_id);
CREATE INDEX IF NOT EXISTS players_loan_from_team_idx ON football.players (loan_from_team_id);

COMMIT;
