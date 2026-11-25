# Docker (Dashboard Doctor)

The image is fully offline at runtime: engine, app, config and the SYNTHETIC
sample data only (`data/real` is excluded by `.dockerignore` and never copied,
mounted or baked in). Inside the container Streamlit binds 0.0.0.0 (required
for port mapping); the HOST side is restricted to 127.0.0.1.

## Build

```powershell
cd "E:\data analysts project\Dashboard_Doctor"
docker build -t dashboard-doctor .
```

Pinned dependencies for python:3.11-slim live in `requirements-docker.txt`
(pandas 2.3.3, numpy 2.2.6, scipy 1.15.3, plotly 5.24.1, streamlit 1.67.0,
kaleido 0.2.1 — kaleido 0.2.1 bundles its own chromium, so no extra system
packages are needed and PNG export works in the container).

## Run the engine CLI with zero network (offline proof)

```powershell
docker run --rm --network none dashboard-doctor python scripts/run_cli.py data/sample/telco_churn.csv
```

## Run the app (host loopback only)

```powershell
docker run --rm -p 127.0.0.1:8501:8501 dashboard-doctor
# health: http://localhost:8501/_stcore/health
```

or with compose:

```powershell
docker compose up -d app
docker compose down
```

`docker-compose.yml` publishes `127.0.0.1:8501:8501` ONLY — never 0.0.0.0 on
the host — and mounts nothing (no `data/real`, ever).

## Dev profile (edit without rebuild)

```powershell
docker compose --profile dev up --build
# app on http://localhost:8502 ; bind-mounts app/, engine/, config/,
# .streamlit/ read-only into the container
```

## Health

The Dockerfile has a `HEALTHCHECK` probing `http://127.0.0.1:8501/_stcore/health`
(own-localhost only). `docker ps` shows `Up (healthy)`; Streamlit telemetry is
off via `.streamlit/config.toml` and the `STREAMLIT_BROWSER_GATHER_USAGE_STATS`
environment variable.

## PNG export in the container

Kaleido 0.2.1 renders PNGs inside the Linux image with no system packages
(verified: `fig.to_image(format="png")` returned 67,790 bytes inside
`--network none`). If a future kaleido upgrade needs chromium, the graceful
degradation in the Export tab ("PNG export unavailable") still applies.
