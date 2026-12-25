# MCP server image. Build context is the project root so the server can reuse the backend package
# (same tool allowlist, policy engine and repositories as the REST API).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv

COPY backend/requirements.lock.txt /srv/backend/requirements.lock.txt
RUN pip install --upgrade pip && pip install -r /srv/backend/requirements.lock.txt && pip install "mcp>=1.6,<2"

COPY backend/ /srv/backend/
RUN pip install --no-deps /srv/backend

COPY mcp_server/ /srv/mcp_server/

RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 9000
CMD ["python", "-m", "mcp_server.server"]
