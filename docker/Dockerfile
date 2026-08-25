# Build context is the project root:
#   docker build -f docker/Dockerfile -t wikispot-web .
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

ENV PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    DJANGO_SETTINGS_MODULE=config.settings

WORKDIR /app

# Install dependencies (cached unless the lockfile changes).
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project --no-dev

# App code (db.sqlite3 and data/ are excluded via .dockerignore).
COPY . .

EXPOSE 8000

# Run migrations, then serve with gunicorn.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py collectstatic --noinput && gunicorn config.wsgi --bind 0.0.0.0:8000 --workers 3"]
