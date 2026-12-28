"""Builds the container image and checks it the way Kure will run it."""

import json
import subprocess
import time
import urllib.request

import pytest
from sqlalchemy import create_engine, text

from tests.conftest import ROOT, podman

IMAGE = "localhost/personal-assistant-api:test"
# As locked down as the real service: nothing writable, no privileges.
LOCKED = ["--read-only", "--cap-drop=all", "--security-opt=no-new-privileges"]


@pytest.fixture(scope="module")
def image():
    build = subprocess.run(
        ["podman", "build", "-q", "-t", IMAGE, "."],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr
    return IMAGE


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["podman", "run", "--rm", *LOCKED, *args],
        capture_output=True,
        text=True,
    )


def test_health_answers(image):
    container = podman(
        "run", "--rm", "-d", *LOCKED, "-p", "127.0.0.1::8001",
        "-e", "PROFILE_ID=mum", "-e", "DB_SCHEMA=mum", image,
    )  # fmt: skip
    try:
        port = podman("port", container, "8001/tcp").rsplit(":", 1)[1]
        url = f"http://127.0.0.1:{port}/api/v1/health"
        deadline = time.monotonic() + 20
        while True:
            try:
                with urllib.request.urlopen(url, timeout=2) as response:  # noqa: S310
                    body = json.load(response)
                    server_header = response.headers.get("server")
                break
            except OSError:
                assert time.monotonic() < deadline, podman("logs", container)
                time.sleep(0.2)
        assert body["profile"] == "mum"
        assert server_header is None
    finally:
        podman("rm", "-f", "-t", "0", container)


def test_refuses_to_start_without_a_profile(image):
    result = run(image)
    assert result.returncode != 0
    assert "Field required" in result.stderr


def test_does_not_run_as_root(image):
    assert run(image, "id", "-u").stdout.strip() == "10001"


def test_cannot_change_its_own_code(image):
    writable = podman(
        "run", "--rm", image, "find", "/srv", "-writable", "-not", "-type", "l"
    )
    assert writable == ""


def test_contains_only_what_it_needs(image):
    files = run(
        image, "find", "/srv", "-path", "/srv/.venv", "-prune",
        "-o", "-type", "f", "-print",
    ).stdout.split()  # fmt: skip
    assert "/srv/app/main.py" in files
    allowed = ("/srv/app/", "/srv/migrations/")
    extra = [name for name in files if not name.startswith(allowed)]
    assert sorted(extra) == ["/srv/alembic.ini", "/srv/db/seed_profile.py"]
    packages = run(image, "ls", "/srv/.venv/lib/python3.13/site-packages")
    assert "fastapi" in packages.stdout
    assert "pytest" not in packages.stdout


def test_can_migrate_and_seed(image, server):
    server.create_profile("ab")
    environment = {
        **server.environment("ab"),
        "DB_PORT": "5432",  # shares the database container's network
    }
    options = [f"--env={name}={value}" for name, value in environment.items()]
    options += ["--network", f"container:{server.container}"]
    migrate = run(*options, image, "alembic", "upgrade", "head")
    assert migrate.returncode == 0, migrate.stderr
    seed = run(
        *options, image, "python", "-m", "db.seed_profile", "--name", "AB",
        "--type", "elder", "--timezone", "Australia/Sydney",
    )  # fmt: skip
    assert seed.returncode == 0, seed.stderr
    engine = create_engine(server.url("ab", "app"))
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT name FROM profiles")) == "AB"
    engine.dispose()
