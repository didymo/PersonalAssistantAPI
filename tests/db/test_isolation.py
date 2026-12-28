"""What each database user must be refused."""

import subprocess

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError, ProgrammingError

from tests.db.conftest import ROOT

OTHER_DATABASES = ["ashley_db", "postgres", "template1"]


@pytest.mark.parametrize("database", OTHER_DATABASES)
@pytest.mark.parametrize("user", ["app", "migrate"])
def test_cannot_connect_to_other_databases(server, user, database):
    url = server.url("mum", user).set(database=database)
    with pytest.raises(OperationalError, match="permission denied for data"):
        create_engine(url).connect()


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE intruder (id INT)",
        "CREATE TABLE public.intruder (id INT)",
        "CREATE TEMPORARY TABLE intruder (id INT)",
        "CREATE SCHEMA intruder",
        "ALTER TABLE routines ADD COLUMN intruder INT",
        "DROP TABLE routines",
        "TRUNCATE notifications",
        "UPDATE observations SET source = 'tablet'",
        "SELECT * FROM alembic_version",
        "SET ROLE mum_migrate",
    ],
)
def test_app_user_is_refused(connection, statement):
    with pytest.raises(
        ProgrammingError, match="permission denied|must be owner"
    ):
        connection.execute(text(statement))


def test_app_user_cannot_grant_itself_update(connection):
    # PostgreSQL only warns about a GRANT that has no effect.
    connection.execute(text("GRANT UPDATE ON observations TO mum_app"))
    with pytest.raises(ProgrammingError, match="permission denied"):
        connection.execute(text("UPDATE observations SET source = 'tablet'"))


def test_app_user_owns_nothing(connection):
    owned = connection.execute(
        text("SELECT relname FROM pg_class WHERE relowner = 'mum_app'::regrole")
    )
    assert owned.all() == []


def test_queries_default_to_own_schema(connection):
    assert connection.scalar(text("SHOW search_path")) == "mum"


@pytest.mark.parametrize("name", ["", "Mum", "mum;", "drupal", "pg_mum"])
def test_setup_script_refuses_bad_names(name):
    result = subprocess.run(
        [str(ROOT / "db/create_profile.sh"), name],
        capture_output=True,
        input="",
        text=True,
    )
    assert result.returncode == 2


def test_setup_script_refuses_mismatched_passwords():
    result = subprocess.run(
        [str(ROOT / "db/create_profile.sh"), "mum"],
        capture_output=True,
        input="a" * 20 + "\n" + "b" * 20 + "\n",
        text=True,
    )
    assert result.returncode == 1
    assert "Nothing was changed" in result.stderr


def test_passwords_stay_out_of_the_server_log(server):
    logs = subprocess.run(
        ["podman", "logs", server.container],
        capture_output=True,
        text=True,
        check=True,
    )
    for password in server.passwords.values():
        assert password not in logs.stdout + logs.stderr
