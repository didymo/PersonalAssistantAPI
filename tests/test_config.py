import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    monkeypatch.delenv("PROFILE_ID", raising=False)
    monkeypatch.delenv("DB_SCHEMA", raising=False)


def test_reads_profile_from_environment(monkeypatch):
    monkeypatch.setenv("PROFILE_ID", "mum")
    monkeypatch.setenv("DB_SCHEMA", "mum")
    settings = Settings()
    assert settings.profile_id == "mum"
    assert settings.db_schema == "mum"


@pytest.mark.parametrize("present", ["PROFILE_ID", "DB_SCHEMA"])
def test_refuses_to_start_with_one_missing(monkeypatch, present):
    monkeypatch.setenv(present, "mum")
    with pytest.raises(ValidationError, match="Field required"):
        Settings()


def test_refuses_mismatched_schema(monkeypatch):
    monkeypatch.setenv("PROFILE_ID", "mum")
    monkeypatch.setenv("DB_SCHEMA", "ashley")
    with pytest.raises(ValidationError, match="must be the same"):
        Settings()


@pytest.mark.parametrize("bad", ["", "Mum", "1mum", "mum;drop", "mum\n"])
def test_refuses_unsafe_names(monkeypatch, bad):
    monkeypatch.setenv("PROFILE_ID", bad)
    monkeypatch.setenv("DB_SCHEMA", bad)
    with pytest.raises(ValidationError, match="should match pattern"):
        Settings()


def test_profile_cannot_change_after_start():
    settings = Settings(profile_id="mum", db_schema="mum")
    with pytest.raises(ValidationError, match="frozen"):
        settings.profile_id = "ashley"
