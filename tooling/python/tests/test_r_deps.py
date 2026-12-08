"""tooling/setup/r_deps.R: manifest parsing, --check exit codes, never installs in --check mode.

Skipped when R is not installed. Uses throwaway manifests, so nothing is installed.
"""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
TOOL = REPO / "tooling" / "setup" / "r_deps.R"
pytestmark = pytest.mark.skipif(shutil.which("Rscript") is None, reason="R not installed")


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["Rscript", str(TOOL), *args], capture_output=True, text=True, timeout=120)


def manifest(tmp_path: Path, body: str) -> str:
    p = tmp_path / "pk.txt"
    p.write_text(body)
    return str(p)


def test_repo_manifest_parses_and_lists_every_group():
    r = run("--check")
    out = r.stdout + r.stderr
    assert "Error" not in out, out
    for g in ("core", "manuscript"):
        assert g in out


def test_check_passes_when_required_present(tmp_path):
    # base packages are always installed
    m = manifest(tmp_path, "# comment\nbasic required stats utils   # trailing comment\n")
    r = run("--check", "--manifest", m)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "basic       2/2 installed" in r.stdout


def test_missing_required_fails_missing_optional_does_not(tmp_path):
    m = manifest(tmp_path, "a required stats\na optional zzNotAPackage1\n")
    r = run("--check", "--manifest", m)
    assert r.returncode == 0 and "zzNotAPackage1 (optional)" in r.stdout
    m = manifest(tmp_path, "a required stats zzNotAPackage2\nb github owner/repo=zzNotAPackage3\n")
    r = run("--check", "--manifest", m)
    assert r.returncode == 1 and "zzNotAPackage2" in r.stdout


def test_groups_filter_and_unknown_group(tmp_path):
    m = manifest(tmp_path, "a required stats\nb required zzNotAPackage4\n")
    assert run("--check", "--manifest", m, "--groups", "a").returncode == 0
    assert run("--check", "--manifest", m, "--groups", "b").returncode == 1
    r = run("--check", "--manifest", m, "--groups", "nope")
    assert r.returncode != 0 and "unknown group" in r.stderr


def test_bad_kind_is_rejected(tmp_path):
    r = run("--check", "--manifest", manifest(tmp_path, "a mandatory stats\n"))
    assert r.returncode != 0 and "unknown kind" in r.stderr


def test_check_is_fast_and_never_installs(tmp_path):
    m = manifest(tmp_path, "a required stats zzNotAPackage5\n")
    t = time.perf_counter()
    r = run("--check", "--manifest", m)
    assert time.perf_counter() - t < 10  # no repository access, no package loading
    assert "Repository:" not in r.stdout  # the install path was never entered
