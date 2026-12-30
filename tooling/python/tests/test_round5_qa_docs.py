"""Round 5 audit: documented commands, PRISMA flow arithmetic, AI-use disclosure, citation coverage.

Each test reproduces a run that finished cleanly with a wrong result, a check that passed on input
it should have refused, or a documented command that cannot run (so the gate it names is never
executed). No network and no live LLM: the scripted steps run against a `cmd` backend.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
REPO = HERE.parent.parent

sys.path.insert(0, str(HERE))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _put(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ------------------------------------------------------------------ 1. documented commands

PLACEHOLDER = re.compile(r"[<>{}$*\[\]]")
FENCE = re.compile(r"^\s*(```|~~~)")
RUNNER = re.compile(r"\b(uv run|Rscript|bash|sh)\s+(.*)")
UV_OPTIONS_WITH_VALUE = {"--project", "--with", "--directory", "--python", "-p"}


def documented_files(repo: Path) -> list[Path]:
    return (sorted((repo / "ma-agent-teams/prompts").glob("*.md")) + [repo / "AGENTS.md"]
            + sorted(repo.glob("ma-*/SKILL.md")))


def documented_commands(text: str):
    """(line number, command) for each line of a fenced block (continuations joined) and each
    inline code span."""
    inside, buffer, start = False, "", 0
    for number, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            inside, buffer = not inside, ""
            continue
        if not inside:
            for span in re.finditer(r"`([^`]+)`", line):
                yield number, span.group(1)
            continue
        if not buffer:
            start = number
        stripped = line.rstrip()
        if stripped.endswith("\\"):
            buffer += stripped[:-1] + " "
            continue
        yield start, buffer + stripped
        buffer = ""


def script_templates(repo: Path) -> set[str]:
    """Names of every script the modules ship: a command run from a project folder
    (`Rscript 03_models.R`) names a copied template."""
    names = set()
    for pattern in ("ma-*/scripts/**/*", "ma-*/assets/**/*", "tooling/**/*"):
        names.update(p.name for p in repo.glob(pattern) if p.suffix in (".py", ".R", ".sh") and ".venv" not in p.parts)
    return names


def resolve_script(token: str, doc: Path, repo: Path, templates: set[str]) -> Path | str | None:
    """The script a documented token names: a file, "template" for a copied template or a
    project file named after one, "skip" for a placeholder, None when nothing matches."""
    if PLACEHOLDER.search(token):
        rest = re.sub(r"^.*[>}]/", "", token)  # projects/<name>/06_analysis/01_setup.R -> 06_analysis/01_setup.R
        if PLACEHOLDER.search(rest):
            return "skip"
        return "template" if Path(rest).name in templates else None
    stripped = token
    while stripped.startswith("../"):
        stripped = stripped[3:]
    for base in (repo, repo / "tooling/python", doc.parent):
        for candidate in (base / token, base / stripped):
            if candidate.is_file() and repo.resolve() in candidate.resolve().parents:
                return candidate
    if "/" not in token and token in templates:
        return "template"
    return None


def has_flag(source: str, flag: str) -> bool:
    if re.search(rf"(?<![\w-]){re.escape(flag)}(?![\w-])", source):
        return True
    # argparse.BooleanOptionalAction adds --no-x for a declared --x
    return (flag.startswith("--no-") and "BooleanOptionalAction" in source
            and re.search(rf"(?<![\w-])--{re.escape(flag[5:])}(?![\w-])", source) is not None)


def command_problems(repo: Path, docs: list[Path]) -> tuple[int, list[str]]:
    """Number of script commands checked and one message per unknown script or flag."""
    templates = script_templates(repo)
    checked, problems = 0, []
    for doc in docs:
        for number, line in documented_commands(doc.read_text(encoding="utf-8")):
            line = re.sub(r"\s#\s.*$", "", line)  # trailing shell comment
            for segment in re.split(r"&&|\|\||;|\|", line):
                found = RUNNER.search(segment.strip())
                if not found:
                    continue
                try:
                    tokens = shlex.split(found.group(2))
                except ValueError:
                    tokens = found.group(2).split()
                at = 0
                if found.group(1) == "uv run":
                    while at < len(tokens) and tokens[at].startswith("-"):
                        at += 2 if tokens[at] in UV_OPTIONS_WITH_VALUE else 1
                    if at < len(tokens) and tokens[at] == "python":
                        at += 1
                if at >= len(tokens) or not re.search(r"\.(py|R|sh)$", tokens[at]):
                    continue
                where = f"{doc.relative_to(repo)}:{number}"
                script = resolve_script(tokens[at], doc, repo, templates)
                if script == "skip":
                    continue
                checked += 1
                if script is None:
                    problems.append(f"{where}: no such script {tokens[at]}")
                    continue
                if script == "template":
                    continue
                source = script.read_text(encoding="utf-8", errors="replace")
                for argument in tokens[at + 1:]:
                    flag = argument.split("=")[0]
                    if flag.startswith("--") and len(flag) > 2 and not PLACEHOLDER.search(flag) \
                            and not has_flag(source, flag):
                        problems.append(f"{where}: {script.relative_to(repo)} has no flag {flag}")
    return checked, problems


def test_the_command_checker_finds_an_unknown_script_and_an_unknown_flag(tmp_path):
    """The checker itself: line continuations, placeholders, inline spans, uv options."""
    _put(tmp_path, "tooling/python/real.py", 'p.add_argument("--root")\np.add_argument("--out-md", "-o")\n')
    _put(tmp_path, "ma-x/assets/r/03_models.R", "# template\n")
    doc = _put(tmp_path, "ma-x/SKILL.md", textwrap.dedent("""\
        Run `uv run tooling/python/real.py --root projects/<name>` first, then `uv run <your-script>.py --x`.

        ```bash
        uv run --project tooling/python tooling/python/real.py \\
          --root projects/{{project-name}} \\
          --project {{project-name}}
        cd projects/<name>/06_analysis && Rscript 03_models.R
        Rscript projects/<name>/06_analysis/02_forest.R
        uv run tooling/python/gone.py --root .   # a comment with --flag
        op run --env-file=.env -- uv run tooling/python/real.py --out-md=x.md --[no-]cache
        ```
        """))
    checked, problems = command_problems(tmp_path, [doc])
    assert checked == 6
    assert problems == [
        "ma-x/SKILL.md:4: tooling/python/real.py has no flag --project",
        "ma-x/SKILL.md:8: no such script projects/<name>/06_analysis/02_forest.R",
        "ma-x/SKILL.md:9: no such script tooling/python/gone.py",
    ]


def test_documented_commands_name_scripts_and_flags_that_exist():
    """Role prompts sent teammates to scripts that do not exist and flags the scripts do not have.

    `ma-agent-teams/prompts/qa-auditor.md` ran `tooling/python/claim_audit.py --project <name>` and
    `tooling/python/publication_readiness_score.py --project <name>` (neither path exists), the
    data-extractor prompt ran `validate_extraction.py --project <name>` (no such flag): 12 commands
    in five prompts could not run, so the gates they name were never executed.
    """
    checked, problems = command_problems(REPO, documented_files(REPO))
    assert checked >= 80, f"only {checked} commands were found: the parser no longer reads the documents"
    assert problems == [], "\n".join(problems)


@pytest.mark.parametrize("script, arguments", [
    ("ma-publication-quality/scripts/claim_audit.py", ["--abstract", "a", "--results", "r", "--discussion", "d", "--out", "o"]),
    ("ma-end-to-end/scripts/publication_readiness_score.py", ["--root", "p", "--out", "o"]),
    ("tooling/python/validate_extraction.py", ["--csv", "c", "--data-dict", "d", "--out-md", "o"]),
    ("tooling/python/bib_to_csv.py", ["--in-bib", "a", "--out-csv", "b"]),
])
def test_the_commands_now_in_the_role_prompts_parse(script, arguments):
    """The corrected commands are accepted by the real parsers (argparse exits 2 on a bad flag)."""
    prompts = "\n".join(p.read_text(encoding="utf-8") for p in (REPO / "ma-agent-teams/prompts").glob("*.md"))
    assert script in prompts
    for flag in arguments[::2]:
        assert re.search(rf"{re.escape(script)}[^`]*?{re.escape(flag)}\b", prompts, re.S), (script, flag)
    done = subprocess.run([sys.executable, str(REPO / script), *arguments, "--help"], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr


# ------------------------------------------------------------------ 2. PRISMA flow arithmetic

PRISMA_FLOW = REPO / "ma-manuscript-quarto" / "scripts" / "prisma_flow.py"


def _prisma_project(root: Path) -> Path:
    """10 records screened: 6 excluded, 1 to the registry track, 3 sought. Two more reports from a
    citation search. One database report and one hand-searched report were not retrieved."""
    _put(root, "02_search/round-01/db_counts.csv", "database,retrieved\npubmed,8\nscopus,7\ntotal,15\n")
    _put(root, "02_search/round-01/dedupe.bib",
         "".join(f"@article{{r{i:02d},\n title={{T {i}}},\n year={{2020}}\n}}\n" for i in range(1, 11)))
    decisions = ["include", "include", "maybe", "registry_track"] + ["exclude"] * 6
    _put(root, "03_screening/round-01/decisions.csv", "record_id,final_decision\n"
         + "".join(f"r{i:02d},{d}\n" for i, d in enumerate(decisions, 1)))
    _put(root, "04_fulltext/fulltext_decisions.csv", "record_id,FT_Final_Decision,FT_Exclusion_Code\n"
         "r01,include,\nr02,exclude,WRONG_DESIGN\nr03,not_retrieved,\nh1,not_retrieved,\nh2,include,\n")
    _put(root, "04_fulltext/other_sources.csv", "record_id,source\nh1,citation search\nh2,citation search\n")
    _put(root, "05_extraction/study_map.csv", "record_id,study_id\nr01,S1\nh2,S2\n")
    return root


def _prisma(root: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(PRISMA_FLOW), "--root", str(root), "--out", str(root / "flow.md"),
                           "--out-svg", str(root / "flow.svg"), *extra], capture_output=True, text=True, timeout=120)


def _box(text: str, label: str) -> int:
    found = re.search(rf"\[{re.escape(label)} \(n=(\d+)\)", text)
    assert found, f"no box '{label}' in the diagram"
    return int(found.group(1))


def test_prisma_flow_boxes_add_up_for_each_source(tmp_path):
    """Under --strict, with "Counts reconcile": sought 3 -> not retrieved 2 + assessed 3.

    "Reports sought" counted database reports; "not retrieved" and "assessed" counted every
    report, and the record sent to the registry track was in no box (10 screened -> 6 + 3).
    """
    root = _prisma_project(tmp_path)
    done = _prisma(root, "--strict")
    assert done.returncode == 0, done.stderr
    text = (root / "flow.md").read_text(encoding="utf-8")
    assert "Counts reconcile" in text
    diagram = text.split("```mermaid")[1].split("```")[0]
    database, other = diagram.split("O[Reports sought from other sources")
    other = "[Reports sought from other sources" + other

    assert _box(database, "Records screened") == 10
    assert _box(database, "Records excluded") + _box(database, "Records routed to registry track") \
        + _box(database, "Reports sought for retrieval") == 10
    assert _box(database, "Reports sought for retrieval") == 3
    assert (_box(database, "Reports not retrieved"), _box(database, "Reports assessed for eligibility")) == (1, 2)
    assert _box(other, "Reports sought from other sources") == 2
    assert (_box(other, "Reports not retrieved"), _box(other, "Reports assessed for eligibility")) == (1, 1)
    assert "- Reports not retrieved: 2" in text and "- Reports assessed for eligibility: 3" in text  # every report
    assert "- Databases: sought 3, not retrieved 1, assessed 2, excluded 1, included 1" in text
    assert "- Other sources: sought 2, not retrieved 1, assessed 1, excluded 0, included 1" in text

    svg = (root / "flow.svg").read_text(encoding="utf-8")
    assert "Reports not retrieved: n=1<" in svg and "registry track: n=1<" in svg
    assert "Other sources, reports sought: n=2<" in svg and "not for publication" not in svg


def test_prisma_flow_arithmetic_is_checked_and_an_unreconciled_diagram_says_so(tmp_path):
    """Without --strict a diagram was drawn from counts that do not add up, with nothing on it."""
    prisma_flow = _load("prisma_flow_r5", PRISMA_FLOW)
    good = {"records_screened": 10, "records_excluded": 6, "records_registry_track": 1, "reports_sought": 3,
            "reports_not_retrieved_db": 1, "reports_assessed_db": 2, "reports_excluded_db": 1, "reports_included_db": 1,
            "reports_other_sources": 2, "reports_not_retrieved_other": 1, "reports_assessed_other": 1,
            "reports_excluded_other": 0, "reports_included_other": 1}
    assert prisma_flow.flow_arithmetic(good) == []
    bad = prisma_flow.flow_arithmetic({**good, "reports_assessed_db": 3, "records_excluded": 5})
    assert len(bad) == 3 and bad[0].startswith("Records screened (10) is not the sum of its boxes")
    assert "= 4)" in bad[1] and "databases" in bad[1]
    assert prisma_flow.flow_arithmetic({**good, "reports_assessed_db": None}) == []  # a missing count is its own issue

    root = _prisma_project(tmp_path)
    with (root / "04_fulltext/fulltext_decisions.csv").open("a", encoding="utf-8") as handle:
        handle.write("r11,include,\n")  # a report nobody sought
    done = _prisma(root)
    assert done.returncode == 0, done.stderr
    text = (root / "flow.md").read_text(encoding="utf-8")
    assert "Reports sought for retrieval (databases) (3) is not the sum of its boxes" in text
    assert "do not use this diagram" in text
    assert "Counts do not reconcile" in (root / "flow.svg").read_text(encoding="utf-8")

    strict = _prisma(root, "--strict")
    assert strict.returncode != 0 and "is not the sum of its boxes" in strict.stderr


# ------------------------------------------------------------------ 3. AI-use log and disclosure

AI_DISCLOSURE = HERE / "ai_disclosure.py"
PICO = textwrap.dedent("""
    outcomes:
      primary: "all-cause mortality at 90 days"
    analysis_plan:
      nodes:
        - "PLA placebo"
        - "DRUGA drug A, any dose"
    """)
ROB_LOW = {k: "Low" for k in ("d1_randomization", "d2_deviations", "d3_missing_data", "d4_measurement",
                              "d5_selective_reporting", "overall")}
ARMS = [{"arm_label": "A", "node": "druga", "n_randomized": 50, "pcr_events": 5, "outcome": "pCR"},
        {"arm_label": "B", "node": "N2", "n_randomized": 50, "pcr_events": 7}]


def _write_csv(path: Path, cols: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=cols)
        writer.writeheader()
        writer.writerows(rows)


def _llm_project(tmp_path: Path, rids: list[str], with_text: list[str], model: str) -> Path:
    proj = tmp_path / "projects" / "demo"
    for folder in ("01_protocol", "03_screening", "04_fulltext/pdfs", "05_extraction/sources/epmc", "08_reviews"):
        (proj / folder).mkdir(parents=True, exist_ok=True)
    (proj / "01_protocol/pico.yaml").write_text(PICO, encoding="utf-8")
    _write_csv(proj / "04_fulltext/fulltext_decisions.csv", ["record_id", "title", "FT_Final_Decision"],
               [{"record_id": rid, "title": f"{rid} randomised trial", "FT_Final_Decision": "include"} for rid in rids])
    _write_csv(proj / "04_fulltext/manifest.csv", ["record_id", "file_path", "nctid", "year", "source"],
               [{"record_id": rid, "file_path": "", "nctid": "", "year": "2024", "source": "pubmed"} for rid in rids])
    _write_csv(proj / "03_screening/screening-database.csv", ["RecordID", "Abstract"],
               [{"RecordID": rid, "Abstract": ""} for rid in rids])
    for rid in with_text:
        (proj / "05_extraction/sources/epmc" / f"{rid}.xml").write_text(
            f"<article><body><p>{rid} methods and results.</p></body></article>", encoding="utf-8")
    (tmp_path / "fake_model.py").write_text(model, encoding="utf-8")
    return proj


def _run_llm_script(tmp_path: Path, script: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "MA_PIPE_ROOT": str(tmp_path), "MA_LLM_BACKEND": "cmd",
           "MA_LLM_CMD": f"{sys.executable} {tmp_path / 'fake_model.py'}"}
    return subprocess.run([sys.executable, str(HERE / script), "--project", "demo", "--workers", "1"],
                          env=env, capture_output=True, text=True, timeout=120, cwd=HERE)


def _log(proj: Path) -> dict[str, dict]:
    lines = (proj / "00_overview/ai_use_log.jsonl").read_text(encoding="utf-8").splitlines()
    return {entry["step"]: entry for entry in map(json.loads, lines)}


def test_a_failed_llm_step_is_not_disclosed_as_done(tmp_path):
    """3 of 3 trials failed, both scripts exited 1, and the disclosure said 3 records each.

    The Methods paragraph read "We used a large language model (...) for arm-level data extraction,
    risk-of-bias assessment (RoB 2)".
    """
    proj = _llm_project(tmp_path, ["rec0", "rec1", "rec2"], ["rec0", "rec1", "rec2"],
                        "print('I cannot help with that')\n")
    assert _run_llm_script(tmp_path, "assess_rob2.py").returncode != 0
    assert _run_llm_script(tmp_path, "extract_arms_llm.py").returncode != 0
    log = _log(proj)
    for step in ("risk-of-bias assessment (RoB 2)", "arm-level data extraction"):
        assert (log[step]["n_records"], log[step].get("n_failed")) == (0, 3), log[step]

    md, methods = _load("ai_disclosure_r5a", AI_DISCLOSURE).build(proj)
    assert "| risk-of-bias assessment (RoB 2) | cmd | backend default | 1 | 0 | 3 |" in md
    assert "| arm-level data extraction | cmd | backend default | 1 | 0 | 3 |" in md
    assert "risk-of-bias" not in methods and "data extraction" not in methods
    assert "[tasks]" in methods  # nothing usable was produced: the author has to say what was done


def test_the_ai_use_log_counts_reports_the_model_answered(tmp_path):
    """3 reports with 2 arms each were logged as 6 records; a trial with no full text (no model
    call) was logged as assessed by the AI."""
    model = textwrap.dedent(f"""
        import json, sys
        p = sys.stdin.read()
        print(json.dumps({ROB_LOW!r} if "RoB 2" in p else {ARMS!r}))
        """)
    proj = _llm_project(tmp_path, ["rec0", "rec1", "rec2", "rec3"], ["rec0", "rec1", "rec2"], model)
    rob = _run_llm_script(tmp_path, "assess_rob2.py")
    arms = _run_llm_script(tmp_path, "extract_arms_llm.py")
    assert rob.returncode == 0 and arms.returncode == 0, rob.stderr + arms.stderr
    rows = list(csv.DictReader((proj / "05_extraction/arms_llm.csv").open(encoding="utf-8")))
    assert sum(r["record_id"] != "rec3" for r in rows) == 6  # two arms for each of three reports
    log = _log(proj)
    assert log["arm-level data extraction"]["n_records"] == 3
    assert log["risk-of-bias assessment (RoB 2)"]["n_records"] == 3  # rec3: not_assessable, no model call
    assert "n_failed" not in log["arm-level data extraction"]


def _screening_project(tmp_path: Path, steps: list[str]) -> Path:
    proj = tmp_path / "projects" / "p"
    _put(proj, "00_overview/ai_use_log.jsonl", "".join(
        json.dumps({"timestamp": "2026-01-02T00:00:00+00:00", "step": step, "backend": "cmd", "model": "m",
                    "n_records": 4}) + "\n" for step in steps))
    cols = ["Reviewer1_Decision", "Reviewer2_Decision", "Final_Decision"]
    _write_csv(proj / "03_screening/round-01/decisions.csv", cols, [
        dict(zip(cols, row)) for row in (("include", "include", "include"), ("exclude", "exclude", "exclude"),
                                         ("maybe", "include", "include"), ("exclude", "include", "exclude"))])
    return proj


def test_kappa_between_two_ai_reviewers_is_not_reported_as_agreement_with_a_human(tmp_path):
    """Both screening columns filled by ai_screen.py: "Agreement between the AI and human reviewers
    was measured (title/abstract (round-01) kappa 0.50)"."""
    disclosure = _load("ai_disclosure_r5b", AI_DISCLOSURE)
    both = _screening_project(tmp_path / "both", ["title/abstract screening, reviewer 1",
                                                  "title/abstract screening, reviewer 2"])
    md, methods = disclosure.build(both)
    assert "kappa 0.50" in methods
    assert "between the AI and human reviewers" not in methods
    assert "between the two AI reviewers (title/abstract (round-01) kappa 0.50)" in methods
    assert "not a comparison with a human reviewer" in methods
    assert "Both reviewer columns were filled by the AI at: Title/abstract (round-01)" in md

    one = _screening_project(tmp_path / "one", ["title/abstract screening, reviewer 2"])
    md, methods = disclosure.build(one)
    assert "Agreement between the AI and human reviewers was measured (title/abstract (round-01) kappa 0.50)" in methods
    assert "two AI reviewers" not in methods and "Both reviewer columns" not in md


def test_an_unreadable_ai_use_log_line_stops_the_disclosure(tmp_path):
    """A line that is not JSON was skipped: the run it recorded was left out of the disclosure."""
    disclosure = _load("ai_disclosure_r5c", AI_DISCLOSURE)
    proj = _screening_project(tmp_path, ["title/abstract screening, reviewer 2"])
    with (proj / "00_overview/ai_use_log.jsonl").open("a", encoding="utf-8") as handle:
        handle.write('{"timestamp": "2026-01-03T00:00:00+00:00", "step": "arm-level data extraction", "n_rec\n')
    with pytest.raises(SystemExit, match="line 2 is not a JSON object"):
        disclosure.build(proj)


# ------------------------------------------------------------------ 4. citations in included files

BUILD_INDEX = """---
title: "Fixture review"
bibliography: references.bib
---

## Methods

We followed PRISMA 2020 [@Page2021].

{{< include _generated/results_snippets.md >}}
"""
BUILD_BIB = """@article{Page2021,
  author = {Page, Matthew J.},
  title = {The PRISMA 2020 statement},
  journal = {BMJ},
  year = {2021},
  doi = {10.1136/bmj.n71}
}
"""


def test_citation_keys_follow_includes(tmp_path):
    citation_keys = _load("citation_keys_r5", REPO / "ma-manuscript-quarto/scripts/citation_keys.py")
    index = _put(tmp_path, "index.qmd", "Text [@a2020].\n\n{{< include parts/methods.qmd >}}\n\n```\n{{< include no.md >}}\n```\n")
    _put(tmp_path, "parts/methods.qmd", "More [@b2021].\n\n{{< include deep.md >}}\n")
    _put(tmp_path, "parts/deep.md", "Deep @c2022 and @fig-forest.\n\n{{< include methods.qmd >}}\n")
    files = [index, *citation_keys.included_files(index)]
    assert [p.name for p in files] == ["index.qmd", "methods.qmd", "deep.md"]
    keys = set().union(*(citation_keys.citation_keys(p.read_text(encoding="utf-8")) for p in files))
    assert keys == {"a2020", "b2021", "c2022"}
    _put(tmp_path, "broken.qmd", "{{< include missing.md >}}\n")
    with pytest.raises(SystemExit, match="missing.md, which does not exist"):
        citation_keys.included_files(tmp_path / "broken.qmd")


def test_build_checks_citations_in_the_generated_paragraphs(tmp_path):
    """A key cited only in _generated/results_snippets.md and absent from references.bib:
    "All cited keys found in references.bib", ALL CHECKS PASSED."""
    repo = tmp_path / "repo"
    repo.mkdir()
    for name in ("ma-manuscript-quarto", "ma-end-to-end", "ma-publication-quality", "tooling"):
        (repo / name).symlink_to(REPO / name, target_is_directory=True)
    project = repo / "projects/fixture"
    _put(project, "07_manuscript/index.qmd", BUILD_INDEX)
    _put(project, "07_manuscript/references.bib", BUILD_BIB)
    snippet = _put(project, "06_analysis/manuscript_snippets/robustness_main_results.md",
                   "The pooled RR was 0.80 [@Page2021].\n")
    # the length check is not under test (as in the round 4 build fixture): a range any text meets
    _put(project, "07_manuscript/01_introduction.qmd", "# Introduction\n\nA sentence of the introduction.\n")
    bench = _put(tmp_path, "length-benchmark.json", '{"label": "fixture", "papers": [], "summary": {"main_text": [0, 100000]}}')
    env = {**os.environ, "MA_PIPE_ROOT": str(repo), "LENGTH_BENCHMARK": str(bench)}
    script = repo / "ma-manuscript-quarto/scripts/build_manuscript.sh"

    def run():
        return subprocess.run(["bash", str(script), "--project", "fixture"], capture_output=True, text=True,
                              env=env, timeout=300)

    first = run()
    assert first.returncode == 0 and "ALL CHECKS PASSED" in first.stdout, first.stdout + first.stderr

    snippet.write_text("The pooled RR was 0.80; heterogeneity as I2 [@Higgins2003; @Page2021].\n", encoding="utf-8")
    second = run()
    assert second.returncode != 0, second.stdout
    assert "MISSING from references.bib" in second.stdout and "@Higgins2003" in second.stdout
    assert "ALL CHECKS PASSED" not in second.stdout
