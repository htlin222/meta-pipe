"""Fill the full-text adjudication columns of fulltext_decisions.csv from the first run's documented decisions.

Run 2026-12-30 (rerun of the project on the current pipeline). Nothing is decided here: every
adjudication is copied from a file of the first run (2026-12-08) and names that file.

    uv run --project tooling/python python projects/tdxd-neoadjuvant-bc/04_fulltext/build_adjudication.py \
        <new_to_old_record_ids.json>
    uv run --project tooling/python tooling/python/ai_screen.py --project tdxd-neoadjuvant-bc --stage fulltext --reviewer 1
    uv run --project tooling/python tooling/python/ai_screen.py --project tdxd-neoadjuvant-bc --stage fulltext --reviewer 2

The record IDs of the rerun searches (round-03, round-04) differ from those of the first run; the JSON
(per round: new record ID -> old record ID, null = record the first run did not have) was made by
matching DOI, PMID and title. Its content is saved next to this script as record_id_map.csv.

Sources read:
  04_fulltext/trials_for_fulltext.csv                       trial -> first-run record IDs (45 trials, 77 reports)
  03_screening/round-01/advance_to_fulltext.csv             category of each of the 77 reports
  03_screening/round-01/screening_final.csv                 first-run title/abstract decisions and reasons
  05_extraction/extractor_1/arms.csv, extractor_2/arms.csv  per trial: nma_eligible, exclusion_reason, node
  07_manuscript/supplementary/table_s2_excluded_studies.csv per excluded trial: reason category
  05_extraction/rob_and_tdxd/tdxd_evidence.md               T-DXd studies outside the network (I-SPY2.2, TALENT)

Rows it does not touch: reports the pipeline marked not_retrieved, and reports on which both AI
reviewers agreed after reading the full text.
"""
import csv
import json
import sys
from pathlib import Path

P = Path(__file__).resolve().parent.parent
FT = P / "04_fulltext/fulltext_decisions.csv"
MAN = P / "04_fulltext/manifest.csv"

AGENT = ("Copied 2026-12-30 by an AI agent from the first run's record, which AI reviewers and extractors made from "
         "abstracts, registry records and, for some trials, open full texts; no person read this report's full text, "
         "and it was not retrieved in the rerun. The project is in draft mode (DRAFT_MODE.md).")
FIRST = ("Trial-level eligibility assessment of 2026-12-08 (rules: 04_fulltext/nma_eligibility.md; trial and its "
         "reports: 04_fulltext/trials_for_fulltext.csv; decision: 05_extraction/extractor_1/arms.csv and "
         "extractor_2/arms.csv, column nma_eligible)")

# trial in trials_for_fulltext.csv -> (trial in extractor_1/arms.csv and table S2, trial in extractor_2/arms.csv)
ALIAS = {
    "LiJJ202540049447": ("LiJJ2025 (SHR-A1811)", "SHR-A1811 trial (LiJJ 2025)"),
    "LiJ202642690668": ("LiJ2026 (anbenitamab)", "Anbenitamab/HB1801 (LiJ 2026)"),
    "HuangJ202641556040": ("HuangJ2026 (TPPy)", "HuangJ2026 (TPPy)"),
    "MaL202643131958": ("MaL2026 (disitamab vedotin)", "MaL2026 (DV+P +/- toripalimab)"),
    "SwainSM202236291835": ("SwainSM2022 (pooled)", "Swain pooled analysis"),
    "YuX202453": ("YuX2024 (PTC-guided)", "YuX2024 (PTC-guided, NCT05103293)"),
    "TOUCH": ("TOUCH", "TOUCH (IBCSG 55-17)"),
    "WSG-ADAPT": ("WSG-ADAPT (imaging companions)", "WSG-ADAPT (imaging substudies)"),
    # extractor 1 has no row for the two pooled companion analyses; table S2 lists them
    "WSG-ADAPT-TP; ADAPT-HER2+/HR-; TP-II": ("WSG-ADAPT-TP; ADAPT-HER2+/HR-; TP-II (pooled analysis)",
                                               "WSG pooled (ADAPT-TP, ADAPT-HER2+/HR-, TP-II)"),
    "TRYPHAENA; NeoSphere": ("TRYPHAENA; NeoSphere (secondary analysis)", "TRYPHAENA; NeoSphere (PMRT pooled)"),
}

# Reason category of table S2 -> exclusion code of ma-screening-quality/references/screening-labels.md.
# The code list has no entry for "not eligible for this network", so each is the nearest one; the reason says so.
CODE = {
    "Biosimilar or administration route": ("C1", "nearest code (wrong comparator): the trial compares a biosimilar or a "
                                                 "route of administration within one node, not two network nodes"),
    "All arms in one node": ("C1", "nearest code (wrong comparator): no comparison between two network nodes"),
    "Only one arm maps to a node": ("I1", "nearest code (wrong intervention): the other arm is a regimen outside the "
                                          "network nodes, so no within-network comparison remains"),
    "No arm maps to a node": ("I1", "nearest code (wrong intervention): no arm is a regimen of the network"),
    "Model based pCR estimates only": ("O1", "no observed per-arm pCR counts"),
    "Pooled or secondary analysis": ("S1", "nearest code (the list has none for a pooled or secondary analysis that is "
                                           "not a trial report; S1 covers reviews and meta-analyses)"),
}


def read(path):
    with open(P / path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def uniq(values):
    return "; ".join(dict.fromkeys(v.strip() for v in values if v and v.strip() and v.strip() != "see above"))


def main():
    id_map = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    new_to_old = {new: old for per_round in id_map.values() for new, old in per_round.items()}

    old_trial = {}
    for row in read("04_fulltext/trials_for_fulltext.csv"):
        for item in row["records"].split("; "):
            old_trial[item.split(" (")[0].strip()] = row["trial"]
    advanced = {r["record_id"]: r for r in read("03_screening/round-01/advance_to_fulltext.csv")}
    assert set(advanced) == set(old_trial) and len(advanced) == 77
    screened = {r["record_id"]: r for r in read("03_screening/round-01/screening_final.csv")}
    e1, e2 = read("05_extraction/extractor_1/arms.csv"), read("05_extraction/extractor_2/arms.csv")
    table_s2 = {r["trial"]: r for r in read("07_manuscript/supplementary/table_s2_excluded_studies.csv")}
    in_network = {r["trial"] for r in read("05_extraction/arms_final.csv")}  # 14 trials

    def trial_decision(trial):
        """(decision, code, reason) of a first-run trial, from the extractors' rows and table S2."""
        n1, n2 = ALIAS.get(trial, (trial, trial))
        rows1, rows2 = [r for r in e1 if r["trial"] == n1], [r for r in e2 if r["trial"] == n2]
        assert rows2, trial
        nodes = uniq(r["node"] for r in rows1 + rows2 if r["nma_eligible"] == "yes")
        read_by = (f" Sources the extractors read for this trial (column pmid_source): extractor 1 "
                   f"'{uniq(r['pmid_source'] for r in rows1) or 'no row'}'; extractor 2 '{uniq(r['pmid_source'] for r in rows2)}'.")
        if any(r["nma_eligible"] == "yes" for r in rows1 + rows2):
            assert n1 in in_network or n2 in in_network or trial in in_network or "SHR-A1811" in n1, trial
            return "include", "", (f"{FIRST}: trial '{trial}' is eligible for the network; its arms map to the "
                                   f"nodes {nodes} and it is one of the 14 trials of 05_extraction/arms_final.csv." + read_by)
        if trial == "I-SPY2.2":
            return "include", "", (
                "Included under eligibility Part 2 (c), a prospective study of neoadjuvant T-DXd with pCR, for the "
                "narrative synthesis outside the network (05_extraction/rob_and_tdxd/tdxd_evidence.md, sections 2 "
                "and 4; 07_manuscript/supplementary/table_s2_excluded_studies.csv: 'HER2 negative population "
                "(narrative summary)'). Not eligible for the network: both extractors recorded nma_eligible=no "
                f"('{uniq(r['exclusion_reason'] for r in rows1 + rows2)}')." + read_by)
        s2 = table_s2[n1]
        code, note = CODE[s2["category"]]
        said1 = uniq(r["exclusion_reason"] for r in rows1) or "no row (see table S2)"
        return "exclude", code, (
            f"{FIRST}: trial '{trial}' is not eligible, nma_eligible=no. Reason recorded by extractor 1: '{said1}'; "
            f"by extractor 2: '{uniq(r['exclusion_reason'] for r in rows2)}'. First-run reason category "
            f"(07_manuscript/supplementary/table_s2_excluded_studies.csv): '{s2['category']}'"
            + (f", detail '{s2['detail']}'" if s2["detail"] not in said1 else "") + f". Code {code}: {note}." + read_by)

    with open(FT, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fields, rows = list(reader.fieldnames), list(reader)
    with open(MAN, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        man_fields, manifest = list(reader.fieldnames), list(reader)
    status = {m["record_id"]: m["retrieval_status"] for m in manifest}

    done = {"first-run trial decision": 0, "first-run title/abstract exclusion": 0, "full text read now": 0}
    for row in rows:
        rid = row["record_id"]
        votes = [row["FT_Reviewer1_Decision"], row["FT_Reviewer2_Decision"]]
        codes = {row[f"FT_Reviewer{n}_Reason"].partition(":")[0] for n in (1, 2)}
        if status.get(rid) in {"unavailable", "registry_only", "pdf_invalid"} or votes == ["include"] * 2 \
                or (votes == ["exclude"] * 2 and len(codes) == 1):
            continue  # not retrieved, or both reviewers agreed on the full text
        old = new_to_old.get(rid)
        source = f"Report {rid}" + (f" (first-run record {old})" if old and old != rid else "") + ". "
        if old in advanced:
            decision, code, reason = trial_decision(old_trial[old])
            role = advanced[old]["category"]
            reason += f" This report's category at first-run screening: {role} (03_screening/round-01/advance_to_fulltext.csv)."
            if votes == ["exclude"] * 2:
                reason += (" Both AI reviewers read the retrieved PDF and excluded it, with different codes "
                           "(FT_Reviewer1_Reason, FT_Reviewer2_Reason); the code of the first-run reason is kept.")
                who = ("Adjudicated 2026-12-30 by an AI agent, no person; the project is in draft mode (DRAFT_MODE.md).")
            else:
                who = AGENT
            done["first-run trial decision"] += 1
        elif rid == "GionM202450":
            # the one report whose full text was retrieved and on which the two AI reviewers differ
            first = screened[old]
            decision, code = "include", ""
            reason = (
                "Companion report of PHERGain, a trial of the network (05_extraction/arms_final.csv), so included "
                "under eligibility Part 2 (b); it is linked to PHERGain in 05_extraction/study_map.csv and no number "
                "was extracted from it. Evidence: the retrieved full text (04_fulltext/pdf/GionM202450.pdf, a "
                "Research Square preprint), Methods, 'Patients and clinical data': 'retrospectively performed in a "
                "cohort of 41 patients from group A of the PHERGain trial' (NCT03161353). AI reviewer 1 included it "
                "on the full text; AI reviewer 2 answered unclear only because the text does not say whether "
                "PHERGain is in the network. This differs from the first run, which excluded the record at "
                f"title/abstract: reviewer A '{first['reason_A']}', reviewer B include '{first['reason_B']}', "
                f"resolution '{first['resolution']}' (03_screening/round-01/screening_final.csv); the full text was "
                "not read then. A person should confirm this decision.")
            who = "Adjudicated 2026-12-30 by an AI agent that read the PDF text, no person; the project is in draft mode (DRAFT_MODE.md)."
            done["full text read now"] += 1
        else:
            # advanced now (a reviewer conflict resolves to the more inclusive decision), excluded in the first run
            first = screened[old]
            assert first["final"] == "exclude" and first["resolution"], rid
            decision, code = "exclude", "O1"
            reason = (
                "Excluded at title/abstract in the first run (03_screening/round-01/screening_final.csv): reviewer A "
                f"{first['decision_A']} '{first['reason_A']}', reviewer B {first['decision_B']} '{first['reason_B']}', "
                f"resolution '{first['resolution']}'. It reached full text in the rerun only because a reviewer "
                "conflict now resolves to the more inclusive decision; its full text was not retrieved. Code O1: nearest code (no per-arm pCR "
                "reported); the parent trial" + (f" ({first['trial']})" if first["trial"] else "")
                + " is not in the network.")
            who = ("Copied 2026-12-30 by an AI agent from the first run's screening record (two AI reviewers and an AI "
                   "adjudicator reading the title and abstract), no person; the project is in draft mode (DRAFT_MODE.md).")
            done["first-run title/abstract exclusion"] += 1
        row["FT_Adjudicated_Decision"] = decision
        row["FT_Adjudication_Code"] = code
        row["FT_Adjudication_Reason"] = source + reason + " " + who

    # TALENT: found in ClinicalTrials.gov, not in the database search (04_fulltext/other_sources.csv)
    talent = "NCT04553770"
    registry = "05_extraction/rob_and_tdxd/registry/NCT04553770.json"
    title = json.loads((P / registry).read_text(encoding="utf-8"))["protocolSection"]["identificationModule"]["officialTitle"]
    if talent not in status:
        manifest.append({**dict.fromkeys(man_fields, ""), "record_id": talent, "nctid": talent, "title": title,
                         "file_path": registry, "retrieval_status": "registry_only", "data_source": "registry",
                         "needs_pdf": "FALSE",
                         "access_notes": "TALENT (TRIO-US B-12): no journal publication; the report is the "
                                         "ClinicalTrials.gov record, saved 2026-12-08 at file_path"})
        rows.append({**dict.fromkeys(fields, ""), "record_id": talent, "title": title})
    for row in rows:
        if row["record_id"] == talent:
            row["FT_Adjudicated_Decision"], row["FT_Adjudication_Code"] = "include", ""
            row["FT_Adjudication_Reason"] = (
                "TALENT (TRIO-US B-12), ClinicalTrials.gov NCT04553770. Included under eligibility Part 2 (c), a "
                "prospective study of neoadjuvant T-DXd with pCR, for the narrative synthesis outside the network. "
                "Evidence: 05_extraction/rob_and_tdxd/tdxd_evidence.md, sections 3 and 4 (registry record saved in "
                f"{registry}; the registry has no posted results, pCR was read from an AACR press release of 7 Dec "
                "2022 and an ASCO Post meeting report of Oct 2026, neither peer reviewed); 06_analysis/"
                "prisma_spec.yaml counts it as the one record from ClinicalTrials.gov. Adjudicated 2026-12-30 by an "
                "AI agent from the first run's evidence summary; the project is in draft mode (DRAFT_MODE.md).")
    with open(P / "04_fulltext/other_sources.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["record_id", "source"])
        writer.writerow([talent, "ClinicalTrials.gov search of 2026-12-08, cond=breast cancer, intr=trastuzumab "
                                 "deruxtecan (search log in 05_extraction/rob_and_tdxd/tdxd_evidence.md)"])

    for path, names, data in ((FT, fields, rows), (MAN, man_fields, manifest)):
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=names)
            writer.writeheader()
            writer.writerows(data)
    with open(P / "04_fulltext/record_id_map.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["round", "record_id", "first_run_record_id", "first_run_trial"])
        for rnd, per_round in id_map.items():
            for new, old in per_round.items():
                if new in status:
                    writer.writerow([rnd, new, old or "", old_trial.get(old, "")])
    print(done)


if __name__ == "__main__":
    main()
