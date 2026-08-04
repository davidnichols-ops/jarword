# Dockerfile for Wordis backend — deployable on Fly.io, Railway, etc.
# Serves the FastAPI API + static frontend.

FROM python:3.12-slim AS builder

# Install uv for fast dependency resolution
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Copy workspace config first for better layer caching
COPY pyproject.toml ./
COPY packages/ ./packages/
COPY server/ ./server/
COPY cli/ ./cli/

# Install all workspace packages and their dependencies
RUN uv sync --all-packages --no-dev --no-cache

# ─── Runtime stage ──────────────────────────────────────────────────────
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
COPY --from=builder /app/.venv /app/.venv

WORKDIR /app

# Copy source code
COPY pyproject.toml ./
COPY packages/ ./packages/
COPY server/ ./server/
COPY cli/ ./cli/
COPY tests/ ./tests/

# Copy built frontend into the server's static directory
COPY apps/web/dist/ ./server/src/wordis_server/static/

# Set environment
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENV WORDIS_DATA_DIR=/data

# Create data directory for SQLite
RUN mkdir -p /data

EXPOSE 8000

# Run the server
CMD ["uvicorn", "wordis_server.app:app", "--host", "0.0.0.0", "--port", "8000"]
