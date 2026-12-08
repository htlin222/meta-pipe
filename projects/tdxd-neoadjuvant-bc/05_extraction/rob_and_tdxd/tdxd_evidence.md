# Neoadjuvant trastuzumab deruxtecan (T-DXd): evidence summary

Compiled 2026-12-08 for the tdxd-neoadjuvant-bc NMA (Stage 05). Every number below was read during this task from the source cited.
Sources: PubMed abstracts/full texts (PMID given), ClinicalTrials.gov API v2 records (NCT given; JSON saved in `registry/`), and named web pages (news or meeting reports; these are **not peer-reviewed** and are flagged).
Search log: PubMed `(trastuzumab deruxtecan OR T-DXd OR DS-8201) AND (neoadjuvant OR preoperative) AND breast` (88 hits, all titles screened), `deruxtecan[ti] AND neoadjuvant[ti]`, trial-name queries (TALENT, TRUDI, SASCIA, Neo-DAPT, SHAMROCK, ARIADNE, NCT numbers); ClinicalTrials.gov `cond=breast cancer, intr=trastuzumab deruxtecan` (185 records; all neoadjuvant/early ones listed below); web searches for TALENT, TRUDI, SHAMROCK and real-world neoadjuvant T-DXd cohorts.

---

## 1. DESTINY-Breast11 (NCT05113251), HER2-positive, the only randomised phase III data

**Sources:** Harbeck et al., Ann Oncol 2026, PMID 41130363 (abstract; publisher full text returned HTTP 403); ClinicalTrials.gov NCT05113251 results (posted 2026-06-09); Targeted Oncology news report (targetedonc.com, 19 Oct 2025, ESMO 2025 presentation); sponsor press release on BioSpace (Oct 2025); EMJ ESMO 2026 symposium report (emjreviews.com).

**Design.** Open-label, phase III, 147 sites in 18 countries. Adults with high-risk HER2+ EBC (>=cT3 cN0 or cT0-4 cN1-3, inflammatory included per registry) were randomised 1:1:1 by IRT (registry) to:
- **Arm A:** T-DXd 5.4 mg/kg q3w x8.
- **Arm B:** T-DXd x4 then paclitaxel 80 mg/m2 weekly + trastuzumab + pertuzumab (THP) x4.
- **Arm C:** dose-dense doxorubicin 60 mg/m2 + cyclophosphamide 600 mg/m2 q2w x4 then THP x4.

The primary endpoint was pCR (ypT0/is ypN0) in the ITT population. The registry states that pCR was assessed **by central evaluation**. Randomised: A 286, B 321, C 320 (927).
- Enrolment dates differ by source. The abstract says "between 25 October 2021 and 12 March 2025". The registry says patients were randomised "up until 24th April 2024", and 12 March 2025 is the pCR data cut-off. **Use the registry dates.**

**Why the T-DXd-alone arm closed.**
- Abstract (PMID 41130363): enrolment "closed early following the Independent Data Monitoring Committee recommendation".
- Sponsor release (BioSpace): the recommendation "was based on multiple factors including a lower pCR rate" and "low likelihood that ENHERTU alone would be superior to ddAC-THP". It "was not related to safety".
- A web-search summary of the sponsor release also listed "the timing of surgery" as a factor. I could not open the original BusinessWire page (403), so this third reason is unverified.
- Targeted Oncology: the arm "was closed in March 2024".

**Efficacy (pCR, ITT).**

| Arm | N | pCR n (%) | Source |
|---|---|---|---|
| A T-DXd x8 | 286 | 123 (43.0%) | PMID 41130363; registry 43.01% |
| B T-DXd-THP | 321 | 216 (67.3%) | PMID 41130363; registry 67.29% |
| C ddAC-THP | 320 | 180 (56.3%) | PMID 41130363; registry 56.25% |

- **B vs C:** difference 11.2% (95% CI 4.0-18.3), P = 0.003.
  - HR+: 145/236 (61.4%) vs 123/235 (52.3%), difference 9.1% (0.2-17.9).
  - HR-: 69/83 (83.1%) vs 57/85 (67.1%), difference 16.1% (3.0-28.8).
  - Source: PMID 41130363.
- **A vs C:** Miettinen-Nurminen difference -13.18% (-20.84 to -5.41), P = 0.001. Source: registry.
- **Arm A supplementary analysis:** pCR 51.4% in a "prespecified supplementary analysis" (Targeted Oncology). The definition of this analysis was not available to me.
- **Other response data (EMJ ESMO 2026 report):**
  - Nodal pCR: 82.2% (B) vs 73.3% (C).
  - Mid-treatment ORR after 4 cycles: 77.3% (T-DXd) vs 50.8% (ddAC).
  - End-of-treatment ORR: 92.9% vs 87.2%.

**EFS (immature).**
- B vs C: HR 0.56 (95% CI 0.26-1.17) at 4.5% maturity (PMID 41130363).
- A vs C: HR 0.82 (0.41-1.62) (Targeted Oncology).
- The registry lists the final EFS analysis for about April 2027. No median follow-up was given in any source I read.

**Safety (safety set: A 283, B 320, C 312 per registry).**

| | A T-DXd | B T-DXd-THP | C ddAC-THP | Source |
|---|---|---|---|---|
| Grade >=3 AE | 22.6% (64) | 37.5% (120) | 55.8% (174) | PMID 41130363 |
| Serious AE | 10.2% (29) | 10.6% (34) | 20.2% (63) | PMID 41130363; registry 29/283, 34/320, 63/312 |
| LV dysfunction, all grade | 0.7% (2) | 1.3% (4) | 6.1% (19) | PMID 41130363 |
| LV dysfunction, grade >=3 | all grade 1-2 | 0.3% | 1.9% | Targeted Oncology |
| Adjudicated drug-related ILD/pneumonitis, all grade | 4.9% (14) | 4.4% (14) | 5.1% (16) | PMID 41130363 |
| ILD grade >=3 | 0 (all grade 1-2) | 0.6% | 1.9% | Targeted Oncology |
| ILD grade 5 | 0 | 1 (0.3%) | 1 (0.3%) | Targeted Oncology; BioSpace ("one grade 5 ILD event in each arm") |
| Treatment-related deaths | 0 | 1 (0.3%) | 2 (0.6%) | PMID 41130363 |
| All-cause deaths at pCR DCO (randomised) | 8/286 | 3/321 | 9/320 | registry |

Registry serious-event terms (A / B / C):
- Interstitial lung disease: 2 / 0 / 2.
- Pneumonitis: 1 / 4 / 7.

**Critiques and regulatory status.**
- Conforti et al., Eur J Cancer 2026 (PMID 42142430), question the primary endpoint choice, the sample-size calculation, "potential source of bias" and post-recurrence therapy. They conclude that the evidence is not yet sufficient for a new standard of care. Only the abstract was read.
- Reviews (PMIDs 42596749, 42715513) report FDA approval of the DB11 indication in 2026. Odzer & Tarantino (PMID 42596749) give May 2026.

---

## 2. I-SPY2.2: rilvegostomig + T-DXd (RT-DXd), HER2-negative (ERBB2-low/ultralow, IHC 0-2+)

**Sources:** O'Sullivan et al., JAMA Oncol 2026, PMID 42911610 (abstract and PMC13691915 full text). Also ASCO 2026 LBA514 (DOI 10.1200/JCO.2026.44.17_suppl.LBA514, in the screening set).

**Design.**
- Phase 2 sequential multiple-assignment adaptive trial (SMART) at 30 US sites, for high-risk stage II/III ERBB2-negative EBC.
- Patients were first randomised 2:1 to the experimental track or a concurrent control. Block A was then assigned by simple randomisation.
- Block A was rilvegostomig 750 mg + T-DXd 5.4 mg/kg q3w for up to 4 cycles. It was followed by response-guided block B (taxane +/- immunotherapy) and block C (AC +/- immunotherapy).
- The RT-DXd arm was open from 22 May 2024 to 14 May 2025.

**Efficacy.**
- 108 patients were randomised to RT-DXd and 105 were treated. 88 were randomised to control, with 77 evaluable.
- 21 patients reached pCR after block A alone (21/105 = 20.0%, raw count; my calculation).
- Modelled block-A pCR rates:
  - Immune-positive: 54%. HR+/immune-positive 57% (95% CI 35-78); HR-/immune-positive 52% (32-71). The arm graduated in these subtypes.
  - Immune-negative: HR+ 3% (0-7); HR- 8% (2-21).
  - Receptor subtypes, where it did not graduate: HR+/HER2- 16% (9-24); TNBC 33% (20-46).
- Raw block-A pCR by subtype: HR+/immune-negative 0/47; HR-/immune-negative 0/11.
- Across all blocks, pCR was similar to control:
  - HR+/immune-positive: 67% vs 65%.
  - HR-/immune-positive: 72% vs 70%.
  - Among immune-positive patients with pCR, 62% needed only block A and 97% avoided anthracyclines.

**Safety.**
- The abstract reports ILD in 13/105 (12.4%), including 1 grade 3 event.
- The full text reports ILD in 14 participants (13%), 13 (12%) of them during block A, all resolved. The full-text discussion uses 13.3% when comparing with DB11's 4.9%.
- Enrolment was paused twice for ILD review.
- Pulmonary embolism SAE 3/105 (2.9%).
- Grade >=3 AE across all blocks: 40 (38.1%), including 1 grade 5 sepsis.

**Relevance to the NMA:** HER2-negative population, so not eligible for the HER2+ network (nma_eligibility.md).

---

## 3. Other neoadjuvant T-DXd studies: search results

| Study | Registry | Population | Status, results found |
|---|---|---|---|
| **TALENT** (TRIO-US B-12) | NCT04553770 (registry: "Recruiting", est. N 88, primary completion 2026-12-31) | HR+/HER2-low, early stage | **No PubMed publication.** SABCS 2022 interim (AACR press release, 7 Dec 2022, cut-off 10/05/2022): T-DXd alone pCR 1/19 (5.3%); T-DXd + anastrozole 0 pCR (denominator not stated); ORR 75% vs 63%; one grade 2 ILD. ESMO 2026 LBA23 final (ASCO Post report, Oct 2026): arm A T-DXd N=46, pCR 7%; arm B T-DXd + anastrozole N=29, pCR 3%; arm C (non-randomised) T-DXd x4 -> docetaxel/cyclophosphamide x4, N=58, pCR 9%; ORR 62/66/72%; 3 grade 2 ILD; 1 death in arm A (GI toxicity and myocardial infarction). The prespecified success threshold (pCR >10%) was reportedly not met (web-search summary). Cancer Discov news (PMID 36484540) notes the SABCS report only qualitatively. |
| **SHAMROCK** | NCT05710666 (Active, not recruiting; **actual enrolment 11**; registry last updated 2024-08) | HER2+ stage II-III, T-DXd up to 6 cycles with RDI/imaging-guided de-escalation | Protocol only (Dowling et al., BMC Cancer 2024, PMID 38233810). No results found in PubMed, the registry or the web. |
| **TRUDI** | NCT05795101 (Recruiting, est. N 63, primary completion 2027-12) | Stage III inflammatory BC, HER2+ cohort and HER2-low cohort; T-DXd + durvalumab x8 | No results found. |
| **ARIADNE** | NCT05900206 (Recruiting, N 370) | HER2+; T-DXd x3 vs TCHP/PCHP x3, then PAM50-guided | Protocol only (Matikas et al., BMJ Open 2025, PMID 40866060). No results. |
| **EXTEND** | NCT06548178 (Not yet recruiting per last update 2024-08) | Medium-risk HER2+; T-DXd x6 vs docetaxel + HP x6 | No results. |
| **WSG ADAPT-HER2-IV** | NCT05704829 (Recruiting, N 702) | HER2+; T-DXd 12 or 18 weeks vs paclitaxel- or docetaxel-carboplatin + HP | No results. |
| **SASCIA** | NCT04595565 | HER2-negative, post-neoadjuvant | Not a T-DXd trial: the registry interventions are sacituzumab govitecan vs capecitabine/platinum. Excluded. |
| **Neo-DAPT** | none found | n/a | No record in PubMed (`Neo-DAPT[tiab]`) or ClinicalTrials.gov. Could not be identified. |
| Others on ClinicalTrials.gov, no results | NCT06733233, NCT07416253, NCT07527806, NCT07950007, NCT05868226 (PRE-ISPY) | various | Not yet recruiting or recruiting. |

**Retrospective / real-world cohorts:** none found with pCR after neoadjuvant T-DXd in breast cancer (PubMed and web searches).
- PMID 42811741 (ER >=50% and "ADC resistance") is an in-silico prediction in a cohort treated with chemotherapy + HP. No patient received T-DXd.
- NeoART (PMID 42213641) is in oesophagogastric cancer, so it is out of scope.

---

## 4. Single-arm pCR results for neoadjuvant T-DXd-containing regimens

These are per-arm data, including arms from randomised trials, for descriptive use only.

| Study | HER2 status | Regimen | N | pCR n (%) | pCR definition | Source |
|---|---|---|---|---|---|---|
| DESTINY-Breast11 arm A | HER2+ (high risk) | T-DXd 5.4 mg/kg q3w x8 | 286 | 123 (43.0%); 51.4% in prespecified supplementary analysis | ypT0/is ypN0, central, ITT | PMID 41130363; NCT05113251 results; supplementary figure from Targeted Oncology |
| DESTINY-Breast11 arm B | HER2+ (high risk) | T-DXd x4 -> THP x4 | 321 | 216 (67.3%) | ypT0/is ypN0, central, ITT | PMID 41130363; NCT05113251 results |
| I-SPY2.2 RT-DXd, block A only | HER2-negative (IHC 0-2+, ISH-) | rilvegostomig 750 mg + T-DXd 5.4 mg/kg q3w <=4 | 105 treated (108 randomised) | 21 (20.0%) after block A; modelled 54% in immune-positive | RCB 0 | PMID 42911610 |
| TALENT arm A (interim, SABCS 2022) | HR+/HER2-low | T-DXd alone | 19 | 1 (5.3%) | pCR, primary endpoint (definition not given in release) | AACR press release, 7 Dec 2022 (not peer-reviewed) |
| TALENT arm B (interim, SABCS 2022) | HR+/HER2-low | T-DXd + anastrozole | NR | 0 (0%) | pCR, primary endpoint (definition not given in release) | AACR press release, 7 Dec 2022 |
| TALENT arm A (final, ESMO 2026 LBA23) | HR+/HER2-low | T-DXd alone | 46 | 7% (n NR) | RCB 0 | ASCO Post, Oct 2026 (meeting report) |
| TALENT arm B (final) | HR+/HER2-low | T-DXd + anastrozole | 29 | 3% (n NR) | RCB 0 | ASCO Post, Oct 2026 |
| TALENT arm C (final, non-randomised) | HR+/HER2-low | T-DXd x4 -> docetaxel + cyclophosphamide x4 | 58 | 9% (n NR) | RCB 0 | ASCO Post, Oct 2026 |

No pCR results were found for SHAMROCK, TRUDI, ARIADNE, EXTEND or ADAPT-HER2-IV, or in any retrospective cohort.

## 5. Implications for the NMA

- DESTINY-Breast11 is the only source for the TDXd_THP and TDXd nodes. Both connect to the network only through A_HP (ddAC-THP).
- The TDXd vs A_HP comparison has extra risk of bias: the arm closed early and later controls were non-concurrent (see rob2.csv).
- The DB11 primary analysis used ITT, so the 43.0% (123/286) arm A figure should be used. The 51.4% supplementary figure should not.
- No other HER2+ RCT of neoadjuvant T-DXd has reported results as of this search.
- LiJJ2025 tests SHR-A1811 (trastuzumab rezetecan), a different ADC, and maps to the SHRA1811 node, not to T-DXd.
