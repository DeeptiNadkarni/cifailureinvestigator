FROM node:24-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TIKTOKEN_CACHE_DIR=/opt/tiktoken-cache \
    PORT=8000
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && python -c "import tiktoken; tiktoken.get_encoding('o200k_base')" \
    && useradd --uid 10001 --create-home appuser \
    && chmod -R a+rX /opt/tiktoken-cache
COPY main.py ./
COPY src/ ./src/
COPY --from=frontend /build/dist ./frontend/dist
USER 10001
EXPOSE 8000
CMD ["sh", "-c", "exec gunicorn --workers 1 --worker-class uvicorn_worker.UvicornWorker --bind \"0.0.0.0:${PORT:-8000}\" --timeout 300 main:app"]
