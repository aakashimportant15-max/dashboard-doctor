"""Pipeline end-to-end tests: keys, json, telco story, degradation, cache, timings."""

from __future__ import annotations

import json

from engine import pipeline


def test_report_has_expected_keys(churn_df):
    report = pipeline.analyze(churn_df)
    for key in (
        "meta",
        "profile",
        "quality",
        "charts",
        "kpis",
        "dashboard_warnings",
        "warnings",
        "timings",
    ):
        assert key in report
    assert report["timings"]
    for stage in ("profile", "quality", "charts", "kpis"):
        assert stage in report["timings"]


def test_json_serializable(clean_df):
    report = pipeline.analyze(clean_df)
    json.dumps(report)


def test_telco_contract_churn_story():
    report = pipeline.analyze("data/sample/telco_churn.csv")
    charts = report["charts"]
    assert charts, "no charts produced"
    # Contract must appear as a churn driver in the top charts or insights
    texts = json.dumps(charts)
    assert "Contract" in texts
    gap_insights = [
        i
        for c in charts
        for i in c.get("insights", [])
        if i["type"] == "Gap" and "Contract" in i["evidence"].get("column", "")
    ]
    assert gap_insights
    top = gap_insights[0]["evidence"]
    assert top["top_group"] == "Month-to-month"
    assert top["top_value"] > top["bottom_value"]


def test_graceful_degradation(churn_df, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("engine.quality.assess_quality", boom)
    report = pipeline.analyze(churn_df)
    assert report["charts"], "other stages should still run"
    assert any("Stage 'quality'" in w for w in report["warnings"])


def test_caching(churn_df):
    pipeline.clear_cache()
    r1 = pipeline.analyze(churn_df)
    r2 = pipeline.analyze(churn_df)
    assert r1 is r2  # same object from cache


def test_cache_not_used_for_new_frame(churn_df, clean_df):
    pipeline.clear_cache()
    r1 = pipeline.analyze(churn_df)
    r2 = pipeline.analyze(clean_df)
    assert r1 is not r2


def test_file_input(workdir_sample):
    report = pipeline.analyze(workdir_sample)
    assert report["meta"]["file"] == "sample.csv"
    assert report["charts"]


def test_kpis_present(sales_df):
    report = pipeline.analyze(sales_df)
    assert 1 <= len(report["kpis"]) <= 4


def test_quality_score_range(clean_df):
    report = pipeline.analyze(clean_df)
    assert 0 <= report["quality"]["score"] <= 100
