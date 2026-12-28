"""Settings, read from environment variables only.

PROFILE_ID and DB_SCHEMA have no defaults on purpose: a process that does not
know whose data it serves must not start.
"""

from typing import Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Safe as an unquoted PostgreSQL identifier. Profile names are not listed here
# because every site chooses its own.
IDENTIFIER_PATTERN = r"^[a-z][a-z0-9_]{0,30}$"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(frozen=True)

    profile_id: str = Field(pattern=IDENTIFIER_PATTERN)
    db_schema: str = Field(pattern=IDENTIFIER_PATTERN)
    db_host: str = "postgres"
    db_port: int = 5432

    @model_validator(mode="after")
    def schema_must_match_profile(self) -> Self:
        if self.db_schema != self.profile_id:
            raise ValueError("DB_SCHEMA must be the same as PROFILE_ID")
        return self
