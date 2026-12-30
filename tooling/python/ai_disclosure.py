#!/usr/bin/env python3
"""Write the AI-use disclosure for a project, following RAISE.

RAISE (Responsible use of AI in evidence SynthEsis; Thomas J, Flemyng E,
Noel-Storr A, et al., JBI Evid Synth 2025, doi:10.11124/JBIES-25-00480, and
the Cochrane/Campbell/JBI/CEE position statement) asks reviews to report, for
every AI tool: what it was used for and at which stage, the tool and version,
how humans oversaw it, how its performance was checked, and its limitations.

Sources read (all optional; missing ones are reported as such):
  00_overview/ai_use_log.jsonl       written by llm_backend.record_use()
                                     (ai_screen.py, assess_rob2.py, extract_arms_llm.py)
  03_screening/round-*/decisions.csv Reviewer1_/Reviewer2_/Final_ decisions
                                     (or screening_final.csv with decision_A/decision_B/final)
  04_fulltext/fulltext_decisions.csv FT_Reviewer1_/FT_Reviewer2_/FT_Final_ decisions

Outputs:
  07_manuscript/supplement/ai_use_disclosure.md   table + narrative for the supplement
  06_analysis/manuscript_snippets/ai_use_methods.md  one Methods paragraph

Usage:
  uv run tooling/python/ai_disclosure.py --project <name>
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from collections import defaultdict
from pathlib import Path


def _root() -> Path:
    env = os.environ.get("MA_PIPE_ROOT")
    return Path(env) if env else Path(__file__).resolve().parents[2]


def read_log(proj: Path) -> list[dict]:
    """The log's entries. A line that is not a JSON object is an AI run that cannot be disclosed:
    stop rather than leave it out of the table."""
    path = proj / "00_overview" / "ai_use_log.jsonl"
    if not path.exists():
        return []
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if line:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                row = None
            if not isinstance(row, dict):
                raise SystemExit(f"{path}: line {number} is not a JSON object. Each line is one AI run; "
                                 "repair or remove the line by hand so that no run is left out of the disclosure.")
            rows.append(row)
    return rows


def summarise_log(rows: list[dict]) -> list[dict]:
    """One row per (step, backend, model): runs, records with a usable answer, records the
    model failed on (``n_failed``, written by llm_backend.record_use), first and last date."""
    groups: dict[tuple, dict] = defaultdict(lambda: {"runs": 0, "records": 0, "failed": 0, "dates": []})
    for r in rows:
        key = (r.get("step", "?"), r.get("backend", "?"), r.get("model", "?"))
        g = groups[key]
        g["runs"] += 1
        g["records"] += int(r.get("n_records") or 0)
        g["failed"] += int(r.get("n_failed") or 0)
        g["dates"].append((r.get("timestamp") or "")[:10])
    out = []
    for (step, backend, model), g in groups.items():
        dates = sorted(d for d in g["dates"] if d)
        out.append(
            {
                "step": step,
                "backend": backend,
                "model": model,
                "runs": g["runs"],
                "records": g["records"],
                "failed": g["failed"],
                "period": f"{dates[0]} to {dates[-1]}" if dates else "unknown",
            }
        )
    return sorted(out, key=lambda x: x["step"])


KEEP = {"include", "included", "advance", "maybe", "unclear", "uncertain", "yes"}
DROP = {"exclude", "excluded", "no"}


def _norm(v: str | None) -> str:
    """Map a decision label to keep / drop (other labels pass through lower-cased)."""
    x = (v or "").strip().lower()
    return "keep" if x in KEEP else "drop" if x in DROP else x


def agreement(path: Path, a: str, b: str, final: str) -> dict | None:
    """Raw agreement and Cohen's kappa between columns a and b, and each vs final."""
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows or a not in rows[0] or b not in rows[0]:
        return None
    pairs = [(_norm(r[a]), _norm(r[b])) for r in rows if _norm(r[a]) and _norm(r[b])]
    if not pairs:
        return None
    n = len(pairs)
    po = sum(x == y for x, y in pairs) / n
    labels = {x for p in pairs for x in p}
    pe = sum((sum(x == lab for x, _ in pairs) / n) * (sum(y == lab for _, y in pairs) / n) for lab in labels)
    # Both reviewers gave every record the same single decision: pe = 1 and kappa is 0/0,
    # undefined, not 1 [mchugh2012 in ma-screening-quality/references/methods.bib].
    kappa = (po - pe) / (1 - pe) if len(set(pairs)) > 1 else None
    # Records with a decision from one reviewer only are not in the comparison. They were dropped
    # without a count, so "Records 40, kappa 0.85" could stand for 40 of 400 screened records.
    one = sum(bool(_norm(r[a])) != bool(_norm(r[b])) for r in rows)
    res = {"file": str(path), "n": n, "one_reviewer": one, "agreement": po, "kappa": kappa}
    if final in rows[0]:
        for col, key in ((a, "a_vs_final"), (b, "b_vs_final")):
            fp = [(_norm(r[col]), _norm(r[final])) for r in rows if _norm(r[col]) and _norm(r[final])]
            if fp:
                inc = [(x, y) for x, y in fp if y == "keep"]
                res[key] = sum(x == y for x, y in fp) / len(fp)
                # sensitivity for "include" (records finally included that this reviewer kept)
                res[key + "_sens"] = (
                    sum(x == "keep" for x, _ in inc) / len(inc) if inc else None
                )
    return res


# Stage label of the agreement table -> how llm_backend.record_use() names the step.
STAGE_STEPS = {"title/abstract": "title/abstract screening", "full text": "full-text eligibility"}


def both_reviewers_ai(log: list[dict], stage_label: str) -> bool:
    """True when the AI-use log shows the model filling reviewer 1 and reviewer 2 at this stage.

    Cohen's kappa between the two columns is then agreement between two runs of a model, which
    says how repeatable the model is, not how well it agrees with a person.
    """
    prefix = next((step for key, step in STAGE_STEPS.items() if stage_label.lower().startswith(key)), None)
    if prefix is None:
        return False
    reviewers = {x["step"].rsplit("reviewer", 1)[-1].strip() for x in log
                 if x["step"].startswith(prefix) and "reviewer" in x["step"] and x["records"] > 0}
    return {"1", "2"} <= reviewers


def build(proj: Path, oversight: str = "human") -> tuple[str, str]:
    """oversight: 'human' (a person made or verified every final decision) or 'none' (AI-only review; say so)."""
    log = summarise_log(read_log(proj))
    agr = []
    # (label, file, reviewer-1 column, reviewer-2 column, final column); first match per stage wins
    layouts = [
        ("Title/abstract", "03_screening/{r}/decisions.csv", "Reviewer1_Decision", "Reviewer2_Decision", "Final_Decision"),
        ("Title/abstract", "03_screening/{r}/screening_final.csv", "decision_A", "decision_B", "final"),
        ("Title/abstract", "03_screening/{r}/decisions_merged.csv", "decision_A", "decision_B", "final"),
    ]
    for rd in sorted((proj / "03_screening").glob("round-*")):
        for lab, pat, a, b, fin in layouts:
            r = agreement(proj / pat.format(r=rd.name), a, b, fin)
            if r:
                agr.append((f"{lab} ({rd.name})", r))
                break
    r = agreement(
        proj / "04_fulltext" / "fulltext_decisions.csv",
        "FT_Reviewer1_Decision",
        "FT_Reviewer2_Decision",
        "FT_Final_Decision",
    )
    if r:
        agr.append(("Full text", r))

    pct = lambda x: "NA" if x is None else f"{100 * x:.1f}%"  # noqa: E731
    kfmt = lambda k: "undefined (one decision only)" if k is None else f"{k:.2f}"  # noqa: E731
    md = [
        "# Supplementary: use of artificial intelligence",
        "",
        "Reported following RAISE (Responsible use of AI in evidence SynthEsis; JBI Evid Synth 2025, "
        "doi:10.11124/JBIES-25-00480). The review team takes full responsibility for every decision and "
        "for the content of this review.",
        "",
        "## Tools and tasks",
        "",
    ]
    if log:
        md += [
            "| Task | Interface | Model | Runs | Records | Records with no usable AI output | Period |",
            "|---|---|---|---|---|---|---|",
        ]
        md += [
            f"| {x['step']} | {x['backend']} | {x['model']} | {x['runs']} | {x['records']} | {x['failed']} | "
            f"{x['period']} |"
            for x in log
        ]
        md += ["", "Records = records for which the model returned a usable answer, summed over runs (a record "
                   "processed in two runs is counted twice). A task with 0 records was attempted and produced "
                   "nothing: it is listed for completeness and is not a use of AI in this review."]
    else:
        md.append(
            "No AI-use log was found (`00_overview/ai_use_log.jsonl`). Fill this table by hand: task, "
            "tool and version, date, number of records."
        )
    md += ["", "## Human oversight and performance", ""]
    if agr:
        md += [
            "| Stage | Records | Agreement R1 vs R2 | Cohen's kappa | R1 vs final | R2 vs final | R1 recall of final includes | R2 recall of final includes |",
            "|---|---|---|---|---|---|---|---|",
        ]
        md += [
            f"| {lab} | {r['n']}{' of ' + str(r['n'] + r['one_reviewer']) if r.get('one_reviewer') else ''} | {pct(r['agreement'])} | {kfmt(r['kappa'])} | {pct(r.get('a_vs_final'))} | "
            f"{pct(r.get('b_vs_final'))} | {pct(r.get('a_vs_final_sens'))} | {pct(r.get('b_vs_final_sens'))} |"
            for lab, r in agr
        ]
        single = [f"{lab}: {r['one_reviewer']} of {r['n'] + r['one_reviewer']}" for lab, r in agr if r.get("one_reviewer")]
        if single:
            md += ["", "Records with a decision from one reviewer only (" + "; ".join(single) + ") are not in the "
                       "agreement or kappa above, which describe the dual-reviewed records alone. Say in the Methods "
                       "how many records were reviewed twice."]
        ai_pairs = [lab for lab, _ in agr if both_reviewers_ai(log, lab)]
        if ai_pairs:
            md += ["", "Both reviewer columns were filled by the AI at: " + ", ".join(ai_pairs) + " (AI-use log). "
                       "Agreement and kappa on those rows compare two AI runs with each other, not the AI with a "
                       "human reviewer; they do not validate the AI against a person."]
        md += [
            "",
            "Decisions are compared as keep (include, maybe, unclear, advance) versus exclude, because uncertain "
            "records went forward to the next stage. Recall = share of records the final decision kept that this "
            "reviewer also kept.",
        ]
    else:
        md.append("No dual-review decision files were found; report how AI output was checked.")
    md += [
        "",
        "## Statements to complete",
        "",
        ("- **Role of AI:** which reviewer role the AI took (for example, second reviewer at screening; "
         "first extractor with full human verification). AI never made a final inclusion, extraction or "
         "risk-of-bias decision without a human." if oversight == "human" else
         "- **Role of AI:** every reviewer role (both screeners, both extractors, risk of bias) was taken by "
         "an independently prompted AI instance; no human verified the final decisions or extracted data. "
         "Name the person who will verify them before submission, or keep this limitation in the abstract."),
        "- **Prompts:** the prompts are in the pipeline repository (`tooling/python/ai_screen.py`, "
        "`assess_rob2.py`, `extract_arms_llm.py`) at the commit used; give the commit hash.",
        "- **Validation:** how agreement with human reviewers was measured (table above) and the threshold "
        "that was required (kappa ≥ 0.60).",
        "- **Limitations:** model versions change over time; outputs are not fully reproducible; the model "
        "may be less accurate for non-English or poorly reported studies.",
        "- **Conflicts of interest:** none of the authors has a financial relationship with the AI provider "
        "(edit if not true).",
    ]

    used = [x for x in log if x["records"] > 0]  # a step that produced nothing was not a use of AI
    tasks = ", ".join(sorted({x["step"].split(",")[0] for x in used})) or "[tasks]"
    models = ", ".join(sorted({f"{x['model']} via {x['backend']}" for x in used})) or "[model and interface]"
    def kap_text(lab: str, r: dict) -> str:
        part = f" (the {r['n']} of {r['n'] + r['one_reviewer']} records with two decisions)" if r.get("one_reviewer") else ""
        return f"{lab.lower()} kappa {kfmt(r['kappa'])}{part}"

    kap = "; ".join(kap_text(lab, r) for lab, r in agr)
    kap_human = "; ".join(kap_text(lab, r) for lab, r in agr
                          if not both_reviewers_ai(log, lab))
    kap_ai = "; ".join(kap_text(lab, r) for lab, r in agr if both_reviewers_ai(log, lab))
    if oversight == "none":
        methods = (
            f"All reviewer roles ({tasks}) were performed by separate, independently prompted instances of a large "
            f"language model ({models}) working to written criteria; no human reviewer verified the decisions or the "
            "extracted data. "
            + (f"Agreement between the two AI reviewers was measured ({kap}). " if kap else "")
            + "Prompts, outputs and adjudication logs are archived with the code. AI use is reported following RAISE "
            "(Supplementary AI-use disclosure)."
        )
    else:
        methods = (
            f"We used a large language model ({models}) for {tasks}. In each task the model acted as one of two "
            "independent reviewers or as a first extractor; a human reviewer made or verified every final decision, "
            "and disagreements were resolved by discussion. "
            + (f"Agreement between the AI and human reviewers was measured ({kap_human}). " if kap_human else "")
            + (f"Where both independent reviewers were instances of the model, agreement was measured between the "
               f"two AI reviewers ({kap_ai}); it is not a comparison with a human reviewer. " if kap_ai else "")
            + "Prompts and code are publicly available. AI use is reported following RAISE (Supplementary AI-use disclosure)."
        )
    return "\n".join(md) + "\n", methods + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--oversight", choices=("human", "none"), default="human",
                    help="none = AI-only review with no human verification (the text then says so)")
    args = ap.parse_args()
    proj = _root() / "projects" / args.project
    if not proj.is_dir():
        raise SystemExit(f"no such project: {proj}")
    md, methods = build(proj, args.oversight)
    out1 = proj / "07_manuscript" / "supplement" / "ai_use_disclosure.md"
    out2 = proj / "06_analysis" / "manuscript_snippets" / "ai_use_methods.md"
    for p, txt in ((out1, md), (out2, methods)):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt, encoding="utf-8")
        print(f"wrote {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
