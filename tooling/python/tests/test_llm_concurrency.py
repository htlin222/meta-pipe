"""Parallel LLM steps: same output as a serial run, faster, and resilient to transient errors.

No network and no real model: the `cmd` backend runs a small fake model that answers
deterministically from the prompt and sleeps to mimic latency.
"""

from __future__ import annotations

import csv
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import llm_backend as lb  # noqa: E402


# --------------------------------------------------------------------------- map_ordered


def test_map_ordered_keeps_input_order_and_isolates_errors():
    def f(x):
        time.sleep(0.05 * (5 - x))  # later items finish first
        if x == 2:
            raise ValueError("boom")
        return x * 10

    out = lb.map_ordered(f, range(5), workers=5)
    assert [r for r, _ in out] == [0, 10, None, 30, 40]
    assert isinstance(out[2][1], ValueError) and all(e is None for i, (_, e) in enumerate(out) if i != 2)


def test_map_ordered_is_parallel():
    t = time.perf_counter()
    lb.map_ordered(lambda _: time.sleep(0.2), range(8), workers=8)
    assert time.perf_counter() - t < 0.8  # serial would take 1.6 s


def test_concurrency_setting(monkeypatch):
    monkeypatch.delenv("MA_LLM_CONCURRENCY", raising=False)
    assert lb.concurrency() == 6
    monkeypatch.setenv("MA_LLM_CONCURRENCY", "3")
    assert lb.concurrency() == 3 and lb.concurrency(2) == 2
    monkeypatch.setenv("MA_LLM_CONCURRENCY", "0")
    assert lb.concurrency() == 1  # never below serial


# --------------------------------------------------------------------------- retries


@pytest.fixture
def fake_backend(monkeypatch):
    monkeypatch.setenv("MA_LLM_BACKEND", "cmd")
    monkeypatch.setenv("MA_LLM_CMD", "cat")
    monkeypatch.setattr(lb.time, "sleep", lambda s: None)
    calls = []

    def install(seq):
        it = iter(seq)

        def fn(prompt, timeout, model):
            calls.append(prompt)
            x = next(it)
            if isinstance(x, Exception):
                raise x
            return x

        monkeypatch.setitem(lb._DISPATCH, "cmd", fn)
        return calls

    return install


def test_transient_errors_are_retried(fake_backend):
    calls = fake_backend([lb.TransientLLMError("HTTP 429 rate limit"), lb.TransientLLMError("timed out"), "OK"])
    assert lb.complete("p", retries=2) == "OK" and len(calls) == 3


def test_retries_are_bounded(fake_backend):
    calls = fake_backend([lb.TransientLLMError("overloaded")] * 5)
    with pytest.raises(lb.TransientLLMError):
        lb.complete("p", retries=1)
    assert len(calls) == 2


def test_permanent_errors_are_not_retried(fake_backend):
    calls = fake_backend([lb.LLMError("invalid model"), "OK"])
    with pytest.raises(lb.LLMError):
        lb.complete("p", retries=3)
    assert len(calls) == 1


def test_subprocess_timeout_is_transient(monkeypatch):
    monkeypatch.setenv("MA_LLM_BACKEND", "cmd")
    monkeypatch.setenv("MA_LLM_CMD", f"{sys.executable} -c 'import time; time.sleep(5)'")
    with pytest.raises(lb.TransientLLMError):
        lb.complete("p", timeout=1, retries=0)


def test_rate_limit_exit_is_transient_but_bad_flag_is_not(monkeypatch):
    monkeypatch.setenv("MA_LLM_BACKEND", "cmd")
    monkeypatch.setenv("MA_LLM_CMD", f"{sys.executable} -c 'import sys; sys.exit(\"Error 429: rate limit\")'")
    with pytest.raises(lb.TransientLLMError):
        lb.complete("p", retries=0)
    monkeypatch.setenv("MA_LLM_CMD", f"{sys.executable} -c 'import sys; sys.exit(\"unknown option --foo\")'")
    with pytest.raises(lb.LLMError) as e:
        lb.complete("p", retries=0)
    assert not isinstance(e.value, lb.TransientLLMError)


# --------------------------------------------------------------------------- ai_screen end to end

FAKE_MODEL = textwrap.dedent(
    """
    import hashlib, re, sys, time
    p = sys.stdin.read()
    time.sleep(0.25)
    def verdict(title):
        h = int(hashlib.sha1(title.encode()).hexdigest(), 16) % 3
        return ["INCLUDE", "EXCLUDE", "MAYBE"][h]
    recs = re.findall(r"### RECORD (\\d+)\\nTitle: (.*)", p)
    if recs:  # batch prompt
        for n, t in recs:
            print(f"RECORD {n} | DECISION: {verdict(t)} | REASON: r{n} | CONFIDENCE: HIGH | EXCLUSION_CODE: NONE")
    else:
        t = re.search(r"Title: (.*)", p).group(1)
        print(f"DECISION: {verdict(t)}\\nREASON: because {t[:10]}\\nCONFIDENCE: MEDIUM\\nEXCLUSION_CODE: NONE")
    """
)


def _project(tmp_path: Path, n: int) -> Path:
    proj = tmp_path / "projects" / "demo"
    (proj / "03_screening").mkdir(parents=True)
    (proj / "01_protocol").mkdir()
    (proj / "01_protocol" / "eligibility.md").write_text("Include RCTs.")
    cols = ["RecordID", "PMID", "Title", "Abstract", "Year", "Authors", "Journal",
            "Reviewer1_Decision", "Reviewer1_Reason", "Notes"]
    with open(proj / "03_screening" / "screening-database.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for i in range(n):
            w.writerow({"RecordID": f"r{i}", "PMID": str(1000 + i), "Title": f"Trial number {i}",
                        "Abstract": "a", "Year": "2024", "Authors": "x", "Journal": "j"})
    return proj


def _screen(tmp_path: Path, rnd: str, *extra: str) -> tuple[bytes, float]:
    model = tmp_path / "fake_model.py"
    model.write_text(FAKE_MODEL)
    env = {**os.environ, "MA_PIPE_ROOT": str(tmp_path), "MA_LLM_BACKEND": "cmd",
           "MA_LLM_CMD": f"{sys.executable} {model}"}
    t = time.perf_counter()
    r = subprocess.run([sys.executable, str(HERE / "ai_screen.py"), "--project", "demo", "--round", rnd, *extra],
                       env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    out = tmp_path / "projects" / "demo" / "03_screening" / rnd / "decisions.csv"
    return out.read_bytes(), time.perf_counter() - t


@pytest.mark.parametrize("batch", ["1", "3"])
def test_parallel_screening_matches_serial(tmp_path, batch):
    _project(tmp_path, 12)
    serial, t1 = _screen(tmp_path, "serial", "--workers", "1", "--batch", batch)
    parallel, t6 = _screen(tmp_path, "parallel", "--workers", "6", "--batch", batch)
    assert serial == parallel  # byte-identical decisions file
    rows = list(csv.DictReader(serial.decode().splitlines()))
    assert len(rows) == 12 and all(r["Reviewer1_Decision"] in {"include", "exclude", "maybe"} for r in rows)
    if batch == "1":
        assert t6 < t1 / 2  # 12 calls x 0.25 s: ~3 s serial vs ~0.5 s with 6 workers (+ startup)


# --------------------------------------------------------------------------- extraction and RoB 2

FAKE_JSON_MODEL = textwrap.dedent(
    """
    import json, re, sys, time
    p = sys.stdin.read()
    time.sleep(0.2)
    rid = re.search(r"(rec\\d+)", p).group(1)
    if "RoB 2" in p or "risk of bias" in p.lower():
        odd = int(rid[3:]) % 2
        doms = ["d1_randomization", "d2_deviations", "d3_missing_data", "d4_measurement", "d5_selective_reporting"]
        ans = {k: "Low" for k in doms}
        if not odd:
            ans["d4_measurement"] = "Some concerns"
        print(json.dumps(ans | {"overall": "Low" if odd else "Some concerns"}))
    else:
        k = int(rid[3:])
        print(json.dumps([{"arm_label": f"A{k}", "n_randomized": 100 + k, "pcr_events": 40 + k},
                          {"arm_label": f"B{k}", "n_randomized": 100 + k, "pcr_events": "NR", "pcr_pct": "33"}]))
    """
)


def _ft_project(tmp_path: Path, n: int) -> None:
    proj = tmp_path / "projects" / "demo"
    for d in ("03_screening", "04_fulltext", "05_extraction", "08_reviews"):
        (proj / d).mkdir(parents=True, exist_ok=True)
    # assess_rob2.py and extract_arms_llm.py take the outcome and the nodes from the protocol
    (proj / "01_protocol").mkdir(parents=True, exist_ok=True)
    (proj / "01_protocol/pico.yaml").write_text(
        'outcomes:\n  primary: "pCR"\nanalysis_plan:\n  nodes: ["N1 control", "N2 experimental"]\n')
    rows = [{"record_id": f"rec{i}", "title": f"rec{i} randomised trial", "FT_Final_Decision": "include"} for i in range(n)]
    rows.append({"record_id": "rec999", "title": "excluded", "FT_Final_Decision": "exclude"})
    for name, cols, data in (
        ("04_fulltext/fulltext_decisions.csv", ["record_id", "title", "FT_Final_Decision"], rows),
        ("04_fulltext/manifest.csv", ["record_id", "file_path", "nctid", "year", "source"],
         [{"record_id": r["record_id"], "file_path": "", "nctid": "", "year": "2024", "source": "pubmed"} for r in rows]),
        ("03_screening/screening-database.csv", ["RecordID", "Abstract"],
         [{"RecordID": r["record_id"], "Abstract": f"Abstract of {r['record_id']}: randomised, pCR reported."} for r in rows]),
    ):
        with open(proj / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(data)


def _run_script(tmp_path: Path, script: str, workers: str) -> None:
    model = tmp_path / "fake_json_model.py"
    model.write_text(FAKE_JSON_MODEL)
    env = {**os.environ, "MA_PIPE_ROOT": str(tmp_path), "MA_LLM_BACKEND": "cmd",
           "MA_LLM_CMD": f"{sys.executable} {model}"}
    r = subprocess.run([sys.executable, str(HERE / script), "--project", "demo", "--workers", workers],
                       env=env, capture_output=True, text=True, timeout=300, cwd=HERE)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]


def test_parallel_extraction_matches_serial(tmp_path):
    _ft_project(tmp_path, 8)
    out = tmp_path / "projects" / "demo" / "05_extraction" / "arms_llm.csv"
    _run_script(tmp_path, "extract_arms_llm.py", "1")
    serial = out.read_bytes()
    _run_script(tmp_path, "extract_arms_llm.py", "6")
    assert out.read_bytes() == serial
    rows = list(csv.DictReader(serial.decode().splitlines()))
    assert [r["arm_label"] for r in rows] == [f"{a}{k}" for k in range(8) for a in "AB"]  # input order kept


def test_parallel_rob2_matches_serial(tmp_path):
    _ft_project(tmp_path, 6)
    epmc = tmp_path / "projects" / "demo" / "05_extraction" / "sources" / "epmc"
    epmc.mkdir(parents=True)
    for i in range(5):  # rec5 has no full text: must stay "not_assessable" without an LLM call
        (epmc / f"rec{i}.xml").write_text(f"<article><body><p>rec{i} methods: central pathology review.</p></body></article>")
    out = tmp_path / "projects" / "demo" / "08_reviews" / "rob2_assessment.csv"
    _run_script(tmp_path, "assess_rob2.py", "1")
    serial = out.read_bytes()
    _run_script(tmp_path, "assess_rob2.py", "6")
    assert out.read_bytes() == serial
    overall = [r["overall"] for r in csv.DictReader(serial.decode().splitlines())]
    assert overall == ["Some concerns", "Low", "Some concerns", "Low", "Some concerns", "not_assessable"]
