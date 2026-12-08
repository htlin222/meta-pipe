"""Assemble 07_manuscript/supplementary/ and 08_reviews/grade_summary.csv from existing outputs (no new numbers)."""
import json, shutil
import pandas as pd
from pathlib import Path
P = Path(__file__).resolve().parent.parent
S = P / '07_manuscript/supplementary'; S.mkdir(exist_ok=True)
cp = lambda src, dst: shutil.copy(P / src, S / dst)

q = [f"## {r}\n\n```\n{(P / f'02_search/{r}/queries.txt').read_text()}```\n" for r in ('round-01', 'round-02')]
(S / 'table_s1_search_strategies.md').write_text('# Table S1. Search strategies (run 2026-12-08)\n\n' + '\n'.join(q))

a = pd.read_csv(P / '05_extraction/extractor_1/arms.csv')
ex = a[a.nma_eligible.astype(str).str.lower() != 'yes'].groupby('trial').exclusion_reason.first().reset_index()
ex.to_csv(S / 'table_s2_excluded_studies.csv', index=False)
cp('05_extraction/rob_and_tdxd/study_characteristics.csv', 'table_s3_study_characteristics.csv')
cp('05_extraction/rob_and_tdxd/rob2.csv', 'table_s4_risk_of_bias.csv')
cp('06_analysis/figures/rob2_traffic_light.png', 'figure_s1_rob_summary.png')
cp('06_analysis/nmakit/figures/figS3_funnel.png', 'figure_s2_funnel_plot.png')
cp('06_analysis/figures/sensitivity_forest.png', 'figure_s3_sensitivity.png')
cp('05_extraction/arms_final.csv', 'table_s5_arm_level_data.csv')
g = json.loads((P / '06_analysis/nmakit/summary.json').read_text())['geometry']
pd.DataFrame([g]).to_csv(S / 'table_s6_network_geometry.csv', index=False)
cp('06_analysis/tables/bayes_league_main.csv', 'table_s7_league_table.csv')
cp('06_analysis/tables/bayes_sucra_main.csv', 'table_s8_rankings.csv')
cp('06_analysis/tables/sensitivity_summary.csv', 'table_s9_sensitivity.csv')
cp('06_analysis/nmakit/figures/fig1_network.png', 'figure_s4_network_graph.png')
cp('06_analysis/figures/bayes_rankogram_main.png', 'figure_s5_rankograms.png')

c = pd.read_csv(P / '06_analysis/nmakit/tables/cinema_preassessment.csv')
dom = ['within_study_bias', 'imprecision', 'heterogeneity', 'incoherence']
c['explanation'] = c.apply(lambda r: '; '.join(f"{d.replace('_', ' ')}: {r[d]}" for d in dom if r[d] != 'no concerns') or 'no concerns in assessed domains', axis=1)
out = pd.DataFrame({'outcome': 'pCR (ypT0/is ypN0)', 'comparison': c.comparison, 'estimate_or_95ci': c.estimate.str.replace('–', '-'),
                    'quality_rating': c.confidence.str.upper(), 'explanation': c.explanation + '. Indirectness and reporting bias not rated (automated pre-assessment).',
                    'study_design': 'RCT', 'framework': 'CINeMA (4/6 domains, automated)'})
(P / '08_reviews').mkdir(exist_ok=True)
out.to_csv(P / '08_reviews/grade_summary.csv', index=False)
print(len(list(S.iterdir())), 'supplementary files;', len(out), 'CINeMA rows')
