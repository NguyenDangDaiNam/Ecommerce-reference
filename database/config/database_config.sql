-- database_config.sql
-- Session-level settings and extensions required by the schema.
--
-- Server tuning (shared_buffers, autovacuum, logging...) is intentionally NOT
-- done here with ALTER SYSTEM: an init script must never rewrite the config of
-- whatever server it runs against. In Docker the values are passed as
-- `postgres -c ...` flags, see deploy/docker-compose.yml.

-- Every TIMESTAMP column stores UTC (the backend writes datetime.utcnow() and the API
-- serialises it with a 'Z' suffix). Seed rows using NOW() must therefore be UTC as well,
-- otherwise seeded rows look 7 hours "newer" than rows created by the app.
SET timezone = 'UTC';
SET client_encoding = 'UTF8';
SET search_path TO public;

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "pg_trgm"; -- text search
CREATE EXTENSION IF NOT EXISTS "unaccent"; -- Vietnamese accent-insensitive search

CREATE OR REPLACE FUNCTION immutable_unaccent(text)
RETURNS text AS $$
SELECT public.unaccent('public.unaccent', $1)
$$ LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT;
