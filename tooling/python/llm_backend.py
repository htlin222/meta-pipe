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
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

BACKENDS = ("claude", "codex", "gemini", "openai", "cmd")
CLI_BINARIES = {"claude": "claude", "codex": "codex", "gemini": "gemini"}
DEFAULT_MODELS = {"claude": "haiku"}

_notes_emitted: set[str] = set()


class LLMError(RuntimeError):
    """The backend failed or returned an error envelope."""


AI_USE_LOG = Path("00_overview") / "ai_use_log.jsonl"


def record_use(project_path: Path | str, step: str, n_records: int, output: str = "", note: str = "") -> Path:
    """Append one line to <project>/00_overview/ai_use_log.jsonl.

    The log feeds the RAISE-style AI-use disclosure (ai_disclosure.py): which
    step used which backend and model, on how many records, when. It never
    holds prompts, answers or secrets. Failures to write are reported, not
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
    if r.returncode != 0:
        raise LLMError(f"{name} failed (exit {r.returncode}): {r.stderr.strip()[:500]}")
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
            raise LLMError(f"claude -p error: {env.get('result', env)}")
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
        raise LLMError(f"openai-compatible endpoint returned HTTP {e.code}: {e.read()[:300]!r}")
    except urllib.error.URLError as e:
        raise LLMError(f"openai-compatible endpoint unreachable: {e.reason}")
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


def complete(prompt: str, timeout: int = 240, *, backend: str | None = None, model: str | None = None) -> str:
    """Send one prompt and return the answer text."""
    b = resolve_backend(backend)
    return _DISPATCH[b](prompt, timeout, resolve_model(b, model))


if __name__ == "__main__":  # quick check: `uv run llm_backend.py "Say OK"`
    print(f"backend: {describe()}", file=sys.stderr)
    print(complete(" ".join(sys.argv[1:]) or "Reply with the single word OK.", timeout=120))
