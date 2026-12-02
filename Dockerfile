# syntax=docker/dockerfile:1.7
#
# Container image for AegisStack.
#
# The image runs the local web dashboard with a non-root user, a read-only
# root filesystem friendly layout and no embedded model weights. Ollama is
# expected to run separately (host network or a sidecar container).
#
# The package is installed as a normal Python distribution, so the image
# contains the same `aegis` entry point a developer gets from `pip install`.

FROM python:3.15-slim-bookworm@sha256:498829c717b1e59fc42f0e7865eafe4e04ca0f70a3769d4ae70ba218df54507c AS base

ARG APP_VERSION=dev
LABEL org.opencontainers.image.title="AegisStack" \
      org.opencontainers.image.description="Local-first security and engineering toolkit with a hardened web dashboard" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.source="https://github.com/divyanshakya966/AegisStack" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.vendor="AegisStack"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    AEGIS_DATA_DIR=/app/data \
    AEGIS_REPORTS_DIR=/app/reports \
    AEGIS_HOST=0.0.0.0 \
    AEGIS_PORT=8000

WORKDIR /app

RUN groupadd --system --gid 10001 aegis \
    && useradd --system --uid 10001 --gid aegis --home-dir /app --shell /usr/sbin/nologin aegis

RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/
COPY data/README.md ./data/README.md

RUN python -m pip install --upgrade pip setuptools wheel \
    && pip install --no-cache-dir ".[web]" \
    && pip uninstall -y pip \
    && rm -rf /root/.cache /tmp/*

RUN mkdir -p /app/data /app/reports \
    && chown -R aegis:aegis /app \
    && chmod 700 /app/data

USER aegis

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status == 200 else 1)"

ENTRYPOINT ["aegis"]
CMD ["--serve"]
