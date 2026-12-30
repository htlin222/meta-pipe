"""Assemble 05_extraction/extraction.csv and study_map.csv in the layout the current pipeline reads.

Run 2026-12-30. No number is extracted or changed here: the network rows are arms_final.csv row by
row (the script stops if a value differs from what extractor 1 recorded), and the rows outside the
network are read from section 4 of rob_and_tdxd/tdxd_evidence.md.

    uv run --project tooling/python python projects/tdxd-neoadjuvant-bc/05_extraction/build_extraction.py

Reads: arms_final.csv; extractor_1/arms.csv and extractor_2/arms.csv (source, quote, notes);
rob_and_tdxd/tdxd_evidence.md; 04_fulltext/fulltext_decisions.csv, record_id_map.csv and manifest.csv.
"""
import csv
import re
from pathlib import Path

P = Path(__file__).resolve().parent.parent
E = P / "05_extraction"

FIELDS = ["study_id", "trial", "record_id", "in_network", "arm_label", "regimen", "treatment", "region", "rob",
          "event", "n", "n_eval", "pcr_pct_reported", "pcr_definition", "source_locator", "source_quote",
          "source_extractor_2", "extractors", "notes"]
# trial in arms_final.csv -> (trial in extractor_1/arms.csv, in extractor_2/arms.csv, in trials_for_fulltext.csv)
ALIAS = {"SHR-A1811 (Li 2025)": ("LiJJ2025 (SHR-A1811)", "SHR-A1811 trial (LiJJ 2025)", "LiJJ202540049447")}


def read(path):
    with open(P / path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def uniq(values, sep="; "):
    return sep.join(dict.fromkeys(v.strip() for v in values if v and v.strip()))


def total(rows, column):
    values = [r[column].strip() for r in rows]
    return str(sum(int(v) for v in values)) if values and all(v.isdigit() for v in values) else ""


def main():
    final = read("05_extraction/arms_final.csv")
    e1, e2 = read("05_extraction/extractor_1/arms.csv"), read("05_extraction/extractor_2/arms.csv")
    decisions = {r["record_id"]: r for r in read("04_fulltext/fulltext_decisions.csv")}
    included = {rid for rid, r in decisions.items() if r["FT_Final_Decision"] == "include"}
    by_pmid = {r["pmid"].strip(): r["record_id"] for r in read("04_fulltext/manifest.csv") if r["pmid"].strip()}
    id_map = read("04_fulltext/record_id_map.csv")

    out = []
    primary = {}  # study_id -> record_id of the report the pCR numbers were read from
    for arm in final:
        n1, n2, _ = ALIAS.get(arm["trial"], (arm["trial"],) * 3)
        r1 = [r for r in e1 if r["trial"] == n1 and r["node"] == arm["treatment"]]
        r2 = [r for r in e2 if r["trial"] == n2 and r["node"] == arm["treatment"]]
        assert r1 and r2, arm
        # arms_final.csv must be what extractor 1 recorded (arms of one node in one trial are summed)
        assert (total(r1, "pcr_events"), total(r1, "n_randomised"), total(r1, "n_pcr_analysed")) == \
               (arm["event"], arm["n"], arm["n_eval"]), arm
        pooled = len(r1) > 1
        same = (total(r2, "pcr_events"), total(r2, "n_randomised")) == (arm["event"], arm["n"])
        if same:
            agreement = "event and n: extractor 1 = extractor 2 = arms_final.csv"
        else:
            agreement = ("event and n as extractor 1; extractor 2 recorded pcr_events '"
                         + uniq((r["pcr_events"] or "blank") for r in r2) + "', n_randomised '"
                         + uniq(r["n_randomised"] for r in r2) + "' (" + uniq(r["notes"] for r in r2)[:300] + ")")
        agreement += "; n_eval from extractor 1 (n_pcr_analysed), extractor 2 has no such column"
        source = uniq(r["pmid_source"] for r in r1)
        record = by_pmid[re.match(r"\d+", source).group()]
        assert record in included, (arm, record)
        assert primary.setdefault(arm["study"], record) == record
        notes = uniq(r["notes"] for r in r1)
        if pooled:
            notes = ("Pooled arm: " + " + ".join(f"{r['arm_label']} {r['pcr_events']}/{r['n_randomised']}" for r in r1)
                     + " map to the same node. " + notes)
        out.append({
            "study_id": arm["study"], "trial": arm["trial"], "record_id": record, "in_network": "yes",
            "arm_label": " + ".join(r["arm_label"] for r in r1), "regimen": uniq((r["regimen"] for r in r1), " | "),
            "treatment": arm["treatment"], "region": arm["region"], "rob": arm["rob"],
            "event": arm["event"], "n": arm["n"], "n_eval": arm["n_eval"],
            "pcr_pct_reported": uniq(r["pcr_pct_reported"] for r in r1) if not pooled else "",
            "pcr_definition": uniq(r["pcr_definition"] for r in r1),
            "source_locator": "PMID " + source, "source_quote": uniq(r["source_quote"] for r in r1),
            "source_extractor_2": uniq(r["pmid_source"] for r in r2), "extractors": agreement, "notes": notes,
        })
    assert len(out) == 31 and len(primary) == 14

    # Studies outside the network (narrative synthesis): section 4 of the evidence summary, one table row per arm
    evidence = "05_extraction/rob_and_tdxd/tdxd_evidence.md"
    outside = {"I-SPY2.2": ("I-SPY2.2", by_pmid["42911610"]), "TALENT": ("TALENT", "NCT04553770")}
    for line in (P / evidence).read_text(encoding="utf-8").split("## 4.")[1].split("## 5.")[0].splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        key = next((k for k in outside if line.startswith(f"| {k}")), None)
        if not key or len(cells) != 7:
            continue
        study, record = outside[key]
        assert record in included, record
        arm, her2, regimen, n_cell, pcr_cell, definition, source = cells
        n_all = re.findall(r"\d+", n_cell)
        events = re.match(r"(\d+) \(", pcr_cell)
        pct = re.search(r"(\d+(?:\.\d+)?)%", pcr_cell)
        row = {
            "study_id": study, "trial": study, "record_id": record, "in_network": "no", "arm_label": arm,
            "regimen": regimen, "treatment": "", "region": "", "rob": "",
            "event": events.group(1) if events else "NR",
            # "105 treated (108 randomised)": n is the number randomised, n_eval the number analysed;
            # a single N is kept as n, and the source does not say who was analysed
            "n": (n_all[1] if len(n_all) == 2 else n_all[0]) if n_all else "NR",
            "n_eval": n_all[0] if len(n_all) == 2 else "NR",
            "pcr_pct_reported": pct.group(1) if pct else "", "pcr_definition": definition,
            "source_locator": f"{source}; as recorded in {evidence}, section 4 table",
            "source_quote": f"N: {n_cell}; pCR n (%): {pcr_cell}",
            "source_extractor_2": "", "extractors": "one AI extractor (evidence summary of 2026-12-08); not dual",
            "notes": f"{her2}. Narrative synthesis only, not in the network.",
        }
        primary.setdefault(study, record)
        out.append(row)
    assert {r["study_id"] for r in out if r["in_network"] == "no"} == {"I-SPY2.2", "TALENT"}

    with open(E / "extraction.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(out)

    # study_map.csv: every included report -> its study (one study per report)
    study_of_trial = {a["trial"]: a["study"] for a in final}
    study_of_key = {ALIAS.get(t, (t,) * 3)[2]: s for t, s in study_of_trial.items()} | {"I-SPY2.2": "I-SPY2.2"}
    first_run = {r["record_id"]: r for r in id_map}
    rows = []
    for rid in sorted(included):
        row = first_run.get(rid, {})
        if rid == "NCT04553770":
            study, why = "TALENT", "04_fulltext/other_sources.csv (ClinicalTrials.gov record)"
        elif rid == "GionM202450":
            study, why = study_of_trial["PHERGain"], ("full text: exploratory analysis of group A of PHERGain "
                                                     "(FT_Adjudication_Reason in 04_fulltext/fulltext_decisions.csv)")
        else:
            study, why = study_of_key[row["first_run_trial"]], "04_fulltext/trials_for_fulltext.csv"
        rows.append({"record_id": rid, "study_id": study,
                     "role": "report the extraction rows are linked to (sources: source_locator)" if primary[study] == rid
                     else "companion report",
                     "first_run_record_id": row.get("first_run_record_id", ""), "link_source": why})
    assert len({r["study_id"] for r in rows}) == 16
    with open(E / "study_map.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"extraction.csv: {len(out)} rows, {len({r['study_id'] for r in out})} studies; "
          f"study_map.csv: {len(rows)} reports")


if __name__ == "__main__":
    main()
