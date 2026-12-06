# ── Stage 1: build ────────────────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --upgrade pip && \
    pip install --no-cache-dir --prefix=/install -r requirements.txt

# ── Stage 2: runtime ──────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

# Non-root user for IBM Cloud Code Engine / Kubernetes
RUN useradd -m -u 1001 appuser
WORKDIR /app

# Copy installed packages
COPY --from=builder /install /usr/local

# Copy application source
COPY backend/  ./backend/
COPY frontend/ ./frontend/
COPY data/     ./data/

# ChromaDB persistence directory
RUN mkdir -p /app/chroma_db && chown -R appuser:appuser /app

USER appuser

WORKDIR /app/backend

# Expose port used by IBM Cloud Code Engine (8080 by default)
EXPOSE 8080

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/api/health')"

# Start: auto-ingest happens inside lifespan event handler in main.py
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]
