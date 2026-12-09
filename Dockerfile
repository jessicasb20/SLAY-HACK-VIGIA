# VIGÍA: imagen para publicar la web y el bot de Telegram juntos. Guía paso a paso: docs/despliegue.md
#
# El hosting la construye solo a partir de este archivo. Para probarla en una PC que tenga Docker:
#   docker build -t vigia .
#   docker run --rm -p 8000:8000 --env-file .env -e VIGIA_SIN_BOT=1 -v vigia-datos:/data vigia
#   y abrir http://localhost:8000   (VIGIA_SIN_BOT=1: para no encender un segundo bot con el mismo token)

FROM python:3.12-slim-bookworm

# uv, la misma herramienta que en las PCs. Versión fija para que la imagen no cambie sola.
COPY --from=ghcr.io/astral-sh/uv:0.10.7 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_NO_CACHE=1 \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# 1) Solo las librerías, exactamente las de uv.lock y sin las de desarrollo (pytest).
#    Esta capa se reutiliza mientras no cambien pyproject.toml ni uv.lock.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev

# 2) Usuario sin privilegios y la carpeta donde vive la base de datos.
#    En el hosting, el disco que no se borra se monta en /data.
RUN useradd --create-home --uid 1000 vigia \
    && mkdir /data \
    && chown vigia:vigia /data

# 3) El proyecto (todo menos lo que excluye .dockerignore: ni .env, ni .venv, ni bases, ni pruebas).
#    Queda a nombre de "vigia" porque la app escribe en data/ el aviso y el pronóstico del día.
COPY --chown=vigia:vigia . .

# Valores para correr dentro de un hosting (scripts/arrancar_servidor.py explica cada uno).
# El hosting pone su propio PORT encima de este. Las claves NO van aquí: se ponen en el panel del hosting.
ENV HOST=0.0.0.0 \
    PORT=8000 \
    FORWARDED_ALLOW_IPS="*" \
    VIGIA_DB=/data/vigia.db

USER vigia
EXPOSE 8000
CMD ["python", "scripts/arrancar_servidor.py"]
