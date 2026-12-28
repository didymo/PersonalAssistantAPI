#!/usr/bin/env bash
# Create (or repair) one person's database, schema and two database users.
#
#   db/create_profile.sh mum
#
# Asks for the two passwords; nothing secret goes on the command line.
# Safe to run again: it keeps existing data and sets the passwords you enter.
#
# Runs psql inside the PostgreSQL container as the superuser. Override with:
#   POSTGRES_CONTAINER (default: postgres)
#   POSTGRES_SUPERUSER (default: postgres)
set -euo pipefail

profile="${1:-}"
container="${POSTGRES_CONTAINER:-postgres}"
superuser="${POSTGRES_SUPERUSER:-postgres}"

if [[ ! "$profile" =~ ^[a-z][a-z0-9_]{0,30}$ ]]; then
  echo "Usage: $0 <profile>   (lower-case letters, digits, _; e.g. mum)" >&2
  exit 2
fi
case "$profile" in
  drupal | postgres | public | information_schema | pg_*)
    echo "'$profile' is reserved; choose another profile name." >&2
    exit 2
    ;;
esac

# The allowed characters need no quoting in SQL or psql.
# 'openssl rand -base64 24' gives a suitable password.
read_password() {
  local first second
  read -rsp "Password for $1: " first
  echo >&2
  read -rsp "Same again: " second
  echo >&2
  if [[ "$first" != "$second" ]]; then
    echo "The two entries differ. Nothing was changed." >&2
    return 1
  fi
  if [[ ! "$first" =~ ^[A-Za-z0-9+/=_-]{16,}$ ]]; then
    echo "Use at least 16 of: letters, digits, + / = _ -  Nothing was changed." >&2
    return 1
  fi
  printf '%s' "$first"
}

app_password="$(read_password "${profile}_app")"
migrate_password="$(read_password "${profile}_migrate")"
if [[ "$app_password" == "$migrate_password" ]]; then
  echo "The two users need different passwords. Nothing was changed." >&2
  exit 1
fi

{
  printf "\\\\set app_password '%s'\n" "$app_password"
  printf "\\\\set migrate_password '%s'\n" "$migrate_password"
  cat <<'SQL'
\set db :profile _db
\set app :profile _app
\set migrate :profile _migrate

-- Keep the passwords out of the server log, even if a statement fails.
SET log_statement = 'none';
SET log_min_duration_statement = -1;
SET log_min_error_statement = 'panic';

SELECT format('CREATE ROLE %I', r) FROM unnest(ARRAY[:'app', :'migrate']) r
  WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = r) \gexec
ALTER ROLE :"app" WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
  NOREPLICATION NOBYPASSRLS PASSWORD :'app_password';
ALTER ROLE :"migrate" WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
  NOREPLICATION NOBYPASSRLS PASSWORD :'migrate_password';

SELECT format('CREATE DATABASE %I', :'db')
  WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'db') \gexec

-- PostgreSQL lets every user connect to every database unless told not to.
REVOKE CONNECT, TEMPORARY ON DATABASE :"db", postgres, template1 FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO :"app", :"migrate";
ALTER ROLE :"app" IN DATABASE :"db" SET search_path = :"profile";
ALTER ROLE :"migrate" IN DATABASE :"db" SET search_path = :"profile";

\connect :db
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;
SELECT format('CREATE SCHEMA %I', :'profile')
  WHERE NOT EXISTS (SELECT FROM pg_namespace WHERE nspname = :'profile') \gexec
ALTER SCHEMA :"profile" OWNER TO :"migrate";
GRANT USAGE ON SCHEMA :"profile" TO :"app";

\pset tuples_only on
\pset format unaligned
SELECT 'WARNING: every user can still connect to database ' || datname
  FROM pg_database
  WHERE datallowconn AND has_database_privilege('public', oid, 'CONNECT');
SQL
} | podman exec -i "$container" psql -X -q -v ON_ERROR_STOP=1 \
  -v profile="$profile" -U "$superuser" -d postgres

echo "Done: database ${profile}_db, users ${profile}_app and ${profile}_migrate."
