"""A throwaway PostgreSQL, set up with the real script and migrations.

Uses the same image as production. Data lives in memory and goes with the
container.
"""

import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from app.config import Settings
from app.database import PASSWORD_VARIABLES, database_url

IMAGE = (
    "docker.io/library/postgres:16@sha256:"
    "ce81150802644ddfac1db4da9e63be6f2a3818aa6ee98a7a28838aeea65dc37a"  # pragma: allowlist secret
)
ROOT = Path(__file__).parents[1]


def podman(*args: str) -> str:
    result = subprocess.run(
        ["podman", *args], capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


class Server:
    def __init__(self, container: str, port: int) -> None:
        self.container = container
        self.port = port
        self.passwords: dict[str, str] = {}

    def create_profile(self, profile: str) -> subprocess.CompletedProcess:
        """Run create_profile.sh, typing each password twice."""
        typed = ""
        for user in ("app", "migrate"):
            password = secrets.token_urlsafe(24)
            self.passwords[f"{profile}_{user}"] = password
            typed += f"{password}\n{password}\n"
        return subprocess.run(
            [str(ROOT / "db/create_profile.sh"), profile],
            input=typed,
            env={**os.environ, "POSTGRES_CONTAINER": self.container},
            capture_output=True,
            text=True,
            check=True,
        )

    def environment(self, profile: str) -> dict[str, str]:
        return {
            "PROFILE_ID": profile,
            "DB_SCHEMA": profile,
            "DB_HOST": "127.0.0.1",
            "DB_PORT": str(self.port),
            **{
                variable: self.passwords[f"{profile}_{user}"]
                for user, variable in PASSWORD_VARIABLES.items()
            },
        }

    def run_module(self, profile: str, *args: str) -> str:
        result = subprocess.run(
            [sys.executable, "-m", *args],
            cwd=ROOT,
            env={**os.environ, **self.environment(profile)},
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr
        return result.stdout

    def url(self, profile: str, user: str):
        with pytest.MonkeyPatch.context() as patch:
            for name, value in self.environment(profile).items():
                patch.setenv(name, value)
            return database_url(Settings(), user)


@pytest.fixture(scope="session")
def server():
    if not shutil.which("podman"):
        pytest.skip("podman is needed for the database tests")
    container = podman(
        "run", "--rm", "-d", "--tmpfs", "/var/lib/postgresql/data",
        "-e", f"POSTGRES_PASSWORD={secrets.token_urlsafe(24)}",
        "-p", "127.0.0.1::5432", IMAGE,
    )  # fmt: skip
    try:
        port = int(podman("port", container, "5432/tcp").rsplit(":", 1)[1])
        # First start-up runs a temporary server without TCP, so ask over TCP.
        ready = ["podman", "exec", container, "pg_isready", "-h", "127.0.0.1"]
        deadline = time.monotonic() + 60
        while subprocess.run(ready, capture_output=True).returncode != 0:
            assert time.monotonic() < deadline, podman("logs", container)
            time.sleep(0.2)
        server = Server(container, port)
        for profile in ("mum", "ashley"):
            server.create_profile(profile)
            server.run_module(profile, "alembic", "upgrade", "head")
            server.run_module(
                profile, "db.seed_profile", "--name", profile.title(),
                "--type", "elder", "--timezone", "Australia/Sydney",
                "--example-routine",
            )  # fmt: skip
        yield server
    finally:
        podman("rm", "-f", "-t", "0", container)


@pytest.fixture(scope="session")
def app_engine(server):
    engine = create_engine(server.url("mum", "app"))
    yield engine
    engine.dispose()


@pytest.fixture
def connection(app_engine):
    """Connected as mum_app; everything is rolled back after the test."""
    with app_engine.connect() as connection:
        yield connection
