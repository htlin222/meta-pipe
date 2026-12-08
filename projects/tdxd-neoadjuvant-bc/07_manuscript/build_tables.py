"""Build manuscript tables (markdown) from analysis outputs. Every number comes from a CSV in 05_extraction/ or 06_analysis/."""
import pandas as pd
from pathlib import Path
P = Path(__file__).resolve().parent.parent
LAB = {'TDXd_THP': 'T-DXd-THP', 'TDXd': 'T-DXd', 'A_HP': 'Anthracycline-THP', 'TCbHP': 'TCbHP', 'THP': 'THP', 'TDM1P': 'T-DM1+P',
       'TDM1': 'T-DM1', 'HP': 'HP (chemotherapy-free)', 'TH': 'TH', 'TP': 'TP', 'SHRA1811': 'SHR-A1811'}
KEY = {'DESTINY-Breast11': 'HarbeckN202641130363', 'NeoSphere': 'GianniL201222153890', 'TRYPHAENA': 'SchneeweissA201323704196',
       'KRISTINE': 'HurvitzSA201829175149', 'TRAIN-2': 'vanRamshorstMS201830413379', 'PREDIX HER2': 'HatschekT202134165503',
       'PHERGain': 'PrezGarcaJM202134019819', 'neoCARHP': 'GaoHF202641576297', 'Neo-peaks (JBCRG20)': 'MasudaN202031953696',
       'WSG-ADAPT-HER2+/HR-': 'NitzUA201728945833', 'WSG-TP-II': 'GluzO202337166817', 'PEONY': 'ShaoZ202031647503',
       'HELEN-006': 'ChenXC202539612919', 'SHR-A1811 (Li 2025)': 'LiJJ202540049447'}
ROB = {'low': 'Low', 'some': 'Some concerns', 'high': 'High'}

def md(df, widths=None):
    """Pipe table. `widths` are relative column widths; long separators make pandoc honour them."""
    cols = list(df.columns)
    widths = widths or [1] * len(cols)
    sep = '|' + '|'.join(':' + '-' * max(3, int(60 * w / sum(widths))) for w in widths) + '|'
    out = ['| ' + ' | '.join(cols) + ' |', sep]
    out += ['| ' + ' | '.join(str(v) for v in r) + ' |' for r in df.itertuples(index=False)]
    return '\n'.join(out)

a = pd.read_csv(P / '05_extraction/arms_final.csv')
sc = pd.read_csv(P / '05_extraction/rob_and_tdxd/study_characteristics.csv')
phase = {r.trial.split(' (')[0]: r.phase for r in sc.itertuples()}
# not in study_characteristics.csv; phase read from the trial abstracts (PMID 31647503, 40049447)
phase.update({'PEONY': 'III', 'SHR-A1811': 'II'})
rows = []
for t, g in a.groupby('trial', sort=False):
    g = g.sort_values('treatment')
    arms = '; '.join(f"{LAB[r.treatment]} {r.event}/{r.n} ({100 * r.event / r.n:.1f}%)" for r in g.itertuples())
    yr = g.study.iloc[0].split()[-1].strip('()') if g.study.iloc[0].split()[-1].strip('()').isdigit() else '2025'
    ph = phase.get(t.split(' (')[0], phase.get(t, ''))
    rows.append({'Trial': f"{t} [@{KEY[t]}]", 'Year': yr, 'Phase': ph, 'Region': g.region.iloc[0],
                 'Arms: pCR events/randomised (%)': arms, 'RoB 2 (pCR)': ROB[g.rob.iloc[0]]})
t1 = pd.DataFrame(rows).sort_values('Year')

fx = pd.read_csv(P / '06_analysis/tables/bayes_or_vs_ref_main.csv')
pi = pd.read_csv(P / '06_analysis/tables/bayes_prediction_main.csv')
pi = pi[pi.comparator == 'Anthracycline-THP'].set_index('contrast')
rk = pd.read_csv(P / '06_analysis/tables/bayes_rank_ci_main.csv').set_index('treatment')
fq = pd.read_csv(P / '06_analysis/nmakit/tables/effects_vs_reference.csv')
RAW = {**LAB, 'HP': 'HP'}  # names as used in the nmakit input
fq['node'] = fq.treatment.map({v: k for k, v in RAW.items()})
cin = pd.read_csv(P / '06_analysis/nmakit/tables/cinema_preassessment.csv')
def conf(n):
    lab = RAW[n]; m = cin[cin.comparison.isin([f'{lab} vs Anthracycline-THP', f'Anthracycline-THP vs {lab}'])]
    return m.confidence.iloc[0] if len(m) else ''
t2 = pd.DataFrame({'Regimen (vs anthracycline-THP)': fx.treatment.map(LAB),
                   'Bayesian OR (95% CrI)': [f"{r.OR:.2f} ({r.OR_lo:.2f} to {r.OR_hi:.2f})" for r in fx.itertuples()],
                   '95% PrI': [f"{pi.loc[LAB[t], 'PrI_lo']:.2f} to {pi.loc[LAB[t], 'PrI_hi']:.2f}" for t in fx.treatment],
                   'SUCRA, %': (100 * fx.SUCRA).round(0).astype(int),
                   'Median rank (95% CrI)': [f"{rk.loc[t, 'median_rank']:.0f} ({rk.loc[t, 'rank_lo']:.0f} to {rk.loc[t, 'rank_hi']:.0f})" for t in fx.treatment],
                   'Frequentist OR (95% CI)': [fq.loc[fq.node == n, 'effect'].iloc[0].replace('–', ' to ').replace(' - ', ' to ') for n in fx.treatment],
                   'Direct trials': [int(fq.loc[fq.node == n, 'k_direct'].iloc[0]) for n in fx.treatment],
                   'Confidence (CINeMA pre-assessment)': [conf(n) for n in fx.treatment]})

s = pd.read_csv(P / '06_analysis/tables/sensitivity_summary.csv')
s['treatment'] = s.treatment.map(LAB); s['OR_CrI'] = s.OR_CrI
t3 = s.pivot(index='analysis', columns='treatment', values='OR_CrI').reindex(s.analysis.unique()).reset_index()
t3.columns = ['Analysis', 'T-DXd alone', 'T-DXd-THP']
t3 = t3.fillna('not estimable (arm excluded)')

ag = (P / '03_screening/round-01/agreement.md').read_text()
Path(P / '07_manuscript/tables.qmd').write_text(f"""
# Tables {{.unnumbered}}

**Table 1 | Characteristics of the randomised trials included in the network meta-analysis of pathological complete response (pCR)**

pCR=ypT0/is ypN0 with intention-to-treat denominators; the two anthracycline containing arms of TRYPHAENA are pooled. RoB 2=revised Cochrane risk of bias tool for randomised trials, for the pCR outcome.

{md(t1, [17, 5, 5, 7, 52, 11])}

{{{{< pagebreak >}}}}

**Table 2 | Network estimates of pathological complete response for each regimen compared with anthracycline based chemotherapy followed by THP**

Bayesian random effects model (primary analysis) and frequentist random effects model (restricted maximum likelihood; sensitivity analysis). An odds ratio (OR) above 1 favours the listed regimen. CI=confidence interval; CrI=credible interval; PrI=prediction interval (expected effect in a new trial); SUCRA=surface under the cumulative ranking curve; rank 1=highest pCR. Confidence ratings are an automated CINeMA pre-assessment covering four of six domains.

{md(t2, [14, 14, 11, 6, 10, 14, 6, 12])}

{{{{< pagebreak >}}}}

**Table 3 | Sensitivity analyses for the two trastuzumab deruxtecan (T-DXd) regimens: odds ratios (95% credible intervals) for pathological complete response compared with anthracycline based chemotherapy followed by THP (Bayesian models)**

ITT=intention to treat.

{md(t3, [44, 28, 28])}
""")
print(t1.to_string()); print(t2.to_string()); print(t3.to_string())
