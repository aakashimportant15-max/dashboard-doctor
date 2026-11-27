# Resume bullets

Only measured values from this repository. `[X]` marks numbers that come from
user testing (protocol ready, sessions are a human step).

- Built **Dashboard Doctor**, a rule-based, privacy-first analytics engine
  (Python, pandas, Plotly, Streamlit) with CLI + web app: data-quality scoring
  with fix-impact estimates, top-3 diverse chart recommendations with written
  reasons and statistical support, KPI cards, auto-insights, and one-click
  offline dashboard export.
- **310 passing tests, 90% engine coverage** (plain `pytest --cov=engine`),
  ruff + black clean, including property-based tests, a 61-case synthetic
  benchmark gold set, and AppTest end-to-end flows.
- Chart-recommendation quality validated on a **61-case synthetic gold set
  (20 blind, expectations locked before the first run): first-run blind
  accuracy 90%, 100% top-1 after rule tuning**; every weight change recorded
  with before/after numbers.
- Proved **100% offline runtime**: AST import scanning + socket-blocked
  analysis tests, Docker run with `--network none`, and a repeatable
  `verify_offline.ps1` battery (6/6 checks).
- Cut analyze() wall time **5.7× at 500k rows (153.4 s → 27.0 s)** and 3.4× at
  100k rows via cProfile-guided fixes (vectorized mappings, seeded 50k-row
  stats-test sample, insight base reuse) with unchanged benchmark results;
  peak memory bounded at 69 MB via point caps and chunked CSV streaming
  (63 MB peak on a ~150 MB file vs 231 MB whole-file).
- Designed a **user-testing kit** (protocol, counterbalanced manual-vs-tool
  order, SUS-style metrics, analysis script): time saved and SUS results
  pending — `[X] participants, [X] min mean time saved, SUS [X]` (TO BE
  FILLED BY HUMAN).
- Diagnosed and fixed a trust bug class where trend insights contradicted the
  chart's own statistics (shared displayed-series binning; insight r equals
  chart r within 1e-6), plus PII detection/masking (pattern + name heuristics,
  certain/possible confidence) applied before analysis and export.
- Authored architecture, rules reference (auto-verified against `rules.yaml`),
  interview prep, and a 2–3 minute demo script with an offline-proof moment;
  Dockerized (non-root image, loopback-only port, healthcheck) with a CI
  workflow ready for GitHub (push is a pending human step).
