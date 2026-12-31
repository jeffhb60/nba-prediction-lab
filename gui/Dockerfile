FROM node:24-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/src ./src
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.13.15 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app/gui
COPY pyproject.toml uv.lock README.md ./
COPY backend ./backend
RUN uv sync --locked --no-dev --python /usr/local/bin/python && \
    mkdir -p /var/lib/nba-lab /run/gui-projection && touch /var/lib/nba-lab/.volume-initialized && chmod 700 /var/lib/nba-lab /run/gui-projection && chown -R 10001:10001 /var/lib/nba-lab /run/gui-projection
COPY --from=frontend /build/dist ./frontend/dist
ENV NBA_LAB_STATE_DIR=/var/lib/nba-lab NBA_LAB_CONTAINER=1 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
EXPOSE 8502
ENTRYPOINT ["/app/gui/.venv/bin/python", "-m", "nba_lab_gui"]
CMD ["--container","--no-prompt"]
