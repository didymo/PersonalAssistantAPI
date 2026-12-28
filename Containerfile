# One image for every profile: PROFILE_ID decides whose data it serves.
# The same image runs the migrations.
#
# Build with tools/build-image.sh. To update a base image, change the tag and
# digest together.

FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM docker.io/library/python:3.13-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv
COPY pyproject.toml uv.lock ./
# --frozen: exactly what uv.lock says, checked against its hashes.
# uv leaves a lock file behind that every user could write to.
RUN uv sync --frozen --no-dev --no-install-project --no-cache && rm -f .venv/.lock

FROM docker.io/library/python:3.13-slim-trixie@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
# Everything stays owned by root, so the running process cannot change its
# own code.
WORKDIR /srv
COPY --from=build /srv/.venv ./.venv
COPY alembic.ini ./
COPY app ./app
COPY db/seed_profile.py ./db/
COPY migrations ./migrations
ENV PATH=/srv/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UVICORN_HOST=0.0.0.0 \
    UVICORN_PORT=8001
USER 10001:10001
EXPOSE 8001
CMD ["uvicorn", "app.main:create_app", "--factory", "--no-server-header"]
