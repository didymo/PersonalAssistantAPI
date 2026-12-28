"""Application factory.

Run with: uvicorn app.main:create_app --factory
"""

from fastapi import APIRouter, FastAPI, Request
from pydantic import BaseModel

from app import __version__
from app.config import Settings

router = APIRouter(prefix="/api/v1")


class Health(BaseModel):
    status: str
    profile: str
    version: str


@router.get("/health")
def health(request: Request) -> Health:
    settings: Settings = request.app.state.settings
    return Health(
        status="ok", profile=settings.profile_id, version=__version__
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app; raises if the profile settings are missing or wrong."""
    # The interactive docs load scripts from a public CDN, so they stay off.
    app = FastAPI(
        title="Personal Assistant API",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = settings or Settings()
    app.include_router(router)
    return app
