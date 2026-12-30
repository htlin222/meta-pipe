"""Assemble 07_manuscript/supplementary/ from existing outputs (no new numbers).

Numbering matches figures.qmd: supplementary figures S1-S9 and tables S1-S12.
Confidence ratings (08_reviews/grade_summary.csv) are written by 06_analysis/nma_05_cinema_bayes.R, not here.
"""
import json, shutil
import pandas as pd
from pathlib import Path
P = Path(__file__).resolve().parent.parent
S = P / '07_manuscript/supplementary'
if S.exists():  # rebuild from scratch so stale numbering cannot survive
    shutil.rmtree(S)
S.mkdir()
cp = lambda src, dst: shutil.copy(P / src, S / dst)

q = [f"## {r}\n\n```\n{(P / f'02_search/{r}/queries.txt').read_text()}```\n" for r in ('round-01', 'round-02')]
(S / 'table_s1_search_strategies.md').write_text('# Table S1. Search strategies (run 2026-12-08)\n\n' + '\n'.join(q))

# Table S2: trials or analyses not in the network (31: 30 excluded, I-SPY2.2 narrative), grouped by reason
CAT = {
    'Biosimilar or administration route': ['FDChina', 'FeDeriCa', 'HLX11', 'Immun-HER', 'P013', 'PREFER', 'QL1209', 'TQB2440'],
    'All arms in one node': ['GeparOcto', 'GeparSepto', 'GeparX', 'METIS', 'WSG-ADAPT-TP'],
    'Only one arm maps to a node': ['HELEN HER-013', 'HERMET', 'HuangJ2026 (TPPy)', 'IMpassion050', 'TOUCH',
                                    'LiJ2026 (anbenitamab)', 'MUKDEN 06', 'TEAL'],
    'No arm maps to a node': ['ABCSG-52/ATHENE', 'MaL2026 (disitamab vedotin)', 'YuX2024 (PTC-guided)', 'neoCARH'],
    'Model based pCR estimates only': ['I-SPY2'],
    'HER2 negative population (narrative summary)': ['I-SPY2.2'],
    'Pooled or secondary analysis': ['SwainSM2022 (pooled)', 'WSG-ADAPT (imaging companions)',
                                     'TRYPHAENA; NeoSphere (secondary analysis)', 'WSG-ADAPT-TP; ADAPT-HER2+/HR-; TP-II (pooled analysis)'],
}
a = pd.read_csv(P / '05_extraction/extractor_1/arms.csv')
why = a.groupby('trial').exclusion_reason.first().to_dict()
why['neoCARH'] = ('no pertuzumab in either arm (EC-TH and TCH), so neither arm maps to a node; '
                  'adjudicated as excluded because the nodes require dual HER2 blockade')
rows = [{'trial': t, 'category': c, 'detail': why.get(t, 'companion report of included trials')}
        for c, ts in CAT.items() for t in ts]
t2 = pd.DataFrame(rows)
assert len(t2) == 31, len(t2)
t2.to_csv(S / 'table_s2_excluded_studies.csv', index=False)

cp('05_extraction/rob_and_tdxd/study_characteristics.csv', 'table_s3_study_characteristics.csv')
cp('05_extraction/rob_and_tdxd/rob2.csv', 'table_s4_risk_of_bias.csv')
cp('05_extraction/arms_final.csv', 'table_s5_arm_level_data.csv')
g = json.loads((P / '06_analysis/nmakit/summary.json').read_text())['geometry']
pd.DataFrame([g]).to_csv(S / 'table_s6_network_geometry.csv', index=False)
cp('06_analysis/tables/bayes_league_main.csv', 'table_s7_league_table.csv')
cp('06_analysis/tables/bayes_sucra_main.csv', 'table_s8_rankings.csv')
cp('06_analysis/tables/key_contrasts_sensitivity_wide.csv', 'table_s9_sensitivity.csv')
cp('08_reviews/cinema_bayes.csv', 'table_s10_confidence_cinema.csv')
cp('06_analysis/tables/exchangeability_model_comparison.csv', 'table_s11_exchangeability.csv')
mr = pd.concat([pd.read_csv(P / f'06_analysis/tables/meta_regression_{t}.csv') for t in ('main', 'hub')])
mr.to_csv(S / 'table_s12_meta_regression.csv', index=False)

for n, f in enumerate(['fig2_league.png', 'bayes_rankogram_main.png', 'bayes_nodesplit_main.png', 'figS3_funnel.png',
                       'bayes_trace_main.png', 'exchangeability_arms.png', 'exchangeability_baseline.png',
                       'exchangeability_labbe.png', 'exchangeability_models.png'], 1):
    shutil.copy(P / '07_manuscript/figures' / f, S / f'figure_s{n}_{Path(f).stem}.png')
for f in ('09_qa/prisma_nma_checklist.md', '07_manuscript/supplement/ai_use_disclosure.md'):
    if (P / f).exists():
        shutil.copy(P / f, S / Path(f).name)
print(len(list(S.iterdir())), 'supplementary files')

# rules behind table S10 (moved from the methods for length)
(S / 'table_s10_confidence_rules.md').write_text("""# Table S10 (notes). Rules used to rate confidence (CINeMA domains) in the Bayesian estimates

Rules were set after a first draft that rated the frequentist estimates, and applied identically to all 55 comparisons
(06_analysis/nma_05_cinema_bayes.R). Confidence starts at high and is lowered one level for each domain with some
concerns and two levels for each domain with major concerns.

- **Within-study bias:** risk of bias of each direct comparison (low 1, some concerns 2, high 3; the worse of its two
  arms), weighted by its contribution to the network estimate (netmeta contribution matrix, random effects). Mean below
  1.5 no concerns; up to 2.25 some concerns; above 2.25 major concerns.
- **Imprecision:** range of no clinically important difference odds ratio 0.80 to 1.25 (chosen post hoc; about 55 fewer
  to 53 more pCRs per 1000 at a baseline of 587 per 1000). 95% credible interval spanning both limits: major concerns;
  interval including 1 or crossing one limit: some concerns.
- **Heterogeneity:** some concerns when the 95% prediction interval would change the conclusion drawn from the credible
  interval (it includes 1 while the credible interval does not, or it spans the whole range while the credible interval
  does not).
- **Incoherence:** Bayesian node splitting P<0.05 major concerns, P<0.10 some concerns. Comparisons with no closed loop
  could not be assessed and were not downgraded (global design-by-treatment test P=0.98, with low power).
- **Indirectness:** indirectness of each trial (low 1, some concerns 2; the response adapted trials PHERGain and Neo-peaks
  had some concerns), weighted by its contribution to the network estimate. Mean below 1.5 no concerns, otherwise some concerns.
  Added after the main analysis (06_analysis/nma_07_indirectness.R).
- **Reporting bias:** not rated.
""")
