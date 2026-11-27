# Demo script — 2–3 minute video storyboard

Everything shown is SYNTHETIC data (`data/sample/telco_churn.csv` and
`data/sample/*`). The offline-proof moment is required. Actual recording is a
HUMAN STEP; the narration lines below are to be read as written.

## Pre-flight checklist (before recording)

- [ ] `pytest -m "not slow"` green locally (fast sanity)
- [ ] `streamlit run app/main.py` starts on http://localhost:8501
- [ ] `data/sample/telco_churn.csv` ready in the upload picker
- [ ] screen recorder at 1920×1080, microphone checked
- [ ] Docker Desktop running (for the offline-proof moment)
- [ ] close every window containing anything from `data/real` (must not exist)

## Storyboard (≈ 2:40 total)

| time | on screen | narration (read verbatim or adapt) |
|---|---|---|
| 0:00–0:20 | README in the browser, scroll to the architecture image | "Dashboard Doctor is a rule-based analytics engine: upload a file, and it profiles data quality, recommends the top three charts with a written 'why' for each, computes statistics on exactly what's displayed, and exports a complete offline dashboard." |
| 0:20–0:50 | Streamlit app, Upload tab → upload telco_churn.csv | "I upload the synthetic telco churn file. Everything stays in memory — nothing is written to disk." |
| 0:50–1:20 | Overview tab: quality 94.2/A, fixes, KPI cards, PII banner if any | "The Overview shows data quality with the cost of every fix, KPI cards computed from the data, and a privacy check for PII columns." |
| 1:20–1:50 | Recommendations tab: top-3 charts, expand one to show the 'why', statistics and insights | "Each chart comes with a reason, a real statistical test on the displayed series, and ranked insights. No black-box chart picker." |
| 1:50–2:10 | Customize tab: change a chart, undo, toggle trendline | "Charts stay editable — every change is a config edit with undo, never hand-hacked figure code." |
| 2:10–2:35 | **Offline-proof moment**: disconnect Wi-Fi (show the network icon), run `scripts/verify_offline.ps1` in a terminal, show the ALL-PASS summary | "And here's the trust part: I disconnect the Wi-Fi and run the offline proof battery — a Docker container with NO network runs the full CLI analysis. Everything is 100% offline at runtime." |
| 2:35–2:40 | Export tab → click "Download FULL dashboard" | "One click exports the whole dashboard as a single offline HTML file." |

## Recording checklist (human)

- [ ] all 7 storyboard segments recorded
- [ ] narration legible (no echo), Wi-Fi disconnect visible on screen
- [ ] `scripts/verify_offline.ps1` output visible long enough to read (≥ 3 s)
- [ ] no window, tab or notification shows any real data
- [ ] end card: repo URL + "synthetic data only"

Video file: TO BE FILLED BY HUMAN (link after recording).
