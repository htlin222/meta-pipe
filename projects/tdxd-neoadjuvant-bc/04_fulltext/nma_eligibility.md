# Stage 04b — full-text / NMA eligibility rules (pCR network, HER2-positive)

Unit of analysis = trial (companion reports are linked to their parent and used only for missing data).

## Treatment nodes (regimen classes)
| node | definition |
|---|---|
| TDXd_THP | T-DXd x4 followed by paclitaxel + trastuzumab + pertuzumab x4 (DESTINY-Breast11) |
| TDXd | T-DXd monotherapy x8 |
| A_HP | anthracycline-containing chemotherapy (sequential or concurrent) with trastuzumab + pertuzumab during the taxane/platinum phase (ddAC-THP, EC-THP, FEC-THP, FEC+HP->THP, FEC-HP->PTC-HP) |
| TCbHP | taxane + carboplatin + trastuzumab + pertuzumab, no anthracycline (TCHP, PCbHP, PTC-HP) |
| THP | taxane + trastuzumab + pertuzumab, no anthracycline / platinum |
| TDM1P | T-DM1 + pertuzumab |
| TDM1 | T-DM1 alone (with or without endocrine therapy) |
| HP | trastuzumab + pertuzumab without chemotherapy (with or without endocrine therapy) |
| TH | taxane + trastuzumab (no pertuzumab) |
| TP | docetaxel + pertuzumab (no trastuzumab) |
| SHRA1811 | trastuzumab rezetecan (SHR-A1811) monotherapy |

## Eligible for the NMA
- RCT, HER2-positive stage I-III (incl. inflammatory), arms mapping to >=2 different nodes above, pCR reported per arm.
- Arms that map to no node (adding atezolizumab, palbociclib, pyrotinib, lapatinib, metformin, other investigational agents) are dropped; the trial stays if >=2 of its arms still map to nodes.
- Not eligible: biosimilar or route (IV vs SC) trials, trials where every arm is the same node (e.g. nab- vs sb-paclitaxel, concurrent vs sequential anthracycline), non-randomised arms, HER2-negative trials.
- PET/response-adaptive designs (PHERGain): use the randomised groups as randomised (ITT), map by initial regimen.

## Outcome
- Primary: total pCR ypT0/is ypN0 in the ITT (randomised) population. If only another definition exists, record it and flag it.
- Secondary: breast pCR ypT0/is; grade >=3 AEs; EFS HR where reported.
