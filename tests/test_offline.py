"""Offline tests: AST import scan + blocked-socket run prove zero network use."""

from __future__ import annotations

import ast
import socket
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "engine"
SCRIPTS = ROOT / "scripts"
APP = ROOT / "app"

FORBIDDEN_MODULES = {
    "requests",
    "urllib",
    "urllib3",
    "httpx",
    "aiohttp",
    "socket",
    "http.client",
    "http",
    "ftplib",
    "smtplib",
    "telnetlib",
    "asyncio",
    "openai",
    "anthropic",
    "google.generativeai",
    "cohere",
    "huggingface_hub",
    "boto3",
    "azure",
    "google.cloud",
    "twilio",
    "sendgrid",
    "socketserver",
    "xmlrpc",
    "websocket",
}


def _iter_source_files():
    for base in (ENGINE, SCRIPTS, APP):
        yield from sorted(base.glob("*.py"))


def _all_imported_names(tree: ast.AST) -> list[str]:
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                names.append(node.module)
    return names


def test_no_forbidden_imports_in_engine_scripts_and_app():
    offenders = []
    for py in _iter_source_files():
        tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        for name in _all_imported_names(tree):
            root = name.split(".")[0]
            if name in FORBIDDEN_MODULES or root in FORBIDDEN_MODULES:
                offenders.append(f"{py.name}: import {name}")
    assert not offenders, f"Forbidden network imports found: {offenders}"


def test_socket_blocked_during_analyze(churn_df):
    """pipeline.analyze must complete while every socket is impossible to open."""

    def deny(*args, **kwargs):
        raise OSError("network access denied by test")

    original = socket.socket
    socket.socket = deny
    try:
        from engine import pipeline

        pipeline.clear_cache()
        report = pipeline.analyze(churn_df)
        assert report["charts"]
        assert "charts" in report["timings"]
    finally:
        socket.socket = original


def test_socket_blocked_during_file_analyze():
    sample = ROOT / "data" / "sample" / "telco_churn.csv"
    if not sample.exists():
        pytest.skip("sample data not generated yet")

    def deny(*args, **kwargs):
        raise OSError("network access denied by test")

    original = socket.socket
    socket.socket = deny
    try:
        from engine import pipeline

        pipeline.clear_cache()
        report = pipeline.analyze(str(sample))
        assert report["meta"]["offline"] is True
    finally:
        socket.socket = original
