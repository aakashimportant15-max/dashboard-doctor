# Dashboard Doctor — offline Streamlit app (privacy-first).
# Build:   docker build -t dashboard-doctor .
# Run CLI: docker run --rm --network none dashboard-doctor \
#            python scripts/run_cli.py data/sample/telco_churn.csv
# Run app: docker run --rm -p 127.0.0.1:8501:8501 dashboard-doctor

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app

# dependencies only first (better layer caching)
COPY requirements-docker.txt /app/requirements-docker.txt
RUN pip install --no-cache-dir -r requirements-docker.txt

# application code + config + SYNTHETIC sample data only (data/real is
# excluded via .dockerignore and is never copied or mounted)
COPY engine/ /app/engine/
COPY app/ /app/app/
COPY config/ /app/config/
COPY scripts/ /app/scripts/
COPY data/sample/ /app/data/sample/
COPY .streamlit/ /app/.streamlit/
COPY pyproject.toml README.md /app/

# non-root user; app folder owned but read-only for runtime safety
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8501

# the app never opens network connections; the healthcheck only probes its
# own localhost endpoint (infra plumbing, not app traffic)
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=4)" || exit 1

# 0.0.0.0 INSIDE the container (required for port mapping); the host side is
# restricted to 127.0.0.1 by docker-compose.yml / the documented docker run -p
CMD ["streamlit", "run", "app/main.py", "--server.address", "0.0.0.0", "--server.port", "8501"]
