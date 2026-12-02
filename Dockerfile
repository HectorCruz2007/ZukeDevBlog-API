# syntax=docker/dockerfile:1
# Imagen de la API en dos etapas: la primera instala las dependencias y se descarta; la segunda solo conserva
# lo necesario para correr (sin pip, sin pruebas, sin .env) y corre como usuario sin privilegios.

# ---------- Etapa 1: builder ----------
FROM python:3.13-slim AS builder
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
WORKDIR /build
COPY requirements.txt .
RUN pip install -r requirements.txt

# ---------- Etapa 2: runtime ----------
FROM python:3.13-slim AS runtime
LABEL org.opencontainers.image.source="https://github.com/HectorCruz2007/ZukeDevBlog-API"
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    ZUKEDEV_DB=/data/zukedev.db \
    WEB_CONCURRENCY=1

RUN adduser --disabled-password --gecos "" --uid 1000 appuser
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=appuser:appuser . .
# Carpetas donde la API escribe: la base de datos (/data) y las imágenes subidas son volúmenes; site/ y site_landing/ son copias locales
RUN mkdir -p /data /app/static/img /app/site /app/site_landing \
    && chown -R appuser:appuser /data /app/static/img /app/site /app/site_landing
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

# Un solo worker (WEB_CONCURRENCY=1): el límite de intentos de login, el candado de "una generación a la vez" y SQLite
# viven en un solo proceso. --forwarded-allow-ips: la API solo es alcanzable desde el proxy (Caddy), así que confía en sus cabeceras.
CMD ["sh", "-c", "exec gunicorn main:app -k uvicorn.workers.UvicornWorker -w ${WEB_CONCURRENCY} -b 0.0.0.0:8000 --forwarded-allow-ips '*' --timeout 60 --graceful-timeout 30 --access-logfile -"]
