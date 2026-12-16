BEGIN;

CREATE SCHEMA IF NOT EXISTS football;

CREATE TABLE IF NOT EXISTS football.teams (
    team_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    team_name text NOT NULL UNIQUE,
    logo_image bytea,
    logo_mime_type text,
    logo_filename text,
    logo_source_url text,
    logo_license text,
    logo_attribution text,
    logo_sha256 char(64),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT teams_logo_mime_type_check CHECK (
        logo_mime_type IS NULL OR logo_mime_type IN (
            'image/png',
            'image/jpeg',
            'image/webp',
            'image/svg+xml'
        )
    ),
    CONSTRAINT teams_logo_metadata_check CHECK (
        (
            logo_image IS NULL
            AND logo_mime_type IS NULL
            AND logo_filename IS NULL
            AND logo_sha256 IS NULL
        )
        OR (
            logo_image IS NOT NULL
            AND logo_mime_type IS NOT NULL
            AND logo_filename IS NOT NULL
            AND logo_sha256 IS NOT NULL
        )
    )
);

ALTER TABLE football.teams
    ADD COLUMN IF NOT EXISTS logo_attribution text;

COMMIT;
