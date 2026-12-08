"""Build manuscript tables (markdown) from analysis outputs. Every number comes from a CSV in 05_extraction/ or 06_analysis/."""
import pandas as pd
from pathlib import Path
P = Path(__file__).resolve().parent.parent
LAB = {'TDXd_THP': 'T-DXd-THP', 'TDXd': 'T-DXd', 'A_HP': 'Anthracycline-THP', 'TCbHP': 'TCbHP', 'THP': 'THP', 'TDM1P': 'T-DM1+P',
       'TDM1': 'T-DM1', 'HP': 'HP (chemotherapy-free start)', 'TH': 'TH', 'TP': 'TP', 'SHRA1811': 'SHR-A1811'}
KEY = {'DESTINY-Breast11': 'HarbeckN202641130363', 'NeoSphere': 'GianniL201222153890', 'TRYPHAENA': 'SchneeweissA201323704196',
       'KRISTINE': 'HurvitzSA201829175149', 'TRAIN-2': 'vanRamshorstMS201830413379', 'PREDIX HER2': 'HatschekT202134165503',
       'PHERGain': 'PrezGarcaJM202134019819', 'neoCARHP': 'GaoHF202641576297', 'Neo-peaks (JBCRG20)': 'MasudaN202031953696',
       'WSG-ADAPT-HER2+/HR-': 'NitzUA201728945833', 'WSG-TP-II': 'GluzO202337166817', 'PEONY': 'ShaoZ202031647503',
       'HELEN-006': 'ChenXC202539612919', 'SHR-A1811 (Li 2025)': 'LiJJ202540049447'}
# Pathology assessment is given only where the source states it.
# Population, pCR definition and source of the counts per trial, from 05_extraction/extractor_1/arms.csv (notes, source_quote)
# and rob_and_tdxd/study_characteristics.csv. HR+ = hormone receptor positive (% of randomised or analysed patients; NR=not reported).
INFO = {
 'NeoSphere': ('Operable, LA or inflammatory', '47', 'ypT0/is ypN0', 'Label (tpCR)'),
 'TRYPHAENA': ('Operable, LA or inflammatory', '~50', 'ypT0/is ypN0', 'Label (% x ITT N)*'),
 'WSG-ADAPT-HER2+/HR-': ('cT1-4c cN0-3', '0', 'ypT0/is ypN0', 'Abstract (from %)'),
 'KRISTINE': ('Stage II-III', 'NR', 'ypT0/is ypN0; local', 'Abstract'),
 'TRAIN-2': ('Stage II-III', '58', 'ypT0/is ypN0', 'Abstract'),
 'Neo-peaks (JBCRG20)': ('cT1c-3 cN0-1', '59', 'Comprehensive pCR, ypT0/is ypN0; central', 'Full text'),
 'PEONY': ('T2-3 N0-1 or LA', 'NR', 'ypT0/is ypN0; independent review', 'Abstract'),
 'PHERGain': ('Stage I-IIIA', '66', 'ypT0/is ypN0; local', 'Companion paper (HER2DX)'),
 'PREDIX HER2': ('>20 mm and/or N+', '63', 'ypT0/is ypN0', 'Full text'),
 'WSG-TP-II': ('Stage I-III, HR+', '100', 'ypT0/is ypN0; local', 'Full text (from %)'),
 'HELEN-006': ('Stage II-III', 'NR', 'ypT0/is ypN0; mITT', 'Abstract'),
 'SHR-A1811 (Li 2025)': ('Stage II-III', '~45', 'Not stated', 'Abstract (from %)'),
 'DESTINY-Breast11': ('High risk (>=cT3 N0 or N+)', '73', 'ypT0/is ypN0; central', 'Full text, registry'),
 'neoCARHP': ('Stage II-III', '63', 'ypT0/is ypN0; local, mITT', 'Full text'),
}
from decimal import Decimal, ROUND_HALF_UP
pct = lambda e, n: Decimal(100 * e / n).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)  # 180/320 -> 56.3, as published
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
    arms = '; '.join(f"{LAB[r.treatment]} {r.event}/{r.n} ({pct(r.event, r.n)}%)" for r in g.itertuples())
    yr = g.study.iloc[0].split()[-1].strip('()') if g.study.iloc[0].split()[-1].strip('()').isdigit() else '2025'
    ph = phase.get(t.split(' (')[0], phase.get(t, ''))
    st, hr, dfn, src = INFO[t]
    rb = g.rob.map(ROB).unique()
    rob = rb[0] if len(rb) == 1 else '; '.join(f"{ROB[r.rob]} ({LAB[r.treatment]})" for r in g[g.treatment != 'A_HP'].itertuples())
    rows.append({'Trial': f"{t} [@{KEY[t]}]", 'Year': yr, 'Design': f"Phase {ph}, {g.region.iloc[0]}",
                 'Population': st, 'HR+, %': hr, 'pCR definition; pathology': dfn, 'Source of counts': src,
                 'Arms: pCR events/randomised (%)': arms, 'RoB 2 (pCR)': rob})
t1 = pd.DataFrame(rows).sort_values('Year')

fx = pd.read_csv(P / '06_analysis/tables/bayes_or_vs_ref_main.csv')
pi = pd.read_csv(P / '06_analysis/tables/bayes_prediction_main.csv')
pi = pi[pi.comparator == 'Anthracycline-THP'].set_index('contrast')
rk = pd.read_csv(P / '06_analysis/tables/bayes_rank_ci_main.csv').set_index('treatment')
fq = pd.read_csv(P / '06_analysis/nmakit/tables/effects_vs_reference.csv')
RAW = {**LAB, 'HP': 'HP'}  # names as used in the nmakit input
fq['node'] = fq.treatment.map({v: k for k, v in RAW.items()})
su = pd.read_csv(P / '06_analysis/tables/bayes_sucra_main.csv').set_index('treatment')
cb = pd.read_csv(P / '06_analysis/tables/bayes_all_contrasts_main.csv')
cat = pd.read_csv(P / '06_analysis/tables/bayes_grade_categories_main.csv').set_index('contrast')
def cin(n, col):
    m = cb[((cb.t1 == n) & (cb.t2 == 'A_HP')) | ((cb.t1 == 'A_HP') & (cb.t2 == n))]
    if col == 'P':  # posterior probability that the regimen gives more pCR than anthracycline-THP
        r = m.iloc[0]; p = r.P_OR_gt_1 if r.t1 == n else 1 - r.P_OR_gt_1
        return f"{100 * p:.0f}"
    return m[col].iloc[0]
OLD = lambda t: LAB[t].replace(' start', '')  # labels in the older analysis tables
SHORT = {'Not convincingly different from reference': 'Not convincingly different', 'Less effective than reference': 'Less effective',
         'More effective than reference': 'More effective'}
t2 = pd.DataFrame({'Regimen (vs anthracycline-THP)': fx.treatment.map(LAB),
                   'Bayesian OR (95% CrI)': [f"{r.OR:.2f} ({r.OR_lo:.2f} to {r.OR_hi:.2f})" for r in fx.itertuples()],
                   '95% PrI': [f"{pi.loc[OLD(t), 'PrI_lo']:.2f} to {pi.loc[OLD(t), 'PrI_hi']:.2f}" for t in fx.treatment],
                   'P(OR>1), %': [cin(n, 'P') for n in fx.treatment],
                   'SUCRA, %': (100 * fx.SUCRA).round(0).astype(int).astype(str),
                   'Median rank (95% CrI)': [f"{rk.loc[t, 'median_rank']:.0f} ({rk.loc[t, 'rank_lo']:.0f} to {rk.loc[t, 'rank_hi']:.0f})" for t in fx.treatment],
                   'Frequentist OR (95% CI)': [fq.loc[fq.node == n, 'effect'].iloc[0].replace('–', ' to ').replace(' - ', ' to ') for n in fx.treatment],
                   'Direct trials': [str(int(fq.loc[fq.node == n, 'k_direct'].iloc[0])) for n in fx.treatment],
                   'Category (minimally contextualised)': [SHORT[cat.loc[OLD(n), 'category']] for n in fx.treatment],
                   'Confidence (CINeMA, 4/6 domains)': [cin(n, 'confidence') for n in fx.treatment]})
ref = {c: '' for c in t2.columns}
ref.update({'Regimen (vs anthracycline-THP)': 'Anthracycline-THP (reference)', 'Bayesian OR (95% CrI)': '1 (reference)',
            'SUCRA, %': f"{100 * su.loc['A_HP', 'SUCRA']:.0f}",
            'Median rank (95% CrI)': f"{rk.loc['A_HP', 'median_rank']:.0f} ({rk.loc['A_HP', 'rank_lo']:.0f} to {rk.loc['A_HP', 'rank_hi']:.0f})"})
t2 = pd.concat([t2, pd.DataFrame([ref])], ignore_index=True)
t2 = t2.iloc[[*range(5), len(t2) - 1, *range(5, len(t2) - 1)]]

t3 = pd.read_csv(P / '06_analysis/tables/key_contrasts_sensitivity_wide.csv')
t3 = t3.rename(columns={'analysis': 'Analysis', 'n_trials': 'Trials'}).fillna('not estimable (arm excluded)')
t3['Trials'] = t3['Trials'].astype(str)

ag = (P / '03_screening/round-01/agreement.md').read_text()
Path(P / '07_manuscript/tables.qmd').write_text(f"""
::: {{.landscape}}

# Tables {{.unnumbered}}

```{{=typst}}
#set text(size: 8.5pt)
```

**Table 1 | Characteristics of the randomised trials included in the network meta-analysis of pathological complete response (pCR)**

Events are total pCR (ypT0/is ypN0) over the number randomised. Where a trial reported pCR only in a modified intention-to-treat (mITT) or evaluable population, events were placed over randomised denominators, so that patients without an evaluable specimen count as not achieving pCR. The two anthracycline containing arms of TRYPHAENA (concurrent and sequential) are pooled into one arm. Where the source gave only a percentage, events were derived from the percentage and the denominator ("from %"). DESTINY-Breast11 has two RoB 2 judgements because its T-DXd-alone arm closed early, leaving partly non-concurrent controls for that comparison. HR+=hormone receptor positive; LA=locally advanced; Label=pertuzumab prescribing information; N+=node positive; NR=not reported; RoB 2=revised Cochrane risk of bias tool for randomised trials. \\*The primary publication of TRYPHAENA reports lower rates (45.3% and 50.7% for the anthracycline arms, 51.9% for TCbHP), seen by us only as a secondary citation; these were used in a sensitivity analysis (table 3).

{md(t1, [13, 4, 8, 10, 4, 12, 9, 30, 10])}

{{{{< pagebreak >}}}}

**Table 2 | Network estimates of pathological complete response for each regimen compared with anthracycline based chemotherapy followed by THP**

Bayesian random effects model (primary analysis) and frequentist random effects model (restricted maximum likelihood; sensitivity analysis). An odds ratio (OR) above 1 favours the listed regimen. P(OR>1) is the posterior probability that the regimen gives more pCRs than anthracycline-THP. Categories follow the GRADE minimally contextualised approach with the null effect as the threshold. Confidence was rated from the Bayesian estimates on four of the six CINeMA domains (within-study bias, imprecision, heterogeneity, incoherence) with the rules in supplementary table S10; indirectness and reporting bias were not rated. CI=confidence interval; CrI=credible interval; PrI=prediction interval (expected effect in a new trial); SUCRA=surface under the cumulative ranking curve; rank 1=highest pCR. HP (chemotherapy-free start)=trastuzumab and pertuzumab without chemotherapy as the randomised initial treatment, including arms in which non-responders later received chemotherapy.

{md(t2, [13, 12, 9, 5, 5, 9, 12, 4, 12, 9])}

{{{{< pagebreak >}}}}

**Table 3 | Sensitivity analyses: odds ratios (95% credible intervals) for pathological complete response and posterior probability that the odds ratio exceeds 1 (Bayesian models)**

The first column is informed by DESTINY-Breast11 alone, so its point estimate cannot change when other trials are removed or re-coded; only the width of its interval reflects the assumed between-trial heterogeneity. The contrasts with THP and TCbHP are indirect and are the ones that the sensitivity analyses can inform. The analyses with empirical heterogeneity priors (Turner 2015 and 2012), TRYPHAENA publication counts and a separate node for the TRAIN-2 anthracycline arm were added after the primary analysis (post hoc). ITT=intention to treat.

{md(t3, [26, 5, 17, 17, 17, 17])}

:::
""")
print(t1.to_string()); print(t2.to_string()); print(t3.to_string())
