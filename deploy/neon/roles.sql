-- Bootstrap SQL roles for Mixi on Neon Postgres (or synthetic local Postgres).
-- Run this script with a provisioning identity (NOT the runtime function roles
-- and NOT required by the Neon Function itself).
--
-- Example (psql):
--   psql "$PROVISIONING_DSN" \
--     -v db_name="mixi" \
--     -v migration_password="CHANGE_ME_MIGRATION" \
--     -v planning_password="CHANGE_ME_PLANNING" \
--     -v economy_password="CHANGE_ME_ECONOMY" \
--     -v relay_password="CHANGE_ME_RELAY" \
--     -f deploy/neon/roles.sql
--
-- Never commit real passwords or Neon connection strings to the repository.

DO $$
DECLARE
    role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY[
        'mixi_migration_role',
        'mixi_planning_role',
        'mixi_economy_role',
        'mixi_outbox_relay_role'
    ]
    LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format(
                'CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS',
                role_name
            );
        END IF;
    END LOOP;
END $$;

ALTER ROLE mixi_migration_role WITH PASSWORD :'migration_password';
ALTER ROLE mixi_planning_role WITH PASSWORD :'planning_password';
ALTER ROLE mixi_economy_role WITH PASSWORD :'economy_password';
ALTER ROLE mixi_outbox_relay_role WITH PASSWORD :'relay_password';

REVOKE CREATE ON SCHEMA public FROM PUBLIC;

GRANT CONNECT, CREATE ON DATABASE :"db_name" TO mixi_migration_role;
GRANT USAGE, CREATE ON SCHEMA public TO mixi_migration_role;

GRANT CONNECT ON DATABASE :"db_name" TO mixi_planning_role;
GRANT CONNECT ON DATABASE :"db_name" TO mixi_economy_role;
GRANT CONNECT ON DATABASE :"db_name" TO mixi_outbox_relay_role;
