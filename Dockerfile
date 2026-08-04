# Dockerfile for Jarword backend — deployable on Fly.io, Railway, etc.
# Serves the FastAPI API + static frontend.

# ─── Frontend builder stage ───────────────────────────────────────────
FROM node:20-slim AS web-builder
WORKDIR /app
COPY apps/web/ ./apps/web/
WORKDIR /app/apps/web
RUN npm install && npm run build

# ─── Python builder stage ─────────────────────────────────────────────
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

# Copy built frontend from the web-builder stage into the server's static directory
COPY --from=web-builder /app/apps/web/dist ./server/src/jarword_server/static/

# Set environment
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENV JARWORD_DATA_DIR=/data

# Create data directory for SQLite
RUN mkdir -p /data

EXPOSE 8080

# Run the server (matching internal_port 8080 in fly.toml)
CMD ["uvicorn", "jarword_server.app:app", "--host", "0.0.0.0", "--port", "8080"]