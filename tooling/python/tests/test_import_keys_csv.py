"""Tests for import_keys_csv.py and the key-upload guard: keys reach .env, and are never printed."""

from __future__ import annotations

import importlib.util
import io
import stat
import zipfile
from pathlib import Path

import pytest

import import_keys_csv as ik

REPO = Path(__file__).resolve().parents[3]
SECRET = "sk-THIS-IS-A-SECRET-1234567890"
SECRET2 = "elsevier-SECRET-abcdef"


def _guard():
    spec = importlib.util.spec_from_file_location("guard_key_sheet", REPO / "tooling/hooks/guard_key_sheet.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sheet(rows: list[tuple[str, str]]) -> str:
    return "key_name,value,section,where_to_get\n" + "".join(f"{k},{v},,\n" for k, v in rows)


# --------------------------------------------------------------------------- template


def test_committed_template_matches_env_example():
    assert ik.TEMPLATE_PATH.read_text(encoding="utf-8") == ik.template_text()


def test_template_holds_no_values_except_defaults():
    for spec in ik.read_specs():
        assert spec.default in ("", "user"), spec.name


def test_key_prompt_is_identical_in_every_doc():
    for rel in ("README.md", "ma-search-bibliography/references/api-setup.md", ".claude/skills/api-keys/SKILL.md"):
        assert ik.KEY_PROMPT in (REPO / rel).read_text(encoding="utf-8"), rel


def test_agents_md_has_top_rule_and_template_link():
    agents = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    assert "TOP RULE: API-key upload" in agents and "metapipe_api_keys.zip" in agents
    assert "](tooling/setup/metapipe_api_keys.csv)" in (REPO / "README.md").read_text(encoding="utf-8")


# --------------------------------------------------------------------------- parsing


def test_classify_flags_without_echoing():
    rows = ik.parse_rows(_sheet([
        ("PUBMED_API_KEY", SECRET),
        ("SCOPUS_API_KEY", "your_key_here"),
        (SECRET2, "EMBASE_API_KEY"),  # swapped columns
        ("lower-case junk", "x"),
        ("NOT_IN_EXAMPLE", "x"),
        ("PUBMED_API_KEY", "again"),
    ]))
    res = ik.classify(rows, {s.name for s in ik.read_specs()}, allow_extra=False)
    by = [(r.label, r.status) for r in res]
    assert by[0] == ("PUBMED_API_KEY", "ok")
    assert by[1] == ("SCOPUS_API_KEY", "empty")
    assert by[2][0] == "(hidden)" and "swapped" in by[2][1]
    assert by[3][0] == "(hidden)"
    assert by[4][0] == "NOT_IN_EXAMPLE" and "unknown" in by[4][1]
    assert "duplicate" in by[5][1]
    assert all(SECRET2 not in r.label for r in res)


def test_semicolon_csv_and_bom_and_quotes():
    text = "﻿key_name;value\nPUBMED_API_KEY;\"  " + SECRET + "  \"\n"
    res = ik.classify(ik.parse_rows(text), {"PUBMED_API_KEY"}, False)
    assert res[0].value == SECRET


def test_merge_keeps_op_refs_and_comments():
    env = "# comment\nPUBMED_API_KEY=op://vault/item/field\nSCOPUS_API_KEY=\n"
    out, outcome = ik.merge_env(env, {"PUBMED_API_KEY": SECRET, "SCOPUS_API_KEY": SECRET2, "ZOTERO_API_KEY": "z"}, False)
    assert "PUBMED_API_KEY=op://vault/item/field" in out and "# comment" in out
    assert f"SCOPUS_API_KEY={SECRET2}" in out and "ZOTERO_API_KEY=z" in out
    assert outcome["PUBMED_API_KEY"].startswith("kept")
    out2, _ = ik.merge_env(env, {"PUBMED_API_KEY": SECRET}, True)
    assert f"PUBMED_API_KEY={SECRET}" in out2


# --------------------------------------------------------------------------- end to end


@pytest.mark.parametrize("as_zip", [False, True])
def test_import_writes_env_deletes_upload_and_never_prints(tmp_path, capsys, as_zip):
    text = _sheet([("PUBMED_API_KEY", SECRET), ("SCOPUS_API_KEY", SECRET2)])
    if as_zip:
        up = tmp_path / "metapipe_api_keys (1).zip"
        with zipfile.ZipFile(up, "w") as zf:
            zf.writestr("metapipe_api_keys.csv", text)
            zf.writestr("__MACOSX/._metapipe_api_keys.csv", "junk")
    else:
        up = tmp_path / "metapipe_api_keys.csv"
        up.write_text(text)
    env = tmp_path / ".env"

    assert ik.main(["import", str(up), "--env", str(env)]) == 0
    out = capsys.readouterr().out
    assert SECRET not in out and SECRET2 not in out and SECRET[-4:] not in out
    assert f"PUBMED_API_KEY={SECRET}" in env.read_text()
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    assert not up.exists()

    assert ik.main(["status", "--env", str(env)]) == 0
    out = capsys.readouterr().out
    assert "PUBMED_API_KEY" in out and SECRET not in out


def test_dry_run_changes_nothing(tmp_path, capsys):
    up = tmp_path / "metapipe_api_keys.csv"
    up.write_text(_sheet([("PUBMED_API_KEY", SECRET)]))
    env = tmp_path / ".env"
    assert ik.main(["import", str(up), "--env", str(env), "--dry-run"]) == 0
    assert up.exists() and not env.exists()
    assert SECRET not in capsys.readouterr().out


def test_bad_zip_errors_without_content(tmp_path, capsys):
    up = tmp_path / "metapipe_api_keys.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("a.csv", SECRET)
        zf.writestr("b.csv", SECRET)
    up.write_bytes(buf.getvalue())
    assert ik.main(["import", str(up), "--env", str(tmp_path / ".env")]) == 1
    assert SECRET not in capsys.readouterr().out


def test_find_matches_only_the_fixed_name(tmp_path, monkeypatch):
    (tmp_path / "metapipe_api_keys (2).zip").write_bytes(b"x")
    (tmp_path / "other_keys.csv").write_text("x")
    monkeypatch.setattr(ik, "search_roots", lambda: [(tmp_path, 2)])
    assert [p.name for p in ik.find_candidates()] == ["metapipe_api_keys (2).zip"]


# --------------------------------------------------------------------------- guard hook


@pytest.mark.parametrize("payload,allowed", [
    ({"tool_name": "Read", "tool_input": {"file_path": "/tmp/metapipe_api_keys.csv"}}, False),
    ({"tool_name": "Grep", "tool_input": {"pattern": "K", "path": "/x/METAPIPE_API_KEYS.CSV"}}, False),
    ({"tool_name": "Bash", "tool_input": {"command": 'unzip -p "/u/metapipe_api_keys (1).zip"'}}, False),
    ({"tool_name": "Bash", "tool_input": {"command": "cp /u/metapipe_api_keys.zip /tmp/x.zip"}}, False),
    ({"tool_name": "Bash", "tool_input": {
        "command": "uv run tooling/python/import_keys_csv.py import /u/metapipe_api_keys.zip; cat /u/metapipe_api_keys.zip"}}, False),
    ({"tool_name": "Bash", "tool_input": {
        "command": 'uv run tooling/python/import_keys_csv.py import "/u/metapipe_api_keys (1).zip"',
        "description": "a; b"}}, True),
    ({"tool_name": "Bash", "tool_input": {"command": "uv run tooling/python/import_keys_csv.py import"}}, True),
    ({"tool_name": "Bash", "tool_input": {"command": "git add tooling/setup/metapipe_api_keys.csv"}}, True),
    ({"tool_name": "Read", "tool_input": {"file_path": "/repo/README.md"}}, True),
])
def test_guard_decisions(payload, allowed):
    assert _guard().decide(payload) is allowed


# --------------------------------------------------------------------------- proxy-injected platform secrets


def test_proxy_marks_header_keys_and_status_reports_them(tmp_path, capsys, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# keep me\nSCOPUS_API_KEY=\nZOTERO_API_KEY=op://vault/zotero/key\n", encoding="utf-8")
    assert ik.main(["proxy", "SCOPUS_API_KEY", "ZOTERO_API_KEY", "--env", str(env)]) == 0
    text = env.read_text(encoding="utf-8")
    assert "# keep me" in text
    assert f"SCOPUS_API_KEY={ik.PROXY_PLACEHOLDER}" in text
    assert "ZOTERO_API_KEY=op://vault/zotero/key" in text  # 1Password reference kept without --force
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    monkeypatch.delenv("SCOPUS_API_KEY", raising=False)
    states = ik.key_states(env, ["SCOPUS_API_KEY"])
    assert states["SCOPUS_API_KEY"] == "proxy-injected (platform secret)"


def test_proxy_refuses_url_keys(tmp_path, capsys):
    env = tmp_path / ".env"
    assert ik.main(["proxy", "PUBMED_API_KEY", "--env", str(env)]) == 1
    assert "URL parameter" in capsys.readouterr().out
    assert not env.exists()


def test_proxy_list_names_host_and_header(capsys):
    assert ik.main(["proxy", "--list"]) == 0
    out = capsys.readouterr().out
    assert "api.elsevier.com" in out and "X-ELS-APIKey" in out and "PUBMED_API_KEY" in out
