FROM node:22.18.0-bookworm-slim AS web
WORKDIR /web
COPY apps/web/package*.json ./
RUN npm ci --no-fund --no-audit
COPY apps/web/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /opt/worktwin
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/opt/browsers \
    WORKTWIN_CONTAINER=1 WORKTWIN_HEADLESS=1
COPY pyproject.toml uv.lock ./
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && pip install --no-cache-dir uv==0.14.0 \
    && uv sync --locked --no-dev --no-cache --python /usr/local/bin/python \
    && .venv/bin/python -m playwright install --with-deps --only-shell chromium \
    && useradd --create-home --user-group --uid 10001 worktwin \
    && mkdir -p artifacts data && chown worktwin:worktwin artifacts data
ENV PATH="/opt/worktwin/.venv/bin:${PATH}"
COPY apps/api/ apps/api/
COPY apps/mock_portal/ apps/mock_portal/
COPY worktwin/ worktwin/
COPY scripts/ scripts/
COPY --from=web /web/dist/ apps/web/dist/
USER worktwin
RUN python -m scripts.generate
EXPOSE 8000 8001
HEALTHCHECK --interval=15s --start-period=35s --timeout=10s --retries=4 CMD ["python","-m","scripts.health"]
CMD ["python","-m","scripts.launch"]
