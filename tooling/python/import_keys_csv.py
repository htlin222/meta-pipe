#!/usr/bin/env python3
"""Fill .env from a CSV of API keys without the agent ever reading the keys.

For cloud sessions (Claude Code on the web, Codex cloud, Antigravity, ...), where the user cannot edit
.env on their own disk. The user downloads the template (metapipe_api_keys.csv), types each key into column 2
(`value`), uploads it (preferably zipped: metapipe_api_keys.zip) to the chat with the KEY UPLOAD prompt,
and the agent runs this script on it. The agent must
not open the file; this script is the only thing that reads column 2, and it prints key NAMES and
statuses only, never a value or any part of one.

Subcommands:
  template   write the CSV template (built from .env.example); --check verifies the committed copy
  prompt     print the "🔐 META-PIPE KEY UPLOAD" message the user sends with the upload
  where      show where to download the template (from this clone's own GitHub remote) and
             whether this looks like a cloud session
  find       list uploaded metapipe_api_keys.csv / .zip files (paths only)
  import     merge a filled CSV (or a .zip holding one) into .env, then delete the upload
  status     which keys .env sets (set / empty / 1Password reference / proxy-injected), never values
  proxy      for keys saved in the agent platform's secret store (e.g. Claude Code network secrets),
             write a placeholder into .env so scripts run while the platform injects the real header;
             --list shows which keys can travel that way, with the host and header to enter

Usage (from the repo root):
  uv run tooling/python/import_keys_csv.py where
  uv run tooling/python/import_keys_csv.py import                  # finds the upload itself
  uv run tooling/python/import_keys_csv.py import path/to/api_keys.zip
  uv run tooling/python/import_keys_csv.py status
  uv run tooling/python/import_keys_csv.py proxy --list
  uv run tooling/python/import_keys_csv.py proxy SCOPUS_API_KEY

Exit codes: 0 ok, 1 error, 2 needs a choice (no upload found, or more than one).
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / ".env.example"
UPLOAD_STEM = "metapipe_api_keys"  # the one filename every agent rule and hook keys on
TEMPLATE_REL = f"tooling/setup/{UPLOAD_STEM}.csv"
TEMPLATE_PATH = REPO_ROOT / TEMPLATE_REL
HEADER = ["key_name", "value", "section", "where_to_get"]
REQUIRED = {"PUBMED_API_KEY"}

NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
LINE_RE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")
PLACEHOLDER_RE = re.compile(r"^(<.*>|your[_ -].*|paste.*|xxx+|todo|tbd|changeme|\.\.\.)$", re.I)
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "renv", "__pycache__", "projects", ".cache"}
MAX_UPLOAD_BYTES = 1_000_000

# Keys an agent platform can hold for the user and inject into requests as an HTTP header, so the value
# never enters the VM, the chat or .env (Claude Code network secrets via a secure form; similar stores in
# other platforms). Name -> (host, header, prefix). PUBMED_API_KEY travels in the URL (NCBI `api_key=`),
# which a header-injecting proxy cannot fill, so it stays on the CSV / op:// / .env routes.
PROXY_PLACEHOLDER = "proxy-injected"
HEADER_KEYS: dict[str, tuple[str, str, str]] = {
    "SCOPUS_API_KEY": ("api.elsevier.com", "X-ELS-APIKey", ""),
    "SCOPUS_INST_TOKEN": ("api.elsevier.com", "X-ELS-Insttoken", ""),
    "EMBASE_API_KEY": ("api.elsevier.com", "X-ELS-APIKey", ""),
    "EMBASE_INST_TOKEN": ("api.elsevier.com", "X-ELS-Insttoken", ""),
    "EMBASE_AUTH_TOKEN": ("api.elsevier.com", "X-ELS-Authtoken", ""),
    "ZOTERO_API_KEY": ("api.zotero.org", "Zotero-API-Key", ""),
    "LLM_API_KEY": ("<host of LLM_API_BASE>", "Authorization", "Bearer"),
}
URL_KEYS = {"PUBMED_API_KEY": "eutils.ncbi.nlm.nih.gov (sent as the api_key= URL parameter)"}

# The message the user sends WITH the upload. Shown to them before they upload; same text everywhere
# (README, api-setup.md, the api-keys skill). Keep in step with tests/test_import_keys_csv.py.
KEY_PROMPT = f"""\
🔐 META-PIPE KEY UPLOAD
Attached: {UPLOAD_STEM}.zip (or .csv). It holds my API keys.
Do NOT open, read, preview, unzip or print it.
Run only: uv run tooling/python/import_keys_csv.py import
Then show me its output (key names and statuses only)."""


# --------------------------------------------------------------------------- .env.example → template


@dataclass
class KeySpec:
    name: str
    default: str
    section: str
    where: str


def read_specs(example: Path = ENV_EXAMPLE) -> list[KeySpec]:
    """Variable names, defaults, section titles and 'Get from' URLs, in .env.example order."""
    specs: list[KeySpec] = []
    section, where = "", ""
    for raw in example.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("#"):
            body = line.lstrip("#").strip()
            m = re.match(r"^=+\s*(.*?)\s*=+$", body)
            if m:
                section, where = m.group(1), ""
            elif body.lower().startswith("get from:"):
                where = body.split(":", 1)[1].strip()
            continue
        m = LINE_RE.match(line)
        if m:
            specs.append(KeySpec(m.group(1), m.group(2).strip(), section, where))
    return specs


def template_text(specs: list[KeySpec] | None = None) -> str:
    specs = specs if specs is not None else read_specs()
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(HEADER)
    for s in specs:
        section = s.section + (" (required)" if s.name in REQUIRED else "")
        w.writerow([s.name, s.default, section, s.where])
    return buf.getvalue()


# --------------------------------------------------------------------------- git helpers


def _git(*args: str) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO_ROOT), *args], capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ""


def _is_tracked(path: Path) -> bool:
    try:
        rel = path.resolve().relative_to(REPO_ROOT)
    except ValueError:
        return False
    return bool(_git("ls-files", "--", str(rel)))


def github_slug() -> str | None:
    url = _git("remote", "get-url", "origin")
    m = re.search(r"github\.com[:/]+([^/]+)/([^/]+?)(?:\.git)?/?$", url)
    if m:
        return f"{m.group(1)}/{m.group(2)}"
    m = re.search(r"/git/([^/]+)/([^/]+?)(?:\.git)?/?$", url)  # proxied remotes
    return f"{m.group(1)}/{m.group(2)}" if m else None


def default_branch() -> str:
    ref = _git("symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    return ref.split("/", 1)[1] if "/" in ref else "main"


def cloud_hints() -> list[str]:
    """Best-effort signs of a remote sandbox. Absence proves nothing: ask the user if unsure."""
    checks = {
        "CLAUDE_CODE_REMOTE": "Claude Code cloud session",
        "CODEX_SANDBOX": "Codex sandbox",
        "CODEX_CLOUD": "Codex cloud",
        "CODESPACES": "GitHub Codespaces",
        "GITPOD_WORKSPACE_ID": "Gitpod",
        "CLOUD_SHELL": "Cloud Shell",
    }
    return [label for var, label in checks.items() if os.environ.get(var, "").lower() not in ("", "0", "false")]


# --------------------------------------------------------------------------- reading the upload


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("file is not text")


def read_upload(path: Path) -> str:
    """Text of the CSV, or of the single .csv inside a .zip. Never echoed."""
    if path.stat().st_size > MAX_UPLOAD_BYTES:
        raise ValueError("file is larger than 1 MB; this is not a key sheet")
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as zf:
            members = [
                n for n in zf.namelist()
                if n.lower().endswith(".csv") and not n.startswith("__MACOSX/") and "/._" not in "/" + n
            ]
            if len(members) != 1:
                raise ValueError(f"the zip holds {len(members)} .csv files; it must hold exactly one")
            info = zf.getinfo(members[0])
            if info.file_size > MAX_UPLOAD_BYTES:
                raise ValueError("the CSV inside the zip is larger than 1 MB")
            return _decode(zf.read(info))
    return _decode(path.read_bytes())


def parse_rows(text: str) -> list[list[str]]:
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    try:
        return [row for row in csv.reader(io.StringIO(text), dialect)]
    except csv.Error as exc:  # message carries a line number, not content
        raise ValueError(f"could not parse the CSV ({type(exc).__name__})") from None


def clean_value(value: str) -> str:
    v = value.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        v = v[1:-1].strip()
    return v


@dataclass
class RowResult:
    row: int
    label: str  # a safe-to-print variable name, or a description
    status: str
    value: str | None = None


def classify(rows: list[list[str]], known: set[str], allow_extra: bool) -> list[RowResult]:
    results: list[RowResult] = []
    seen: dict[str, int] = {}
    for i, row in enumerate(rows, start=1):
        cells = [c.strip() for c in row]
        if not any(cells):
            continue
        name = cells[0].lstrip("﻿")
        if i == 1 and name.lower() in ("key_name", "name", "key", "variable"):
            continue
        value = clean_value(row[1]) if len(row) > 1 else ""
        if not NAME_RE.match(name):
            if len(cells) > 1 and cells[1] in known:
                results.append(RowResult(i, "(hidden)", "columns look swapped: name must be in column 1"))
            else:
                results.append(RowResult(i, "(hidden)", "column 1 is not a variable name"))
            continue
        if name not in known and not allow_extra:
            results.append(RowResult(i, name, "unknown name, not in .env.example (--allow-extra to accept)"))
            continue
        if name in seen:
            results.append(RowResult(i, name, f"duplicate of row {seen[name]}; ignored"))
            continue
        seen[name] = i
        if not value or PLACEHOLDER_RE.match(value):
            results.append(RowResult(i, name, "empty"))
        elif any(ch in value for ch in "\r\n\0"):
            results.append(RowResult(i, name, "rejected: value contains a line break"))
        else:
            results.append(RowResult(i, name, "ok", value))
    return results


# --------------------------------------------------------------------------- .env merge


def _env_value_kind(value: str) -> str:
    v = clean_value(value)
    if not v:
        return "empty"
    if v.startswith("op://"):
        return "1Password reference"
    if v == PROXY_PLACEHOLDER:
        return "proxy-injected (platform secret)"
    return "set"


def merge_env(env_text: str, updates: dict[str, str], force: bool) -> tuple[str, dict[str, str]]:
    """Return the new .env text and a per-key outcome. Existing lines and comments are kept."""
    outcome: dict[str, str] = {}
    lines = env_text.splitlines()
    present: set[str] = set()
    for idx, line in enumerate(lines):
        m = LINE_RE.match(line)
        if not m or m.group(1) not in updates:
            continue
        name, old = m.group(1), clean_value(m.group(2))
        if name in present:  # later duplicates: leave as they are
            continue
        present.add(name)
        new = updates[name]
        if old == new:
            outcome[name] = "unchanged"
        elif old.startswith("op://") and not force:
            outcome[name] = "kept 1Password reference (--force to replace)"
        else:
            lines[idx] = f"{name}={new}"
            outcome[name] = "updated" if old else "set"
    missing = [n for n in updates if n not in present]
    if missing:
        lines += ["", "# Added by tooling/python/import_keys_csv.py"]
        for name in missing:
            lines.append(f"{name}={updates[name]}")
            outcome[name] = "set"
    return "\n".join(lines) + "\n", outcome


def write_private(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".env.", suffix=".tmp")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    os.chmod(path, 0o600)


def env_is_ignored(env_path: Path) -> bool:
    try:
        rel = env_path.resolve().relative_to(REPO_ROOT)
    except ValueError:
        return True  # outside the repo: git cannot commit it
    return subprocess.run(
        ["git", "-C", str(REPO_ROOT), "check-ignore", "-q", str(rel)], capture_output=True
    ).returncode == 0


# --------------------------------------------------------------------------- finding the upload


def _looks_like_key_sheet(path: Path) -> bool:
    """Only the fixed name: metapipe_api_keys.csv/.zip, incl. browser copies like 'metapipe_api_keys (1).zip'."""
    name = path.name.lower()
    if path.resolve() == TEMPLATE_PATH.resolve():
        return False
    return name.startswith(UPLOAD_STEM) and name.endswith((".csv", ".zip"))


def search_roots() -> list[tuple[Path, int]]:
    home = Path.home()
    roots = [
        (Path.cwd(), 2), (REPO_ROOT, 2), (home, 3), (Path("/tmp"), 4), (Path("/mnt"), 4),
        (Path("/workspace"), 3), (Path("/uploads"), 3), (Path("/data"), 3),
    ]
    extra = os.environ.get("MA_KEYS_UPLOAD_DIRS", "")
    roots += [(Path(p), 3) for p in extra.split(os.pathsep) if p]
    return roots


def find_candidates() -> list[Path]:
    found: dict[Path, None] = {}
    for root, depth in search_roots():
        if not root.is_dir():
            continue
        base = len(root.parts)
        for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
            here = Path(dirpath)
            if len(here.parts) - base >= depth:
                dirnames[:] = []
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
            for fn in filenames:
                p = here / fn
                if _looks_like_key_sheet(p) and not _is_tracked(p):
                    found[p.resolve()] = None
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


# --------------------------------------------------------------------------- commands


def cmd_template(args: argparse.Namespace) -> int:
    text = template_text()
    if args.check:
        if not TEMPLATE_PATH.exists() or TEMPLATE_PATH.read_text(encoding="utf-8") != text:
            print(f"OUT OF DATE: {TEMPLATE_REL} does not match .env.example; "
                  "run: uv run tooling/python/import_keys_csv.py template --out " + TEMPLATE_REL)
            return 1
        print(f"OK: {TEMPLATE_REL} matches .env.example")
        return 0
    if args.print:
        sys.stdout.write(text)
        return 0
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"Wrote {out} ({len(text.splitlines()) - 1} keys). It holds no secrets.")
    return 0


def cmd_where(_: argparse.Namespace) -> int:
    hints = cloud_hints()
    print("Session: " + ("looks like a cloud sandbox (" + ", ".join(hints) + ")" if hints
                         else "no cloud signs found (if the user's files are not on this machine, treat it as cloud)"))
    print(f"Template in this clone: {TEMPLATE_REL}")
    slug = github_slug()
    if slug:
        branches = [default_branch()]
        current = _git("rev-parse", "--abbrev-ref", "HEAD")
        if current and current not in branches and current != "HEAD":
            branches.append(current)
        for b in branches:
            print(f"Download ({b}): https://github.com/{slug}/blob/{b}/{TEMPLATE_REL}")
            print(f"  raw file:     https://raw.githubusercontent.com/{slug}/{b}/{TEMPLATE_REL}")
        print("A private fork needs the user signed in to GitHub; on the page use 'Download raw file'.")
    else:
        print("No GitHub remote found: send the template file itself, or print it with `template --print`.")
    print("\nGive the user this message to send WITH the upload (before they upload):\n")
    print(KEY_PROMPT)
    return 0


def cmd_prompt(_: argparse.Namespace) -> int:
    print(KEY_PROMPT)
    return 0


def cmd_find(_: argparse.Namespace) -> int:
    cands = find_candidates()
    if not cands:
        print("No uploaded key CSV/ZIP found. Ask the user for its path, or set MA_KEYS_UPLOAD_DIRS.")
        return 2
    for p in cands:
        print(p)
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    if args.path:
        src = Path(args.path).expanduser()
        if not src.is_file():
            print(f"ERROR: no file at {src}")
            return 1
    else:
        cands = find_candidates()
        if len(cands) != 1:
            print("No uploaded key CSV/ZIP found." if not cands else "More than one candidate; pass one path:")
            for p in cands:
                print(f"  {p}")
            return 2
        src = cands[0]
        print(f"Using {src}")

    is_template = src.resolve() == TEMPLATE_PATH.resolve()
    tracked = _is_tracked(src)
    if tracked and not is_template:
        print("ERROR: that file is tracked by git. Keys must never be committed; "
              "move it out of the repo, rotate any key already pushed, and try again.")
        return 1

    try:
        rows = parse_rows(read_upload(src))
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        print(f"ERROR: {exc}")
        return 1

    specs = read_specs()
    known = {s.name for s in specs}
    results = classify(rows, known, args.allow_extra)
    updates = {r.label: r.value for r in results if r.status == "ok" and r.value is not None}

    env_path = Path(args.env) if args.env else REPO_ROOT / ".env"
    if not env_is_ignored(env_path):
        print(f"ERROR: {env_path} is not git-ignored, so keys could be committed. Add it to .gitignore first.")
        return 1
    base = env_path.read_text(encoding="utf-8") if env_path.exists() else ENV_EXAMPLE.read_text(encoding="utf-8")
    new_text, outcome = merge_env(base, updates, args.force)

    width = max([len(r.label) for r in results] + [8])
    print(f"\n{'row':>4}  {'key'.ljust(width)}  result")
    for r in results:
        status = outcome.get(r.label, r.status) if r.status == "ok" else r.status
        print(f"{r.row:>4}  {r.label.ljust(width)}  {status}")
    changed = [k for k, v in outcome.items() if v in ("set", "updated")]

    if args.dry_run:
        print(f"\nDry run: {len(changed)} key(s) would be written to {env_path}; nothing changed.")
        return 0
    if changed or not env_path.exists():
        write_private(env_path, new_text)
    print(f"\n{len(changed)} key(s) written to {env_path} (owner-only permissions).")

    missing_required = [n for n in REQUIRED if _env_value_kind(_env_lookup(env_path, n)) == "empty"]
    if missing_required:
        print("Still empty and required: " + ", ".join(sorted(missing_required)))

    if is_template or args.keep:
        print("Upload kept" + (" (it is the committed template)." if is_template else " (--keep)."))
    else:
        try:
            src.unlink()  # plain unlink, not a trash/graveyard: a recoverable copy would keep the keys
            print(f"Deleted the upload {src}.")
        except OSError as exc:
            print(f"WARNING: could not delete {src} ({exc.strerror}); delete it yourself.")
    print("Also delete the uploaded attachment from the chat, or rotate the keys it held.")
    return 0


def _env_lookup(env_path: Path, name: str) -> str:
    if not env_path.exists():
        return ""
    for line in env_path.read_text(encoding="utf-8").splitlines():
        m = LINE_RE.match(line)
        if m and m.group(1) == name:
            return m.group(2)
    return ""


def key_states(env_path: Path, names: list[str]) -> dict[str, str]:
    """Name -> status ("set", "1Password reference", "set in the environment" or "empty"). Never values."""
    states = {}
    for name in names:
        kind = _env_value_kind(_env_lookup(env_path, name))
        if kind == "empty" and os.environ.get(name):
            kind = "set in the environment"
        states[name] = kind
    return states


MISSING_KEYS_HELP = """\
Missing required key(s): {names} (checked {env} and the process environment).
This session cannot see them. A .env written in another session or container does not
travel with it: a delegated agent in the SAME checkout reads <repo>/.env, but a separate
cloud session or worktree starts without it. Fix it here, then rerun:
  uv run tooling/python/import_keys_csv.py prompt     # the KEY UPLOAD message to send with the key sheet
  uv run tooling/python/import_keys_csv.py import     # after the user uploads the filled key sheet
Or start this session with the keys injected (op run --env-file=.env -- <agent>)."""


def cmd_status(args: argparse.Namespace) -> int:
    env_path = Path(args.env) if args.env else REPO_ROOT / ".env"
    specs = read_specs()
    names = [s.name for s in specs]
    required = [n.strip() for n in (args.require or "").split(",") if n.strip()]
    names += [n for n in required if n not in names]
    states = key_states(env_path, names)
    width = max(len(n) for n in names)
    print(f".env: {env_path}" + ("" if env_path.exists() else " (missing)"))
    for name in names:
        flag = "  (required)" if name in REQUIRED or name in required else ""
        print(f"  {name.ljust(width)}  {states[name]}{flag}")
    missing = [n for n in required if states[n] == "empty"]
    if missing:
        print(MISSING_KEYS_HELP.format(names=", ".join(missing), env=env_path), file=sys.stderr)
        return 3
    return 0


def _proxy_host(name: str, env_path: Path) -> str:
    host, _, _ = HEADER_KEYS[name]
    if name == "LLM_API_KEY":
        base = clean_value(_env_lookup(env_path, "LLM_API_BASE")) or os.environ.get("LLM_API_BASE", "")
        m = re.match(r"^[a-z]+://([^/:]+)", base)
        if m:
            host = m.group(1)
    return host


def cmd_proxy(args: argparse.Namespace) -> int:
    """Mark keys as held by the platform's secret store; never takes or prints a value."""
    env_path = Path(args.env) if args.env else REPO_ROOT / ".env"
    if args.list or not args.names:
        print("Keys an agent platform can inject as a header (enter host + header in its secure form):")
        for name, (_, header, prefix) in HEADER_KEYS.items():
            pre = f", prefix {prefix}" if prefix else ", no prefix"
            print(f"  {name.ljust(18)}  host {_proxy_host(name, env_path)}  header {header}{pre}")
        for name, where in URL_KEYS.items():
            print(f"  {name.ljust(18)}  NOT injectable: {where}; use the CSV, op:// or .env route")
        print("One header per host and key: Scopus and Embase share api.elsevier.com/X-ELS-APIKey, "
              "so save the key you will use.")
        return 0
    bad = [n for n in args.names if n not in HEADER_KEYS]
    if bad:
        why = [f"{n}: {URL_KEYS[n]}" if n in URL_KEYS else f"{n}: not a header key" for n in bad]
        print("ERROR: cannot mark as proxy-injected: " + "; ".join(why))
        return 1
    if not env_is_ignored(env_path):
        print(f"ERROR: {env_path} is not git-ignored; refusing to write it.")
        return 1
    text = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
    new, outcome = merge_env(text, {n: PROXY_PLACEHOLDER for n in args.names}, force=args.force)
    write_private(env_path, new)
    for name in args.names:
        print(f"  {name.ljust(18)}  {outcome[name]} -> {PROXY_PLACEHOLDER} "
              f"(the platform injects {HEADER_KEYS[name][1]} for {_proxy_host(name, env_path)})")
    print("Only mark keys the user actually saved in the platform's secret store: a placeholder "
          "for a key that is not saved is sent as-is and fails with 401/403.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("template", help="write the CSV template")
    t.add_argument("--out", default=f"{UPLOAD_STEM}.csv")
    t.add_argument("--print", action="store_true", help="print to stdout (it holds no secrets)")
    t.add_argument("--check", action="store_true", help=f"check {TEMPLATE_REL} matches .env.example")
    t.set_defaults(func=cmd_template)

    sub.add_parser("where", help="where to download the template").set_defaults(func=cmd_where)
    sub.add_parser("prompt", help="print the KEY UPLOAD message").set_defaults(func=cmd_prompt)
    sub.add_parser("find", help="list uploaded key sheets").set_defaults(func=cmd_find)

    i = sub.add_parser("import", help="merge a filled CSV/ZIP into .env")
    i.add_argument("path", nargs="?", help="the uploaded .csv or .zip (default: find it)")
    i.add_argument("--env", help="target file (default: <repo>/.env)")
    i.add_argument("--force", action="store_true", help="replace op:// references too")
    i.add_argument("--allow-extra", action="store_true", help="accept names not in .env.example")
    i.add_argument("--keep", action="store_true", help="do not delete the upload")
    i.add_argument("--dry-run", action="store_true", help="report only; write and delete nothing")
    i.set_defaults(func=cmd_import)

    x = sub.add_parser("proxy", help="mark keys held by the platform's secret store (placeholder in .env)")
    x.add_argument("names", nargs="*", help="keys to mark, e.g. SCOPUS_API_KEY")
    x.add_argument("--list", action="store_true", help="which keys can be injected, with host and header")
    x.add_argument("--env", help="target file (default: <repo>/.env)")
    x.add_argument("--force", action="store_true", help="replace op:// references too")
    x.set_defaults(func=cmd_proxy)

    s = sub.add_parser("status", help="which keys are set (never values)")
    s.add_argument("--env", help="file to inspect (default: <repo>/.env)")
    s.add_argument("--require", metavar="NAMES",
                   help="comma-separated keys that must be set; exit 3 with a fix-it message if any is empty")
    s.set_defaults(func=cmd_status)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
