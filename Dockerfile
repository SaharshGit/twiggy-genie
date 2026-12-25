# The recipe for the app's image: the API and the MCP server in one container. Contains no secrets.
# Try it on a laptop: docker compose --profile app up --build app

# Step 1: install the packages. uv is needed only here, so it's left out of the final image.
FROM python:3.12-slim AS packages
COPY --from=ghcr.io/astral-sh/uv:0.12.15 /uv /bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
# Only these two files, so a change to our code doesn't install every package again.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
# Our code, readable by any user: Docker keeps the permissions from the laptop, which may allow only its owner.
WORKDIR /code
COPY alembic.ini ./
COPY migrations migrations
COPY dataset dataset
COPY twiggy twiggy
RUN chmod -R a+rX .

# Step 2: the image that runs.
FROM python:3.12-slim
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONPATH=/app PYTHONUNBUFFERED=1
RUN useradd --no-create-home --shell /usr/sbin/nologin twiggy
COPY --from=packages /app/.venv .venv
COPY --from=packages /code ./
# Not root: a break-in would get an account that can't change these files.
USER twiggy
# Cloud Run chooses the port and sends it as PORT. "exec" lets the app receive the signal to shut down cleanly.
CMD ["sh", "-c", "exec uvicorn twiggy.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
