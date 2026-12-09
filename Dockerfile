FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY tests ./tests

# Train at build time so the image ships with a ready model (no cold-start delay).
RUN python -m app.train_model

# Run as a non-root user; logs/ must be writable for the alert log.
RUN useradd --create-home appuser && mkdir -p /srv/logs && chown -R appuser /srv
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# One process, several threads: the stream engine runs in background threads inside it.
CMD ["waitress-serve", "--port=8000", "--threads=4", "app.main:app"]
