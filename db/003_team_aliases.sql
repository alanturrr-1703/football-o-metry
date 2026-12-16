BEGIN;

-- Every spelling a source has used for a club, pointing at the club's single
-- row in football.teams (whose team_name is the canonical name).
CREATE TABLE IF NOT EXISTS football.team_aliases (
    alias text PRIMARY KEY,
    team_id bigint NOT NULL REFERENCES football.teams (team_id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS team_aliases_team_id_idx
    ON football.team_aliases (team_id);

-- Imports keep writing whatever name their source uses; this rewrites known
-- aliases to the canonical name so the archive never splits a club again.
CREATE OR REPLACE FUNCTION football.canonical_match_team_names()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    SELECT t.team_name INTO NEW.home_team
    FROM football.team_aliases AS a
    JOIN football.teams AS t USING (team_id)
    WHERE a.alias = NEW.home_team
    UNION ALL SELECT NEW.home_team
    LIMIT 1;

    SELECT t.team_name INTO NEW.away_team
    FROM football.team_aliases AS a
    JOIN football.teams AS t USING (team_id)
    WHERE a.alias = NEW.away_team
    UNION ALL SELECT NEW.away_team
    LIMIT 1;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS matches_canonical_team_names ON football.matches;
CREATE TRIGGER matches_canonical_team_names
    BEFORE INSERT OR UPDATE OF home_team, away_team ON football.matches
    FOR EACH ROW
    EXECUTE FUNCTION football.canonical_match_team_names();

COMMIT;
