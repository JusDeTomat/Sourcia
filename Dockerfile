# Sourcia as a server, for a NAS or a shared computer: the interface opens in a browser.
# See docker-compose.yml and the "Server (Docker)" section of the README.

FROM node:20-alpine AS interface
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM rclone/rclone:1.76 AS rclone

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv
COPY --from=rclone /usr/local/bin/rclone /usr/local/bin/rclone
# Text recognition for scanned PDFs and images.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-default-groups --no-install-project && rm /usr/local/bin/uv

COPY backend/app backend/app
COPY --from=interface /src/backend/static backend/static

RUN useradd --uid 1000 --create-home sourcia && mkdir -p /data /documents && chown sourcia /data
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 SOURCIA_DATA_DIR=/data RCLONE_CONFIG=/data/rclone.conf
USER sourcia
WORKDIR /app/backend
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"]
CMD ["python", "-m", "app.serve", "--host", "0.0.0.0", "--port", "8000"]
