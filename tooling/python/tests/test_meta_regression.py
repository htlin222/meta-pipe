"""Meta-regression scripts recover known slopes and report every planned covariate."""

from __future__ import annotations

import csv
import math
import os
from pathlib import Path
import shutil
import subprocess

import pytest

REPO = Path(__file__).resolve().parents[3]
PAIRWISE = REPO / "ma-meta-analysis/assets/r/12_meta_regression.R"
NETWORK = REPO / "ma-network-meta-analysis/assets/r/nma_12_meta_regression.R"
RSCRIPT = shutil.which("Rscript")


def need(*pkgs: str) -> None:
    code = "q(status = !all(sapply(c(%s), requireNamespace, quietly = TRUE)))" % ",".join(f"'{p}'" for p in pkgs)
    if not RSCRIPT or subprocess.run([RSCRIPT, "-e", code], capture_output=True).returncode:
        pytest.skip(f"R packages {pkgs} not available")


def write(path: Path, rows: list[dict]) -> Path:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    return path


def fit(script: Path, data: Path, cwd: Path, rc: int = 0, **env) -> dict[str, dict]:
    r = subprocess.run([RSCRIPT, str(script), str(data), "t"], cwd=cwd, capture_output=True, text=True, timeout=300,
                       env={**os.environ, **env})
    assert r.returncode == rc, r.stderr[-2000:]
    with (cwd / "tables/meta_regression_t.csv").open() as f:
        return {row["covariate"]: row for row in csv.DictReader(f)}


def test_shared_covariate_code_is_identical():
    def block(p: Path) -> str:
        t = p.read_text()
        t = t[t.index("planned_covariates <- function"):t.index("covs <- planned_covariates()")]
        return t
    assert block(PAIRWISE) == block(NETWORK)


def test_no_script_uses_the_missing_formula_interface():
    for p in REPO.glob("ma-*/assets/r/*.R"):
        assert "netmetareg(" not in p.read_text(), p.name


def test_pairwise_slope_and_statuses(tmp_path):
    need("metafor", "yaml")
    # log RR = 0.1 - 0.02 * x, plus small alternating noise
    rows = [{"study": f"S{i}", "yi": 0.1 - 0.02 * i * 5 + 0.03 * (-1) ** i, "sei": 0.1, "x": i * 5, "same": 1,
             "sparse": i if i < 5 else "", "word": "ab"[i % 2]} for i in range(12)]
    (tmp_path / "pico.yaml").write_text("""analysis_plan:
  meta_regression:
    covariates:
      - {name: x, type: continuous, per: 10, rationale: r}
      - {name: same, type: continuous, rationale: r}
      - {name: sparse, type: continuous, rationale: r}
      - {name: word, type: categorical, rationale: r}
      - {name: absent, type: continuous, rationale: r}
""")
    out = fit(PAIRWISE, write(tmp_path / "d.csv", rows), tmp_path, MR_PROTOCOL=str(tmp_path / "pico.yaml"), MR_PERM="50")
    assert {k: v["status"] for k, v in out.items()} == {
        "x": "fitted", "same": "no_variation", "sparse": "too_few_studies", "word": "fitted", "absent": "missing_column"}
    assert float(out["x"]["estimate"]) == pytest.approx(math.exp(-0.2), abs=0.02)
    assert (tmp_path / "figures/meta_regression_t_x.png").stat().st_size > 5000
    text = (tmp_path / "manuscript_snippets/meta_regression_t_results.md").read_text()
    assert "absent was planned but not possible" in text and "NA" not in text


def test_network_slope_and_statuses(tmp_path):
    need("gemtc", "rjags", "ggplot2", "yaml")
    # versus "Std care", both drugs' log OR rises by 0.5 per 10 units of x
    def events(logit: float, n: int = 2000) -> int:
        return round(n / (1 + math.exp(-logit)))
    rows = []
    for i in range(12):
        x, drug, base = i * 5, ["Drug A", "Drug-B"][i % 2], -1 + 0.05 * (i % 3)
        for t, eff in (("Std care", 0.0), (drug, [0.2, -0.3][i % 2] + 0.05 * x)):
            rows.append({"study": f"Trial {i}", "treatment": t, "event": events(base + eff), "n": 2000,
                         "x": x, "same": 1, "site": "yes" if i % 3 else "no"})
    # exit 1 after writing everything: the covariate "absent" was planned and not analysed
    out = fit(NETWORK, write(tmp_path / "d.csv", rows), tmp_path, rc=1, NMA_REF_TREAT="Std care", MR_ITER="5000",
              MR_COVARIATES="x:continuous:10;same;site:categorical;absent")
    # "site" explains nothing in these data (the effect follows x) and its coefficient does not mix:
    # effective sample size 97 after the longer rerun. It used to be reported as fitted.
    assert {k: v["status"] for k, v in out.items()} == {
        "x": "fitted", "same": "no_variation", "site": "failed", "absent": "missing_column"}
    assert "effective sample size" in out["site"]["reason"]
    assert float(out["x"]["estimate"]) == pytest.approx(math.exp(0.5), rel=0.06)
    assert out["x"]["k_informative"] == "12"
    assert float(out["x"]["sd_residual"]) < float(out["x"]["sd_unadjusted"])
    # effects at x = 0 are the simulated intercepts, on the covariate's own scale
    with (tmp_path / "tables/meta_regression_t_effects.csv").open() as f:
        at0 = {r["treatment"]: float(r["estimate"]) for r in csv.DictReader(f) if r["covariate"] == "x" and float(r["value"]) == 0}
    assert at0["Drug A"] == pytest.approx(math.exp(0.2), rel=0.12)
    assert at0["Drug-B"] == pytest.approx(math.exp(-0.3), rel=0.12)


def test_protocol_with_non_ascii_text_loads_in_the_c_locale(tmp_path):
    need("metafor", "yaml")
    rows = [{"study": f"S{i}", "yi": 0.1, "sei": 0.1, "x": i} for i in range(3)]
    (tmp_path / "pico.yaml").write_text(
        'title: "Grade ≥3 events — 計畫書"\nanalysis_plan:\n  meta_regression:\n    covariates:\n'
        "      - {name: x, type: continuous, rationale: r}\n", encoding="utf-8")
    out = fit(PAIRWISE, write(tmp_path / "d.csv", rows), tmp_path, MR_PROTOCOL=str(tmp_path / "pico.yaml"), LC_ALL="C")
    assert out["x"]["status"] == "too_few_studies"
