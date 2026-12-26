# The recipe for the app's image: the API, the MCP server and the web app in one container. Contains no secrets.
# Try it on a laptop: docker compose --profile app up --build app

# Step 1: turn the web app into plain files. Node.js is needed only here, so it's left out of the final image.
FROM node:22-slim AS web
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build && chmod -R a+rX dist

# Step 2: install the Python packages. uv is needed only here, so it's left out of the final image.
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

# Step 3: the image that runs.
FROM python:3.12-slim
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONPATH=/app PYTHONUNBUFFERED=1
RUN useradd --no-create-home --shell /usr/sbin/nologin twiggy
COPY --from=packages /app/.venv .venv
COPY --from=packages /code ./
COPY --from=web /frontend/dist frontend/dist
# Not root: a break-in would get an account that can't change these files.
USER twiggy
# Cloud Run chooses the port and sends it as PORT. "exec" lets the app receive the signal to shut down cleanly.
# Cloud Run allows 10 seconds for that, but someone following an order stays connected for minutes: stop at 8.
CMD ["sh", "-c", "exec uvicorn twiggy.main:app --host 0.0.0.0 --port ${PORT:-8080} --timeout-graceful-shutdown 8"]
