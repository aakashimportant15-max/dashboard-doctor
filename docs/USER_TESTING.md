# User Testing Kit (Dashboard Doctor)

Everything in this kit is SYNTHETIC-data based. No real customer data is ever
loaded in a user-testing session. Actual results are collected by a human
facilitator; every result cell below is `TO BE FILLED BY HUMAN`.

## Protocol

- **Participants**: 5–10 (target 8). Mix of analysts and non-analysts.
- **Design**: within-subject, alternating order. Odd-numbered participants do
  MANUAL first then TOOL; even-numbered participants do TOOL first then MANUAL
  (counterbalances learning/fatigue effects).
- **Material**: `data/sample/telco_churn.csv` (SYNTHETIC, 7,000 rows).
- **Task (same for both conditions)**:
  "Build a dashboard from this churn file: pick the KPIs and the top 3 charts
  you would show a manager, and write one sentence per chart explaining why
  you chose it."
- **Manual condition**: any BI/spreadsheet tool the participant normally uses,
  starting from an empty canvas.
- **Tool condition**: Dashboard Doctor (`streamlit run app/main.py`), upload
  the file, review Overview/Recommendations, adjust in Customize if wanted,
  export the full dashboard.
- **Consent line (read aloud / shown on screen)**:
  "I agree to participate in this usability session. My screen and timing may
  be recorded for internal product evaluation only, I can stop at any time,
  and no personal data of mine is collected."
- **Facilitation rules**: no hints during the task; note every question the
  participant asks (confusion signal); stop each condition at 25 minutes.

## Metrics collected per participant

| metric | source |
|---|---|
| time to dashboard (minutes) | facilitator stopwatch, both conditions |
| chart changes after first render (count) | Customize-tab interactions in the tool; revision count manual |
| confidence 1–5 ("I trust this dashboard to support the decision") | post-task question |
| 5 SUS-style statements (agree 1–5) | post-task questionnaire, tool condition only |

The 5 statements (adapted from SUS, simplified):

1. "I think that I would like to use this tool frequently." (1–5)
2. "I found the charts' 'why' explanations useful." (1–5)
3. "I felt confident choosing which charts to present." (1–5)
4. "I found the tool unnecessarily complex." (1–5, reversed)
5. "I would need support to be able to use this tool." (1–5, reversed)

## Results table (fill by human, then run `scripts/analyze_user_tests.py`)

The machine-readable table lives in `data/user_tests_template.csv`
(headers only — participants are added by the human facilitator).
The script computes mean/median time saved, the SUS-style score and the
confidence summary, and writes `docs/USER_TESTING_RESULTS.md`.

| metric | value |
|---|---|
| participants completed | TO BE FILLED BY HUMAN |
| mean time manual (min) | TO BE FILLED BY HUMAN |
| mean time tool (min) | TO BE FILLED BY HUMAN |
| mean time saved (min) | TO BE FILLED BY HUMAN |
| median time saved (min) | TO BE FILLED BY HUMAN |
| mean chart changes (tool) | TO BE FILLED BY HUMAN |
| mean confidence manual (1–5) | TO BE FILLED BY HUMAN |
| mean confidence tool (1–5) | TO BE FILLED BY HUMAN |
| SUS-style score (0–100) | TO BE FILLED BY HUMAN |
| notable quotes | TO BE FILLED BY HUMAN |

## How to run the analysis (after data collection)

```powershell
python scripts/analyze_user_tests.py data\user_tests.csv
```

Handles missing/partial rows and an empty file without crashing (writes an
explicit "no data yet" results page).
