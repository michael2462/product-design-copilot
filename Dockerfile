# Product Design Copilot - Flask API + LangGraph, served by gunicorn.
# Build:  docker build -t product-design-copilot .
# Secrets are never baked in; they arrive as environment variables at run time.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    HOST=0.0.0.0 \
    PORT=5000

WORKDIR /app

# Dependencies first so application edits do not invalidate the pip layer.
COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt

COPY app/ ./app/
COPY scripts/ ./scripts/
COPY tests/ ./tests/
COPY knowledge-base/ ./knowledge-base/

# Run as a non-root user.
RUN useradd --create-home --uid 10001 copilot && chown -R copilot:copilot /app
USER copilot

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os,urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%s/health' % (os.getenv('PORT') or 5000), timeout=4).status==200 else 1)"

# A production WSGI server instead of Flask's development server. Two worker
# processes x 8 threads; reviews take 5-30 s and wait on network I/O, so threads
# carry the concurrency. --timeout must exceed the slowest request (n8n: 120 s).
# The app writes its own structured request log, so gunicorn's access log is off.
# The port is $PORT when the platform sets it (Vercel, Render, Cloud Run), else 5000.
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-5000} --workers 2 --threads 8 --timeout 180 --graceful-timeout 30 'app.api:create_app()'"]
