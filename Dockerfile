# syntax=docker/dockerfile:1
# ── Build stage ──────────────────────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /build

COPY pyproject.toml ./
COPY src/ ./src/

RUN pip install --no-cache-dir build \
 && python -m build --wheel --outdir /build/dist

# ── Runtime stage ─────────────────────────────────────────────────────────────
FROM python:3.11-slim

LABEL org.opencontainers.image.title="synology-mcp" \
      org.opencontainers.image.description="MCP server for Synology NAS" \
      org.opencontainers.image.source="https://github.com/lordraw/synology-mcp" \
      org.opencontainers.image.licenses="MIT"

WORKDIR /app

COPY --from=builder /build/dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl \
 && rm /tmp/*.whl

# Mount point for the multi-NAS JSON config file
VOLUME ["/config"]

# stdio transport — no port exposed
ENTRYPOINT ["synology-mcp"]
