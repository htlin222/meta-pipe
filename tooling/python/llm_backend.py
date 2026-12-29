"""Provider-agnostic LLM calls for the pipeline's scripted steps.

Screening (ai_screen.py), risk-of-bias assessment (assess_rob2.py) and
extraction (extract_arms_llm.py, llm_extract_cli.py) send one prompt and read
one text answer. This module decides *who* answers, so the pipeline runs with
whichever coding agent or API the user has, not only Claude Code.

Backends (choose with MA_LLM_BACKEND or a script's --llm-backend):

    claude   `claude -p` (Claude Code CLI); --bare when ANTHROPIC_API_KEY is set
    codex    `codex exec` (OpenAI Codex CLI)
    gemini   `gemini -p` (Gemini CLI)
    openai   any OpenAI-compatible /v1/chat/completions endpoint over HTTP:
             OpenAI, Azure/OpenRouter/LiteLLM gateways, Ollama, vLLM, LM Studio...
             (LLM_API_BASE, LLM_API_KEY or OPENAI_API_KEY, model required)
    cmd      any shell command that reads the prompt on stdin and prints the
             answer on stdout (MA_LLM_CMD, e.g. "ollama run llama3.1" or
             "opencode run" or "llm -m mymodel")
    auto     (default) first that is configured or installed, in this order:
             cmd (MA_LLM_CMD set), openai (LLM_API_BASE set), claude, codex,
             gemini (on PATH), openai (OPENAI_API_KEY set)

Model: MA_LLM_MODEL (or LLM_MODEL for the openai backend). Defaults: "haiku"
for claude (a cheap tier is enough for screening), the CLI's own default for
codex and gemini; the openai backend needs a model.

Secrets are read from the environment only; run credentialed calls with
`op run --env-file=.env -- uv run ...` so values never touch disk or logs.
"""

from __future__ import annotations

import json
import os
import re
import random
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Iterable, TypeVar
import urllib.error
import urllib.request
from pathlib import Path

BACKENDS = ("claude", "codex", "gemini", "openai", "cmd")
CLI_BINARIES = {"claude": "claude", "codex": "codex", "gemini": "gemini"}
DEFAULT_MODELS = {"claude": "haiku"}

_notes_emitted: set[str] = set()


class LLMError(RuntimeError):
    """The backend failed or returned an error envelope."""


class TransientLLMError(LLMError):
    """A failure worth retrying: timeout, rate limit, overload, 5xx, dropped connection."""


_TRANSIENT_MARKERS = ("rate limit", "rate_limit", "overloaded",
                      "timed out", "timeout", "temporarily", "connection reset", "econnreset", "try again")
# A status code counts only as a number on its own: "529" inside a file path, a hash or a
# longer number (".../agent-a04ff34615f15c529/...") is not an overload.
_TRANSIENT_STATUS = re.compile(r"(?<![\w./-])(429|500|502|503|529)(?![\w/-]|\.\w)")


def _is_transient(msg: str) -> bool:
    m = msg.lower()
    return any(t in m for t in _TRANSIENT_MARKERS) or bool(_TRANSIENT_STATUS.search(m))


AI_USE_LOG = Path("00_overview") / "ai_use_log.jsonl"


def record_use(project_path: Path | str, step: str, n_records: int, output: str = "", note: str = "",
               n_failed: int = 0) -> Path:
    """Append one line to <project>/00_overview/ai_use_log.jsonl.

    The log feeds the RAISE-style AI-use disclosure (ai_disclosure.py): which
    step used which backend and model, on how many records, when. It never
    holds prompts, answers or secrets. ``n_records`` counts the records (reports, trials) the
    model returned a usable answer for; ``n_failed`` the ones it was asked about and did not
    (written as ``n_failed`` only when not zero), so a failed run is not disclosed as done. Failures to write are reported, not
    raised, so a full disk never loses a finished screening run.
    """
    import datetime as _dt

    backend = resolve_backend()
    entry = {
        "timestamp": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "step": step,
        "backend": backend,
        "model": resolve_model(backend) or "backend default",
        "n_records": int(n_records),
        "output": str(output),
        "note": note,
    }
    if n_failed:
        entry["n_failed"] = int(n_failed)
    path = Path(project_path) / AI_USE_LOG
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as e:  # pragma: no cover - disk errors
        print(f"[llm_backend] could not write {path}: {e}", file=sys.stderr)
    return path


def _note_once(key: str, msg: str) -> None:
    if key not in _notes_emitted:
        print(msg, file=sys.stderr)
        _notes_emitted.add(key)


def resolve_backend(backend: str | None = None) -> str:
    """Return a concrete backend name, resolving 'auto' from env and PATH."""
    b = (backend or os.environ.get("MA_LLM_BACKEND") or "auto").strip().lower()
    if b in BACKENDS:
        return b
    if b != "auto":
        raise SystemExit(f"ERROR: unknown LLM backend '{b}'. Choose one of: auto, {', '.join(BACKENDS)}.")
    if os.environ.get("MA_LLM_CMD"):
        return "cmd"
    if os.environ.get("LLM_API_BASE"):
        return "openai"
    for name in ("claude", "codex", "gemini"):
        if shutil.which(CLI_BINARIES[name]):
            return name
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    raise SystemExit(
        "ERROR: no LLM backend available. Install one of the claude / codex / gemini CLIs, or set\n"
        "  LLM_API_BASE (+ LLM_API_KEY, MA_LLM_MODEL) for any OpenAI-compatible endpoint, or\n"
        "  MA_LLM_CMD to a command that reads a prompt on stdin.\n"
        "See docs/AGENT_PORTABILITY.md."
    )


def resolve_model(backend: str, model: str | None = None) -> str | None:
    m = model or os.environ.get("MA_LLM_MODEL")
    if not m and backend == "openai":
        m = os.environ.get("LLM_MODEL")
    return m or DEFAULT_MODELS.get(backend)


def describe(backend: str | None = None, model: str | None = None) -> str:
    b = resolve_backend(backend)
    m = resolve_model(b, model)
    return f"{b}" + (f" (model {m})" if m else "")


def check_available(backend: str | None = None) -> str:
    """Fail fast with a clear message if the chosen backend cannot run. Returns the backend."""
    b = resolve_backend(backend)
    if b in CLI_BINARIES:
        if not shutil.which(CLI_BINARIES[b]):
            raise SystemExit(f"ERROR: MA_LLM_BACKEND={b} but `{CLI_BINARIES[b]}` is not on PATH.")
        if b == "claude":
            _check_claude_flags()
    elif b == "openai":
        if not resolve_model(b):
            raise SystemExit("ERROR: the openai backend needs a model: set MA_LLM_MODEL (or LLM_MODEL).")
        if not (os.environ.get("LLM_API_BASE") or os.environ.get("OPENAI_API_KEY")):
            raise SystemExit("ERROR: the openai backend needs LLM_API_BASE or OPENAI_API_KEY.")
    elif b == "cmd" and not os.environ.get("MA_LLM_CMD"):
        raise SystemExit("ERROR: MA_LLM_BACKEND=cmd needs MA_LLM_CMD.")
    return b


def _check_claude_flags() -> None:
    try:
        out = subprocess.run(["claude", "-p", "--help"], capture_output=True, text=True, timeout=15)
    except subprocess.TimeoutExpired:
        raise SystemExit("ERROR: `claude -p --help` timed out after 15s.")
    missing = [f for f in ("--bare", "--output-format") if f not in out.stdout]
    if out.returncode != 0 or missing:
        raise SystemExit(
            "ERROR: the installed `claude` CLI lacks " + (", ".join(missing) or "a working -p mode")
            + ". Upgrade it (see tooling/python/CLAUDE_CLI_FLAGS.md) or pick another MA_LLM_BACKEND."
        )


def _run(cmd: list[str], prompt: str, timeout: int, name: str) -> str:
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise LLMError(f"{name}: `{cmd[0]}` not found on PATH")
    except subprocess.TimeoutExpired:
        raise TransientLLMError(f"{name} timed out after {timeout}s")
    if r.returncode != 0:
        msg = f"{name} failed (exit {r.returncode}): {(r.stderr.strip() or r.stdout.strip())[:500]}"
        raise (TransientLLMError if _is_transient(msg) else LLMError)(msg)
    return r.stdout.strip()


def _claude(prompt: str, timeout: int, model: str | None) -> str:
    cmd = ["claude", "-p", "--output-format", "json"]
    if model:
        cmd += ["--model", model]
    if os.environ.get("ANTHROPIC_API_KEY"):
        # stateless single-shot call: skip hooks, plugins and instruction-file discovery
        cmd.insert(2, "--bare")
    else:
        _note_once("bare", "NOTE: ANTHROPIC_API_KEY not set; using non-bare `claude -p` "
                           "(works, but each call carries the full session prompt).")
    out = _run(cmd, prompt, timeout, "claude -p")
    try:
        env = json.loads(out)
    except json.JSONDecodeError:
        return out
    if isinstance(env, dict):
        if env.get("is_error"):
            msg = f"claude -p error: {env.get('result', env)}"
            raise (TransientLLMError if _is_transient(msg) else LLMError)(msg)
        return str(env.get("result") or env.get("content") or out)
    return out


def _codex(prompt: str, timeout: int, model: str | None) -> str:
    with tempfile.TemporaryDirectory() as d:
        last = Path(d) / "last.txt"
        cmd = ["codex", "exec", "--skip-git-repo-check", "--output-last-message", str(last)]
        if model:
            cmd += ["--model", model]
        cmd.append("-")  # read the prompt from stdin
        out = _run(cmd, prompt, timeout, "codex exec")
        return last.read_text(encoding="utf-8").strip() if last.exists() else out


def _gemini(prompt: str, timeout: int, model: str | None) -> str:
    # Non-interactive mode: the prompt arrives on stdin; -p adds a short instruction.
    cmd = ["gemini", "--output-format", "json", "-p", "Answer the request given on stdin."]
    if model:
        cmd += ["--model", model]
    out = _run(cmd, prompt, timeout, "gemini -p")
    try:
        env = json.loads(out)
    except json.JSONDecodeError:
        return out
    if isinstance(env, dict):
        if env.get("error"):
            raise LLMError(f"gemini error: {env['error']}")
        return str(env.get("response") or out)
    return out


def _openai(prompt: str, timeout: int, model: str | None) -> str:
    base = (os.environ.get("LLM_API_BASE") or "https://api.openai.com").rstrip("/")
    url = base + ("/chat/completions" if base.endswith("/v1") else "/v1/chat/completions")
    key = os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY") or ""
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if os.environ.get("LLM_HEADERS_JSON"):
        headers.update(json.loads(os.environ["LLM_HEADERS_JSON"]))
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        msg = f"openai-compatible endpoint returned HTTP {e.code}: {e.read()[:300]!r}"
        raise (TransientLLMError if e.code == 429 or e.code >= 500 else LLMError)(msg)
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise TransientLLMError(f"openai-compatible endpoint unreachable: {getattr(e, 'reason', e)}")
    try:
        return str(data["choices"][0]["message"]["content"]).strip()
    except (KeyError, IndexError, TypeError):
        raise LLMError(f"unexpected response shape: {str(data)[:300]}")


def _cmd(prompt: str, timeout: int, model: str | None) -> str:
    raw = os.environ.get("MA_LLM_CMD", "")
    if not raw:
        raise LLMError("MA_LLM_CMD is not set")
    return _run(shlex.split(raw), prompt, timeout, raw.split()[0])


_DISPATCH = {"claude": _claude, "codex": _codex, "gemini": _gemini, "openai": _openai, "cmd": _cmd}


def _env_int(name: str, default: int, lo: int) -> int:
    try:
        return max(lo, int(os.environ.get(name, default)))
    except ValueError:
        return default


def complete(prompt: str, timeout: int = 240, *, backend: str | None = None, model: str | None = None,
             retries: int | None = None) -> str:
    """Send one prompt and return the answer text.

    Transient failures (timeout, rate limit, overload, 5xx) are retried with
    exponential backoff and jitter, MA_LLM_RETRIES times (default 2). Other
    errors raise at once: retrying a malformed request only wastes time.
    """
    b = resolve_backend(backend)
    m = resolve_model(b, model)
    n = _env_int("MA_LLM_RETRIES", 2, 0) if retries is None else retries
    for attempt in range(n + 1):
        try:
            return _DISPATCH[b](prompt, timeout, m)
        except TransientLLMError as e:
            if attempt == n:
                raise
            wait = min(60.0, 2.0 * 2 ** attempt) * (0.5 + random.random())
            print(f"   transient LLM error ({e}); retry {attempt + 1}/{n} in {wait:.0f}s", file=sys.stderr)
            time.sleep(wait)
    raise AssertionError("unreachable")


# ---------------------------------------------------------------------------
# Concurrency. LLM calls are network/subprocess bound, so threads give a near
# linear speed-up; results are returned in INPUT order, so every output file is
# identical to what a serial run writes.
# ---------------------------------------------------------------------------

T = TypeVar("T")
R = TypeVar("R")
_print_lock = threading.Lock()


def concurrency(requested: int | None = None) -> int:
    """Worker count: an explicit value, else MA_LLM_CONCURRENCY, else 6. 1 = serial."""
    if requested is not None and requested > 0:
        return requested
    return _env_int("MA_LLM_CONCURRENCY", 6, 1)


def say(*a, **k) -> None:
    """print() that does not interleave lines across worker threads."""
    with _print_lock:
        print(*a, **k, flush=True)


def map_ordered(fn: Callable[[T], R], items: Iterable[T], workers: int | None = None,
                label: str = "") -> list[tuple[R | None, BaseException | None]]:
    """Run fn over items with a thread pool; return [(result, error)] in input order.

    A failing item never stops the others: its error is returned in its slot so
    the caller applies the same fallback it used in the serial loop.
    """
    items = list(items)
    out: list[tuple[R | None, BaseException | None]] = [(None, None)] * len(items)
    if not items:
        return out
    w = min(concurrency(workers), len(items))
    if w == 1:
        for i, it in enumerate(items):
            try:
                out[i] = (fn(it), None)
            except Exception as e:  # noqa: BLE001 - reported per item
                out[i] = (None, e)
        return out
    done = 0
    with ThreadPoolExecutor(max_workers=w) as ex:
        futs = {ex.submit(fn, it): i for i, it in enumerate(items)}
        for f in as_completed(futs):
            i = futs[f]
            try:
                out[i] = (f.result(), None)
            except Exception as e:  # noqa: BLE001
                out[i] = (None, e)
            done += 1
            if label and (done % max(1, len(items) // 20) == 0 or done == len(items)):
                say(f"   {label}: {done}/{len(items)} done ({w} parallel)")
    return out


if __name__ == "__main__":  # quick check: `uv run llm_backend.py "Say OK"`
    print(f"backend: {describe()}", file=sys.stderr)
    print(complete(" ".join(sys.argv[1:]) or "Reply with the single word OK.", timeout=120))
