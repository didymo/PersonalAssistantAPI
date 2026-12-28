# PersonalAssistantAPI

One process serves one person. `PROFILE_ID` decides who.

## Setting up a person's database

Each person has their own database and two database users: `<profile>_app` for
the running API (rows only) and `<profile>_migrate` for changing tables.

1. Create the database and users. This asks for both passwords and needs the
   PostgreSQL container running under Podman:

   ```bash
   db/create_profile.sh mum
   ```

2. Create or update the tables (needs `PROFILE_ID`, `DB_SCHEMA`, `DB_HOST`,
   `DB_PORT` and `DB_MIGRATE_PASSWORD`):

   ```bash
   uv run alembic upgrade head
   ```

3. Add the person, using `DB_APP_PASSWORD` instead:

   ```bash
   uv run python -m db.seed_profile --name Mum --type elder \
     --timezone Australia/Sydney --example-routine
   ```

All three steps are safe to run again.

## Container image

`tools/build-image.sh` builds the image from the current commit and saves it to
`dist/` with a checksum. The same image runs every profile's API, the
migrations (`alembic upgrade head`) and the seed step.

## Tests

`uv run pytest` starts a throwaway PostgreSQL with Podman for the database
and image tests, and skips those if Podman is not installed.
