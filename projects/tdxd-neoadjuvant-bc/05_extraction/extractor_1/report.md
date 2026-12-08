# Extractor 1: dual extraction report (pCR NMA, HER2+ neoadjuvant)

Files: `arms.csv` (90 rows, every randomised arm of all 45 trial entries). There is one extra column, `n_pcr_analysed`, for the denominator the paper actually analysed. `ctgov/`, `dl/` and the scripts hold the raw sources used.
Sources: abstracts in enriched_all.csv; PMC/Europe PMC full texts; ClinicalTrials.gov results API; FDA PERJETA label (openFDA). None of the numbers came from memory.

## NMA-eligible trials (15), node mapping, pCR events/N (ypT0/is ypN0)
| Trial | Arm -> node: events/N (ITT unless noted) |
|---|---|
| DESTINY-Breast11 | TDXd 123/286; TDXd_THP 216/321; A_HP (ddAC-THP) 180/320 (abstract + CT.gov FAS) |
| HELEN-006 | THP (nab-P+HP) 220/332; TCbHP 194/337 (mITT; randomised 343/346) |
| KRISTINE | TDM1P 99/223; TCbHP 123/221 |
| LiJJ 2025 (SHR-A1811) | SHRA1811 55/87; TCbHP (PCbHP) 58/90 (derived from %); the SHR-A1811+pyrotinib arm is dropped |
| Neo-peaks (JBCRG20) | TCbHP 29/51; TDM1P (group C, response-guided) 58/101; group B (TCbHP->T-DM1+P, 37/52) is dropped |
| NeoSphere | TH 23/107; THP 42/107; HP 12/107; TP 17/96 (total pCR from the FDA label; breast pCR 31/49/18/23) |
| PEONY | THP 86/219; TH 24/110 |
| PHERGain | TCbHP 50/71; HP (group B, PET-adapted, mapped by initial regimen) 101/285 |
| PREDIX HER2 | THP 45/99; TDM1 43/98 (evaluable; randomised 103/99) |
| TRAIN-2 | A_HP 141/212; TCbHP 140/206 (evaluable; randomised 219/219) |
| TRYPHAENA | A_HP arm A 41/73 + arm B 41/75 (pooled 82/148); TCbHP 49/77 |
| WSG-ADAPT-HER2+/HR- | HP 33/91 (uncertain); THP 38/42 |
| WSG-TP-II | HP (ET+HP) 23/97; THP 57/101 (pCR-available populations; randomised 100/107) |
| neoCARHP | THP 245/382; TCbHP 253/384 (mITT; randomised 387/387) |

Connectivity: the TDXd and TDXd_THP nodes join the network only through A_HP (DB-11). A_HP links to TCbHP (TRAIN-2, TRYPHAENA), and TCbHP is the hub to THP, TDM1P, SHRA1811 and HP. THP links to TH, TDM1 and HP, and NeoSphere adds TP. All 11 nodes are connected.

## Excluded (reason)
- Route or biosimilar trials: FDChina, FeDeriCa, Immun-HER (SC vs IV); HLX11, P013, PREFER, QL1209, TQB2440 (biosimilar).
- Same node in every arm: GeparSepto (nab- vs sb-paclitaxel), GeparOcto (iddEPC vs PM, both anthracycline+HP, and a mixed HER2-negative population), GeparX (denosumab and schedule factorial), METIS (concurrent vs sequential anthracycline), WSG-ADAPT-TP (both T-DM1 arms are TDM1 once trastuzumab+ET is dropped).
- Only one arm maps to a node: HELEN HER-013 (pyrotinib), HERMET (metformin), HuangJ 2026 (pyrotinib), IMpassion050 (atezolizumab), MUKDEN 06 (ARX788+pyrotinib), TEAL (T-DM1+lapatinib), TOUCH (palbociclib), LiJ 2026 (anbenitamab; the control arm also mixes THP and TCbHP).
- No arm maps to a node: ABCSG-52/ATHENE (atezolizumab in both arms), MaL 2026 (disitamab vedotin), YuX 2024 (assay-guided strategy), neoCARH (EC-TH vs TCH without pertuzumab; neither fits a node as defined).
- I-SPY2: every arm is followed by AC, so TDM1P->AC and TH->AC fit no node. The paper reports only Bayesian model-predicted pCR rates, with no raw counts, and the THP arm was partly non-randomised.
- I-SPY2.2: HER2-negative trial. SwainSM 2022: pooled analysis. WSG-ADAPT imaging papers and SaifiO (TRYPHAENA/NeoSphere radiotherapy): companion reports only.

## Uncertainties / flags for adjudication
1. **DESTINY-Breast11**: the T-DXd-alone arm closed early, so the ddAC-THP arm (320) includes patients randomised after closure. A concurrent-control-only denominator for T-DXd vs ddAC-THP was not found. The Ann Oncol full text returned 403, and CT.gov gives only the full analysis set. Breast pCR is not available.
2. **TRYPHAENA total pCR conflict**: the FDA label gives 56.2/54.7/63.6%, which is 41/73, 41/75, 49/77. The sum, 131/225, matches the JNCI companion's overall pCR of 131 (58.2%). The primary Ann Oncol 2013 paper is paywalled. I saw its values (50.7/45.3/51.9%, about 37/34/40) only as a secondary citation inside the Neo-peaks paper. I used the FDA values; the alternatives are in the notes column.
3. **WSG-ADAPT-HER2+/HR-** HP arm: 36.3% cannot be produced from N=92 (33/92 = 35.9%, 34/92 = 37.0%), while 33/91 gives 36.3%. The full text was not accessible.
4. **PHERGain** arm-level pCR (50/71, 101/285) comes from the HER2DX companion's Table 1 (full-trial columns). It agrees with the primary paper's 86/227 for PET responders. The primary Lancet Oncol paper was not accessible.
5. Events derived from % (not stated as counts): LiJJ 2025 (also no stated pCR definition or analysis population), TRYPHAENA, WSG-TP-II, WSG-ADAPT-HER2+/HR-.
6. Non-ITT denominators: HELEN-006 and neoCARHP (mITT), TRAIN-2 and PREDIX (evaluable), WSG-TP-II (pCR-available). For PREDIX, the randomised counts 103/99 are inferred from the full text: all 4 exclusions were in the standard arm, plus 1 in T-DM1.
7. Response-adaptive arms mapped by initial regimen: PHERGain group B (58 of 285 switched to TCHP) and Neo-peaks group C (21 of 101 switched to FEC; ER+ patients also received endocrine therapy).
8. Neo-peaks pCR is "comprehensive pCR" by central review and allows DCIS, which is equivalent to ypT0/is ypN0.
9. neoCARH (TCH without pertuzumab) could be lumped with the TH node if the team chooses; as the node is defined, I excluded it.
