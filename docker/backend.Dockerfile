FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY docker/requirements-backend.txt /tmp/requirements-backend.txt
RUN pip install --no-cache-dir -r /tmp/requirements-backend.txt

# Стартовая копия (в разработке перекрывается volume)
COPY backend/ /app/backend/

# Watchdog watchmedo: перезапуск uvicorn при изменении *.py (каталог смонтирован с хоста)
CMD ["watchmedo", "auto-restart", "--directory=/app/backend", "--pattern=*.py", "--recursive", "--", "uvicorn", "crm:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "/app/backend"]
