import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import __version__
from app.config import Settings
from app.main import create_app


@pytest.mark.parametrize("profile", ["mum", "ashley"])
def test_health_reports_its_own_profile(profile):
    settings = Settings(profile_id=profile, db_schema=profile)
    response = TestClient(create_app(settings)).get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "profile": profile,
        "version": __version__,
    }


def test_app_refuses_to_start_without_a_profile(monkeypatch):
    monkeypatch.delenv("PROFILE_ID", raising=False)
    monkeypatch.delenv("DB_SCHEMA", raising=False)
    with pytest.raises(ValidationError):
        create_app()


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_are_off(path):
    settings = Settings(profile_id="mum", db_schema="mum")
    assert TestClient(create_app(settings)).get(path).status_code == 404


def test_version_matches_pyproject():
    pyproject = Path(__file__).parent.parent / "pyproject.toml"
    project = tomllib.loads(pyproject.read_text())["project"]
    assert project["version"] == __version__
