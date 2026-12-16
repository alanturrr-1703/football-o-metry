BEGIN;

-- Per-team match statistics, one row per match, side and source, so several
-- providers can describe the same match and each value keeps its provenance.
CREATE TABLE IF NOT EXISTS football.match_team_stats (
    match_id bigint NOT NULL REFERENCES football.matches (match_id) ON DELETE CASCADE,
    side text NOT NULL CHECK (side IN ('home', 'away')),
    source_name text NOT NULL,
    shots smallint CHECK (shots >= 0),
    shots_on_target smallint CHECK (shots_on_target >= 0),
    corners smallint CHECK (corners >= 0),
    fouls smallint CHECK (fouls >= 0),
    offsides smallint CHECK (offsides >= 0),
    yellow_cards smallint CHECK (yellow_cards >= 0),
    red_cards smallint CHECK (red_cards >= 0),
    -- Anything a source provides beyond the columns above.
    extra jsonb NOT NULL DEFAULT '{}'::jsonb,
    source_url text,
    source_license text NOT NULL,
    source_retrieved_at timestamptz,
    -- Lower is preferred when several sources describe the same match.
    source_priority smallint NOT NULL DEFAULT 100,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (match_id, side, source_name)
);

CREATE INDEX IF NOT EXISTS match_team_stats_source_idx
    ON football.match_team_stats (source_name);

-- The preferred source per match (both sides always come from the same one).
CREATE OR REPLACE VIEW football.match_team_stats_preferred AS
SELECT s.*
FROM football.match_team_stats AS s
JOIN (
    SELECT DISTINCT ON (match_id) match_id, source_name
    FROM football.match_team_stats
    GROUP BY match_id, source_name, source_priority
    HAVING count(*) = 2
    ORDER BY match_id, source_priority, source_name
) AS chosen USING (match_id, source_name);

-- Importers still write home_stats/away_stats on football.matches; mirror
-- those into this table so it is always complete without changing them.
CREATE OR REPLACE FUNCTION football.sync_match_team_stats()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    side_name text;
    stats jsonb;
BEGIN
    FOREACH side_name IN ARRAY ARRAY['home', 'away'] LOOP
        stats := CASE side_name WHEN 'home' THEN NEW.home_stats ELSE NEW.away_stats END;
        IF stats IS NULL OR stats = '{}'::jsonb THEN
            DELETE FROM football.match_team_stats
            WHERE match_id = NEW.match_id AND side = side_name AND source_name = NEW.source_name;
            CONTINUE;
        END IF;
        INSERT INTO football.match_team_stats (
            match_id, side, source_name, shots, shots_on_target, corners, fouls,
            offsides, yellow_cards, red_cards, extra, source_url, source_license,
            source_retrieved_at, source_priority
        )
        VALUES (
            NEW.match_id, side_name, NEW.source_name,
            (stats ->> 'shots')::numeric::smallint,
            (stats ->> 'shots_on_target')::numeric::smallint,
            (stats ->> 'corners')::numeric::smallint,
            (stats ->> 'fouls')::numeric::smallint,
            (stats ->> 'offsides')::numeric::smallint,
            (stats ->> 'yellow_cards')::numeric::smallint,
            (stats ->> 'red_cards')::numeric::smallint,
            stats - ARRAY['shots', 'shots_on_target', 'corners', 'fouls',
                          'offsides', 'yellow_cards', 'red_cards'],
            NEW.source_url, NEW.source_license, NEW.source_retrieved_at, 10
        )
        ON CONFLICT (match_id, side, source_name) DO UPDATE SET
            shots = EXCLUDED.shots,
            shots_on_target = EXCLUDED.shots_on_target,
            corners = EXCLUDED.corners,
            fouls = EXCLUDED.fouls,
            offsides = EXCLUDED.offsides,
            yellow_cards = EXCLUDED.yellow_cards,
            red_cards = EXCLUDED.red_cards,
            extra = EXCLUDED.extra,
            source_url = EXCLUDED.source_url,
            source_license = EXCLUDED.source_license,
            source_retrieved_at = EXCLUDED.source_retrieved_at,
            updated_at = now();
    END LOOP;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS matches_sync_team_stats ON football.matches;
CREATE TRIGGER matches_sync_team_stats
    AFTER INSERT OR UPDATE OF home_stats, away_stats ON football.matches
    FOR EACH ROW
    EXECUTE FUNCTION football.sync_match_team_stats();

-- Backfill from the stats already stored on football.matches (idempotent).
INSERT INTO football.match_team_stats (
    match_id, side, source_name, shots, shots_on_target, corners, fouls,
    offsides, yellow_cards, red_cards, extra, source_url, source_license,
    source_retrieved_at, source_priority
)
SELECT m.match_id, s.side, m.source_name,
       (s.stats ->> 'shots')::numeric::smallint,
       (s.stats ->> 'shots_on_target')::numeric::smallint,
       (s.stats ->> 'corners')::numeric::smallint,
       (s.stats ->> 'fouls')::numeric::smallint,
       (s.stats ->> 'offsides')::numeric::smallint,
       (s.stats ->> 'yellow_cards')::numeric::smallint,
       (s.stats ->> 'red_cards')::numeric::smallint,
       s.stats - ARRAY['shots', 'shots_on_target', 'corners', 'fouls',
                       'offsides', 'yellow_cards', 'red_cards'],
       m.source_url, m.source_license, m.source_retrieved_at, 10
FROM football.matches AS m
CROSS JOIN LATERAL (
    VALUES ('home', m.home_stats), ('away', m.away_stats)
) AS s (side, stats)
WHERE s.stats <> '{}'::jsonb
ON CONFLICT (match_id, side, source_name) DO NOTHING;

COMMIT;
