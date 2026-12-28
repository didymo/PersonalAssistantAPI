"""Database addresses, always derived from the profile this process serves.

There is no setting for the database or user name, so a process cannot be
pointed at another person's database by mistake.
"""

import os
from typing import Literal

from sqlalchemy import URL

from app.config import Settings

PASSWORD_VARIABLES = {
    "app": "DB_APP_PASSWORD",
    # Only for running migrations. Never give this to the API container.
    "migrate": "DB_MIGRATE_PASSWORD",
}


def database_url(settings: Settings, user: Literal["app", "migrate"]) -> URL:
    variable = PASSWORD_VARIABLES[user]
    password = os.environ.get(variable)
    if not password:
        raise RuntimeError(f"{variable} is not set")
    return URL.create(
        "postgresql+psycopg",
        username=f"{settings.profile_id}_{user}",
        password=password,
        host=settings.db_host,
        port=settings.db_port,
        database=f"{settings.profile_id}_db",
    )
