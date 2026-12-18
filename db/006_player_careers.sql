BEGIN;

-- Former players (no longer in a tracked squad) live in football.players too,
-- marked squad = 'former'. Their current club comes from Wikidata and may be
-- unknown (retired, or no open spell on record).
ALTER TABLE football.players DROP CONSTRAINT IF EXISTS players_squad_check;
ALTER TABLE football.players
    ADD CONSTRAINT players_squad_check CHECK (squad IN ('first_team', 'academy', 'former'));
ALTER TABLE football.players ALTER COLUMN current_team_name DROP NOT NULL;

-- One row per club spell (national teams left out), from Wikidata (CC0).
-- team_id is set only for clubs that have a page in the app.
CREATE TABLE IF NOT EXISTS football.player_career (
    spell_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    player_id bigint NOT NULL REFERENCES football.players (player_id) ON DELETE CASCADE,
    team_wikidata_id text NOT NULL,
    team_name text NOT NULL,
    team_id bigint REFERENCES football.teams (team_id) ON DELETE SET NULL,
    start_year smallint,
    end_year smallint,
    on_loan boolean NOT NULL DEFAULT false,
    CONSTRAINT player_career_years_check CHECK (
        start_year IS NULL OR end_year IS NULL OR end_year >= start_year
    )
);

CREATE INDEX IF NOT EXISTS player_career_player_idx ON football.player_career (player_id);
CREATE INDEX IF NOT EXISTS player_career_team_idx ON football.player_career (team_id);

COMMIT;
