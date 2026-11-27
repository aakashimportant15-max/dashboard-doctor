# Deploying a public demo — HUMAN STEP

**Status: NOT DONE (human step).** This document is the runbook; nothing here
has been executed against a public host, and no public URL exists.

## Golden rule

**Deploy with SYNTHETIC data only.** The image ships `data/sample/*.csv`
(synthetic). Never upload, mount, or paste anything from `data/real/` (or any
real customer file) into a public host — the app is designed for private local
use with real data, and `data/real` is deliberately excluded from the build
context (`.dockerignore`) and from every compose volume.

## Option A — Streamlit Community Cloud (easiest)

1. Push the repository to **your own** GitHub account (HUMAN STEP; nothing has
   been pushed so far).
2. On https://share.streamlit.io → "New app" → select the repo, branch `main`,
   main file `app/main.py`.
3. Advanced settings: Python 3.11+ (the repo pins the same stack as
   `requirements.txt`).
4. The app starts headless with `.streamlit/config.toml`
   (`gatherUsageStats=false`); uploads stay in the browser session.
5. Check "Deploy" → confirm the app loads, then verify it shows only
   `data/sample` content.

Limitation: Community Cloud caps uploads well below the local 600 MB limit —
use the synthetic sample file for the demo.

## Option B — Render (Docker)

1. Push the repo (HUMAN STEP).
2. Render → New Web Service → "Deploy from Docker image/repo" using the
   committed `Dockerfile`.
3. Expose port 8501; health check path `/_stcore/health` (the image already
   defines a HEALTHCHECK on that path).
4. Verify: `curl $URL/_stcore/health` → 200.

## Option C — Fly.io (Docker)

1. `fly launch` with the committed `Dockerfile`, internal port 8501.
2. `fly deploy`; verify `/_stcore/health` returns 200.

## Pre-deploy checks (run these yourself before going public)

```powershell
pytest -m "not slow"                     # fast suite
scripts\verify_offline.ps1               # offline battery, 6/6 PASS
python scripts/run_cli.py data\sample\telco_churn.csv   # CLI smoke
```

## After deploy

- [ ] app URL: TO BE FILLED BY HUMAN
- [ ] screenshot with synthetic data only: TO BE FILLED BY HUMAN
- [ ] confirm no `data/real` file exists on the host
- [ ] update README badge/link (HUMAN STEP)
