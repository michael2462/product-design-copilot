# Product Design Copilot - Flask API + LangGraph.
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
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY scripts/ ./scripts/
COPY knowledge-base/ ./knowledge-base/

# Run as a non-root user.
RUN useradd --create-home --uid 10001 copilot && chown -R copilot:copilot /app
USER copilot

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:5000/health', timeout=4).status==200 else 1)"

CMD ["python", "-m", "app.api"]
