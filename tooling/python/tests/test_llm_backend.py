"""Tests for the provider-agnostic LLM backend (no network, no real CLIs)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import llm_backend as lb  # noqa: E402

ENV = ("MA_LLM_BACKEND", "MA_LLM_MODEL", "MA_LLM_CMD", "LLM_API_BASE", "LLM_API_KEY",
       "LLM_MODEL", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "LLM_HEADERS_JSON")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(lb.shutil, "which", lambda name: None)


def test_auto_order(monkeypatch):
    with pytest.raises(SystemExit):
        lb.resolve_backend()
    monkeypatch.setattr(lb.shutil, "which", lambda n: f"/usr/bin/{n}" if n in ("codex", "gemini") else None)
    assert lb.resolve_backend() == "codex"
    monkeypatch.setenv("LLM_API_BASE", "http://localhost:11434")
    assert lb.resolve_backend() == "openai"
    monkeypatch.setenv("MA_LLM_CMD", "cat")
    assert lb.resolve_backend() == "cmd"
    monkeypatch.setenv("MA_LLM_BACKEND", "gemini")
    assert lb.resolve_backend() == "gemini"
    with pytest.raises(SystemExit):
        lb.resolve_backend("nonsense")


def test_models(monkeypatch):
    assert lb.resolve_model("claude") == "haiku"
    assert lb.resolve_model("codex") is None
    monkeypatch.setenv("LLM_MODEL", "llama3.1")
    assert lb.resolve_model("openai") == "llama3.1"
    monkeypatch.setenv("MA_LLM_MODEL", "big")
    assert lb.resolve_model("claude") == "big"


def test_cmd_backend_roundtrip(monkeypatch):
    monkeypatch.setenv("MA_LLM_CMD", f"{sys.executable} -c \"import sys; print(sys.stdin.read().upper())\"")
    assert lb.complete("include", backend="cmd") == "INCLUDE"


def _fake_run(stdout, record):
    def run(cmd, input=None, **kw):
        record.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")
    return run


def test_claude_envelope_and_bare(monkeypatch):
    calls: list = []
    monkeypatch.setattr(lb.subprocess, "run", _fake_run(json.dumps({"result": "EXCLUDE", "is_error": False}), calls))
    assert lb.complete("p", backend="claude") == "EXCLUDE"
    assert "--bare" not in calls[-1] and calls[-1][-2:] == ["--model", "haiku"]
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
    lb.complete("p", backend="claude")
    assert "--bare" in calls[-1]
    monkeypatch.setattr(lb.subprocess, "run", _fake_run(json.dumps({"result": "boom", "is_error": True}), calls))
    with pytest.raises(lb.LLMError):
        lb.complete("p", backend="claude")


def test_gemini_envelope(monkeypatch):
    calls: list = []
    monkeypatch.setattr(lb.subprocess, "run", _fake_run(json.dumps({"response": "MAYBE"}), calls))
    assert lb.complete("p", backend="gemini", model="m") == "MAYBE"
    assert calls[-1][0] == "gemini" and calls[-1][-2:] == ["--model", "m"]


def test_codex_reads_last_message(monkeypatch):
    def run(cmd, input=None, **kw):
        Path(cmd[cmd.index("--output-last-message") + 1]).write_text("INCLUDE\n")
        assert cmd[-1] == "-" and input == "p"
        return subprocess.CompletedProcess(cmd, 0, stdout="log noise", stderr="")
    monkeypatch.setattr(lb.subprocess, "run", run)
    assert lb.complete("p", backend="codex") == "INCLUDE"


def test_openai_request(monkeypatch):
    seen = {}

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps({"choices": [{"message": {"content": " OK "}}]}).encode()

    def urlopen(req, timeout):
        seen["url"], seen["auth"] = req.full_url, req.headers.get("Authorization")
        seen["body"] = json.loads(req.data)
        return Resp()

    monkeypatch.setattr(lb.urllib.request, "urlopen", urlopen)
    monkeypatch.setenv("LLM_API_BASE", "http://localhost:11434/v1")
    monkeypatch.setenv("MA_LLM_MODEL", "llama3.1")
    assert lb.complete("hi", backend="openai") == "OK"
    assert seen["url"] == "http://localhost:11434/v1/chat/completions" and seen["auth"] is None
    assert seen["body"]["model"] == "llama3.1"


def test_check_available_messages(monkeypatch):
    with pytest.raises(SystemExit, match="not on PATH"):
        lb.check_available("codex")
    with pytest.raises(SystemExit, match="needs a model"):
        lb.check_available("openai")
