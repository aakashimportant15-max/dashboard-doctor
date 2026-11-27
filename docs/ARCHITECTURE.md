# Dashboard Doctor — Architecture

## Data flow (generated diagram)

`scripts/make_architecture.py` draws this with matplotlib (Agg backend, no
network). Re-run it after changing the pipeline stages.

![Dashboard Doctor architecture](images/architecture.png)

## Mermaid diagram

```mermaid
flowchart TD
    A["CSV / Excel upload<br>(in-memory, never on disk)"] --> B["loader<br>(chunked > 100 MB, seeded sample cap 500k)"]
    B --> C["cleaning<br>(dtypes, dates, duplicates, outliers bounds)"]
    C --> D["profiler<br>(types, semantics, PII flags, missing patterns)"]
    D --> E["quality<br>(score, penalties, ranked fixes)"]
    D --> F["stats_tests<br>(chi-square / ANOVA / correlation,<br>seeded 50k sample above stats.test_sample_rows)"]
    D --> G["chart_rules<br>(scored candidates, diversity constraints,<br>top-3)"]
    G --> H["chart_data<br>(the exact series each chart displays)"]
    H --> I["renderer (Plotly)<br>(point caps, inline trendlines)"]
    I --> J["design_rules<br>(violation checks + apply_fixes)"]
    D --> K["insights / kpi<br>(frame-wide base computed once per run)"]
    G --> J
    J --> L["pipeline.analyze()<br>(5 stages, fingerprint cache)"]
    L --> M["Streamlit app / CLI / exports"]
    M --> N["offline exports:<br>HTML, full dashboard, Markdown, JSON"]
```

## Module map

| module | responsibility | key guarantees |
|---|---|---|
| `engine/loader.py` | CSV/Excel ingest, 600 MB upload limit, chunked streaming above `loader.chunk_threshold_mb` | never writes uploads to disk; `data/real` never read |
| `engine/cleaning.py` | dtype coercion, text-number cleaning, date parsing, duplicate names | pure functions; never mutates the caller's frame |
| `engine/profiler.py` | column types, semantics, PII warnings, missing-value patterns | type thresholds all in `config/rules.yaml` |
| `engine/quality.py` | quality score with penalties and ranked fixes | penalties capped; fix impacts are measured gains |
| `engine/stats_tests.py` | chi-square, ANOVA/Kruskal, correlation | never raises on bad input; deterministic 50k sample cap |
| `engine/chart_rules.py` | candidate scoring + diversity constraints | unordered-pair dedupe, role-variety margin, corr-family cap |
| `engine/chart_data.py` | filters → aggregation → top-N; the displayed series | same series used by renderer AND trend insight |
| `engine/renderer.py` | Plotly figures with point caps (`renderer.*` in rules.yaml) | deterministic sample seed 42 |
| `engine/design_rules.py` | design warnings + `apply_fixes` | every warning non-blank; fixes are config edits only |
| `engine/insights.py` | ranked insights; trend on the displayed series | r always equals the chart's own stats r |
| `engine/kpi.py` | KPI cards with real computed values | no invented numbers; missing values → None |
| `engine/pii.py` | PII detection (pattern + name), masking | never reports values; masked frames stay in memory |
| `engine/pipeline.py` | 5-stage orchestration with fingerprint cache | stage timings in the report |
| `app/` | Streamlit UI (Upload/Overview/Recommendations/Customize/Export) | undo/redo history; everything in session state |

## Offline guarantees (enforced by tests)

- `tests/test_offline.py` AST-scans every `engine/`, `scripts/` and `app/`
  module for forbidden imports (requests, urllib, socket, http, websocket, …)
  and runs `pipeline.analyze` with all sockets blocked.
- `scripts/verify_offline.ps1` / `.sh` repeat the proof end-to-end: docker
  build, CLI run with `--network none`, offline tests, loopback-only compose
  ports, telemetry off, and no `data/real` mount.
