FROM python:3.13-slim-bookworm AS base
WORKDIR /app/server
ENV PYTHONPATH=/app/server/src PATH="/app/server/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
FROM base AS build
COPY --from=ghcr.io/astral-sh/uv:0.9.26 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv lock --check && uv sync --locked --no-dev --no-install-project
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini entrypoint.py ./
RUN python -c 'from github_weekly.infrastructure.database.initialize import migration_config; migration_config(); import cryptography'

FROM base
RUN groupadd -g 10001 weekly && useradd -u 10001 -g weekly -m weekly
COPY --from=build /app/server /app/server
USER 10001:10001
EXPOSE 3001
ENTRYPOINT ["python","entrypoint.py"]
CMD ["uvicorn","github_weekly.main:app","--host","0.0.0.0","--port","3001","--workers","1"]
