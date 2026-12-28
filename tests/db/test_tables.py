"""The rules the tables themselves enforce, used as mum_app."""

import json

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError

DOSE = """
INSERT INTO routine_instances
  (routine_id, profile_id, scheduled_for, is_fixed_time)
SELECT id, profile_id, '2027-01-01 09:00+11', :fixed FROM routines
"""
OBSERVATION = """
INSERT INTO observations (profile_id, observed_at, activity_type, source, data)
SELECT id, now(), 'checkin', 'tablet',
  public.pgp_sym_encrypt(:data, :key) FROM profiles
RETURNING id
"""


def test_seed_is_as_specified(connection):
    profile = connection.execute(
        text("SELECT name, type, timezone FROM profiles")
    ).one()
    assert tuple(profile) == ("Mum", "elder", "Australia/Sydney")
    routine = connection.execute(
        text(
            "SELECT name, scheduled_time::text, days_of_week, category"
            " FROM routines"
        )
    ).one()
    assert tuple(routine) == (
        "Morning Medication",
        "09:00:00",
        [1, 2, 3, 4, 5, 6, 7],
        "medication",
    )


def test_running_everything_again_changes_nothing(server):
    def snapshot():
        engine = create_engine(server.url("ashley", "app"))
        with engine.connect() as connection:
            rows = [
                connection.execute(text(f"SELECT * FROM {table}")).all()  # noqa: S608
                for table in ("profiles", "routines")
            ]
        engine.dispose()
        return rows

    before = snapshot()
    server.create_profile("ashley")
    server.run_module("ashley", "alembic", "upgrade", "head")
    server.run_module(
        "ashley", "db.seed_profile", "--name", "Someone Else",
        "--type", "elder", "--timezone", "Australia/Sydney",
        "--example-routine",
    )  # fmt: skip
    assert snapshot() == before
    assert len(before[0]) == len(before[1]) == 1


def test_only_one_person_per_database(connection):
    with pytest.raises(IntegrityError, match="idx_profiles_single"):
        connection.execute(
            text(
                "INSERT INTO profiles (name, type, timezone)"
                " VALUES ('Second', 'elder', 'Australia/Sydney')"
            )
        )


def test_same_dose_cannot_be_recorded_twice(connection):
    connection.execute(text(DOSE), {"fixed": True})
    with pytest.raises(IntegrityError, match="routine_instances_occurrence"):
        connection.execute(text(DOSE), {"fixed": True})


def test_flexible_routines_can_repeat(connection):
    connection.execute(text(DOSE), {"fixed": False})
    connection.execute(text(DOSE), {"fixed": False})


def test_encrypted_column_needs_the_key(connection):
    data = json.dumps({"schema_version": 1})
    row = connection.scalar(text(OBSERVATION), {"data": data, "key": "right"})
    stored = connection.scalar(
        text("SELECT data FROM observations WHERE id = :id"), {"id": row}
    )
    assert b"schema_version" not in bytes(stored)
    decrypt = text(
        "SELECT public.pgp_sym_decrypt(data::bytea, :key)"
        " FROM observations WHERE id = :id"
    )
    assert connection.scalar(decrypt, {"key": "right", "id": row}) == data
    with pytest.raises(DBAPIError, match="Wrong key or corrupt data"):
        connection.scalar(decrypt, {"key": "wrong", "id": row})


def test_unencrypted_text_is_rejected(connection):
    with pytest.raises(IntegrityError, match="encrypted_check"):
        connection.execute(
            text(
                "INSERT INTO observations"
                " (profile_id, observed_at, activity_type, source, data)"
                " SELECT id, now(), 'checkin', 'tablet', :data FROM profiles"
            ),
            {"data": b'{"schema_version": 1}'},
        )


def test_old_corrected_observation_can_be_deleted(connection):
    values = {"data": "{}", "key": "k"}
    old = connection.scalar(text(OBSERVATION), values)
    new = connection.scalar(
        text(
            "INSERT INTO observations (profile_id, observed_at,"
            " activity_type, source, data, supersedes_id)"
            " SELECT profile_id, now(), activity_type, source, data, id"
            " FROM observations WHERE id = :old RETURNING id"
        ),
        {"old": old},
    )
    connection.execute(
        text("DELETE FROM observations WHERE id = :old"), {"old": old}
    )
    link = connection.scalar(
        text("SELECT supersedes_id FROM observations WHERE id = :new"),
        {"new": new},
    )
    assert link is None
