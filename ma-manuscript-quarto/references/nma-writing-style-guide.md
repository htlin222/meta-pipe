# NMA Manuscript Writing-Style Guide (evidence-based)

**Referenced from**: `ma-manuscript-quarto` (Phase 2 drafting and Phase 3 refinement)
**Use when**: rewriting an AI-drafted systematic review + network meta-analysis (NMA) manuscript so that it reads like a
published peer-reviewed article. Most rules also apply to pairwise meta-analyses (differences are flagged **[Pairwise]**).
**Complements**: [academic-writing-style.md](academic-writing-style.md), [style-ama-guide.md](style-ama-guide.md),
[style-no-ai-casual.md](style-no-ai-casual.md). Where a journal's house style conflicts with the AMA guide (for example,
Lancet and BMJ do start sentences with numerals), follow the target journal.

**Evidence base**: 16 open-access SR/NMA articles (2018–2025) retrieved from PubMed/PMC. Full texts were read for 14 of them;
2 (JAMA Oncology, JNCI) were abstract-only because PMC does not release their full text. See the
[Appendix](#appendix-articles-read). Every quoted sentence below was copied from the retrieved text. Bracketed citation
markers (for example "[12]") were removed, `τ^2^` is shown as τ², and "(...)" marks an elision. Nothing else was edited,
including the authors' own grammar slips. Placeholders such as `<intervention>` are the templates to fill in.

---

## 0. Summary of measured style (full texts)

| Feature | What published NMAs actually do |
| --- | --- |
| Sentence length (automated count, 13 full texts) | Median 23–29 words per article (IQR about 17–44). Sentences under 10 words: 2–7% (Lancet, BMJ, eClinicalMedicine) |
| Paragraph length | Median 76–152 words. Discussion paragraphs often run 150–350 words |
| Voice in Methods | First person plural ("We searched…", "We did…", "We used…") dominates in Lancet, BMJ and eClinicalMedicine. Passive voice ("was performed") is used throughout in industry-sponsored or BMC papers (PMID 37612624). Both are acceptable. Pick one and keep it |
| Bullet lists | Almost never. Bullets appeared only for eligibility criteria in Methods (PMID 31826881) and in one BMJ "Principal findings" list of plain full sentences (PMID 31591158). **No bold run-in bullets in any article read** |
| Discussion headings | BMJ: "Principal findings / Strengths and limitations / Comparison with other studies / Implications / Conclusions". Lancet family, BMC, Breast and ESMO Open: un-headed prose paragraphs |
| Limitations | Always prose: one paragraph (or two), with ordinal markers "First, … Second, …" (Lancet/Elsevier) or "Firstly, … Secondly, …" (BMJ) |
| Spelling | British in Lancet, Lancet Oncology, BMJ, ESMO Open ("randomised", "summarise", "favourable"). American in eClinicalMedicine, JAMA, BMC, Breast ("randomized", "summarize") |
| Hedging | "may", "might", "probably", "suggest", "was associated with", "should be interpreted with caution". GRADE-calibrated verbs in the abstract (PMID 39181596) |

---

## 1. Abstract

### Rules

1. **Use the target journal's headings exactly.** Observed formats:
   - *Lancet family* (Lancet, Lancet Oncology, eClinicalMedicine): **Summary**: Background / Methods / Findings /
     Interpretation / Funding (PMIDs 29477251, 35835138, 39181596, 40034565, 41079023).
   - *BMJ*: Objective / Design / Data sources / Eligibility criteria for selecting studies (or Review methods; Study selection;
     Data extraction and synthesis) / Results / Conclusions / Systematic review registration (PMIDs 30409774, 31591158,
     31826881, 40897431, 41355781).
   - *JAMA family*: Key Points (Question / Findings / Meaning) plus Importance / Objective / Data Sources / Study Selection /
     Data Extraction and Synthesis / Main Outcomes and Measures / Results / Conclusions and Relevance (PMID 36862387).
   - *BMC, Breast, ESMO Open, JNCI*: Background / Methods / Results / Conclusions (+ registration) (PMIDs 36265208, 37612624,
     38212842, 32847835, 31187142).
2. **Background** has 2–4 sentences (burden, then gap). In Lancet journals it ends with the aim ("we aimed to…").
3. **Methods** names the design, the databases with the date range, eligibility, outcomes, the effect measure and model, and
   the registration number. The Lancet puts PROSPERO at the end of Methods; BMJ has its own registration heading.
4. **Findings/Results** open with numbers screened → included trials → participants. Then give the primary comparison with
   the effect, interval and (if assessed) certainty. Name the comparator every time.
5. **Give the effect format in full once, then compress.** The first estimate is "OR 3.95; 95% CrI 1.81–9.44". Later
   estimates in the same sentence are "(3.35; 1.89–6.13)".
6. **Interpretation/Conclusions** is 1–3 sentences: hedged, clinically framed, with no new numbers.

### Verbatim examples

- Design sentence: "We did a systematic review and network meta-analysis." (PMID 29477251, Lancet)
- Flow: "We identified 28 552 citations and of these included 522 trials comprising 116 477 participants." (PMID 29477251)
- Effect, Lancet style: "all antidepressants were more effective than placebo, with ORs ranging between 2·13 (95% credible
  interval [CrI] 1·89–2·41) for amitriptyline and 1·37 (1·16–1·63) for reboxetine." (PMID 29477251)
- Effect, oncology NMA style: "Compared with anthracycline- and taxane-based chemotherapy (ChT), PD-1 inhibitor plus platinum
  plus anthracycline- and taxane-based ChT was associated with a significant increased pCR rate (OR 3.95; 95% CrI 1.81–9.44)
  and a higher risk of premature treatment discontinuation (3.25; 1.26–8.29)." (PMID 36265208, Breast)
- Effect + certainty, BMJ style: "Compared with placebo, both first generation (odds ratio 1.51, 95% confidence interval 1.01
  to 2.26; high certainty; pooled incidence 3.2%) and third generation EGFR tyrosine kinase inhibitors (2.18, 1.46 to 3.27;
  high certainty; 9.5%) were associated with increased risks of cardiac adverse events." (PMID 40897431, BMJ)
- GRADE-calibrated verbs: "Zanamivir, oseltamivir, laninamivir, and baloxavir probably achieve important reductions in
  symptomatic influenza in individuals at high risk of severe disease (zanamivir: risk ratio 0·35, 95% CI 0·25–0·50; (...)
  moderate certainty)" (PMID 39181596, Lancet)
- Ranking: "Strategies were ranked according to P score, which is the mean extent of certainty that one management strategy is
  better than another, averaged over all competing strategies." (PMID 31826881, BMJ)
- Conclusion: "These findings suggest an equipoise to how triplet regimens compare with API doublet combinations and provide
  direction for future clinical trials." (PMID 36862387, JAMA Oncology)

### Templates

- `We did a systematic review and network meta-analysis. We searched <databases> from inception to <date>, with no language restrictions, for <design> comparing <interventions> in <population>.`
- `Of <N> records identified, <k> trials (<n> participants) were included.`
- `Compared with <comparator>, <intervention> was associated with <higher/lower> <outcome> (OR <x>; 95% CrI <l>–<u>; <certainty> certainty).`
- `<Intervention> may be the preferred option for <population>; however, <key uncertainty> warrants confirmation in <future trial type>.`

---

## 2. Introduction

### Rules

1. **Length**: usually 2–4 paragraphs and about 300–730 words. Observed: 2 paragraphs (PMIDs 29477251, 36265208); 3
   (38212842, 40034565); 4 (30409774, 31591158, 32847835, 37612624, 40897431, 41355781). eClinicalMedicine (41079023)
   used a single 445-word paragraph.
2. **Flow**: burden or epidemiology → current standard and the range of options → evidence gap (no head-to-head trials,
   earlier reviews outdated or incomplete) → why NMA is the right tool → aim. Each step gets one or two sentences. There is
   no rhetorical build-up.
3. **The gap sentence is specific**: say what is missing (direct comparisons, recent trials, a subgroup or an outcome). Do
   not just say that evidence is "limited".
4. **The aim sentence closes the Introduction.** It uses past tense, "we", and names the design, population, interventions
   and outcomes. Common openers are "Therefore, …", "To better inform clinical practice, …" and "We aimed to…".
5. **Do not state results in the Introduction.** Many published papers do this ("We identified…"), but none of the 14
   full texts did.
6. Lancet journals add a separate "Research in context" panel (Evidence before this study / Added value of this study /
   Implications of all the available evidence). BMJ adds "What is already known on this topic / What this study adds"
   boxes. These are the only places where short summary statements are expected.

### Verbatim examples

- Burden: "Breast cancer is the most commonly diagnosed cancer worldwide and is the fifth leading cause of cancer mortality
  globally and the top cause of cancer death in women." (PMID 36265208)
- Gap: "However, there are concerns about the balance of clinical benefits and harms regarding combination cancer therapy, and
  conclusive evidence of the optimal neoadjuvant treatment option for TNBC is still insufficient." (PMID 36265208)
- Gap: "There is a paucity of evidence on the comparative effectiveness and safety of different treatment methods, and no
  studies to our knowledge have addressed both issues." (PMID 35835138, Lancet Oncology)
- Gap: "Nevertheless, in the absence of direct head-to-head comparisons among an increasing number of available therapeutic
  approaches, treatment decisions are frequently driven by regulatory and reimbursement policies rather than by robust
  comparative evidence." (PMID 41079023)
- Why NMA: "Network meta-analyses of existing datasets make it possible to estimate comparative efficacy, summarise and
  interpret the wider picture of the evidence base, and to understand the relative merits of the multiple interventions."
  (PMID 29477251)
- Aim: "To better inform clinical practice, we performed a systematic review and network meta-analysis of randomized
  controlled trials (RCTs) to estimate the comparative efficacy and acceptability of existing neoadjuvant regimens in early
  TNBC." (PMID 36265208)
- Aim: "Therefore, we conducted a network meta-analysis of all available randomised controlled trials that have compared five
  management strategies for uninvestigated dyspepsia." (PMID 31826881)
- Aim: "We aimed to estimate comparative effects on treatment failure and preterm birth for all CIN treatments, and to explore
  the effect of treatment radicality and excised cone length on the outcomes." (PMID 35835138)

### Templates

- `<Condition> is <burden statement with figure and citation>.`
- `<Standard approach> is the current standard of care; however, <k> <intervention classes> have since been evaluated, and most have not been compared directly in randomised trials.`
- `Previous meta-analyses <limitation: predate trial X / pooled only pairwise comparisons / did not assess outcome Y>.`
- `To better inform clinical practice, we therefore did a systematic review and network meta-analysis of randomised controlled trials to compare the <efficacy and safety> of <interventions> in <population>.`

**[Pairwise]**: replace the "why NMA" step with a justification for pooling (for example, conflicting or underpowered
individual trials). The aim reads "…a systematic review and meta-analysis to estimate the effect of <intervention> versus
<comparator> on <outcome>."

---

## 3. Methods

### Rules

1. **Tense and voice**: always past tense. Use "we" plus an active verb ("We searched", "We did", "We fitted", "We
   ranked"); this is typical of Lancet and BMJ. Consistent passive voice is acceptable for journals such as BMC. Do not
   switch voice within a subsection, and never use present or future tense ("we will").
2. **Open with reporting standard and registration** in a single sentence.
3. **Subsection order** (observed across BMJ, Lancet, BMC and eClinicalMedicine papers):
   Protocol and registration → Search strategy (data sources and searches) → Eligibility criteria / Study selection →
   Data extraction (and risk of bias) → Outcomes → Statistical analysis (data synthesis) → Certainty of evidence →
   Sensitivity/subgroup analyses → Patient and public involvement (BMJ) → Role of the funding source (Lancet).
   Lancet papers compress this into three headings: "Search strategy and selection criteria / Data analysis / Role of
   the funding source" (PMIDs 29477251, 35835138, 39181596).
4. **The statistical analysis paragraph(s) must cover, in this order**: effect measure → framework (Bayesian or frequentist)
   and software with version → fixed vs random effects and how the choice was made → priors (Bayesian) → MCMC details and
   convergence (Bayesian) → heterogeneity → transitivity → inconsistency (global and local) → ranking metric with its
   interpretation → small-study effects → certainty (GRADE or CINeMA).
5. **If a check could not be done, say so and give the reason.** Sparse or star-shaped networks are reported openly
   (PMIDs 37612624, 41079023, 32847835).
6. Name people by initials for duplicate processes in Lancet style ("two reviewers (AA and IK)"). Otherwise write "two
   investigators independently".
7. Define every abbreviation at first use in the main text, even if it was defined in the abstract.

### Verbatim examples

- Registration: "This network meta-analysis (PROSPERO CRD42021264094) was conducted following the PRISMA extension statement
  for network meta-analysis (eTable 1)." (PMID 36265208)
- Registration: "This network meta-analysis was performed following the PRISMA (preferred reporting items for systematic
  reviews and meta-analyses) extension statement for network meta-analysis (supplementary table S1)." (PMID 31591158, BMJ)
- Registration: "This study was conducted in compliance with the Preferred Reporting Items for Systematic Reviews and
  Meta-Analyses extension for Network Meta-Analyses (PRISMA-NMA) guidelines (Supplementary Material), and it was
  prospectively registered in PROSPERO (CRD42024604417)." (PMID 41079023)
- Search: "We searched the Cochrane Central Register of Controlled Trials, CINAHL, Embase, LILACS database, MEDLINE, MEDLINE
  In-Process, PsycINFO, AMED, the UK National Research Register, and PSYNDEX from the date of their inception to Jan 8, 2016,
  with no language restrictions." (PMID 29477251)
- Bayesian model: "We fitted all models in OpenBUGS (version 3.2.2) using the binomial likelihood for dichotomous outcomes,
  uninformative prior distributions for the treatment effects, and a minimally informative prior distribution for the common
  heterogeneity SD." (PMID 29477251)
- MCMC: "For pCR and premature treatment discontinuation, three chains were run for 500,000 iterations, with 250,000 iterations
  discarded as burn-in, at a thinning interval of 10, leaving 25,000 iterations per chain for estimation and inference."
  (PMID 36265208)
- Convergence: "Convergence of models was ensured by visual inspection of three chains and after considering the
  Brooks–Gelman–Rubin diagnostic." (PMID 29477251)
- Model fit: "The model with a lower DIC was considered a significantly better fit to the data when the difference in DIC was
  greater than 5." (PMID 36265208)
- CrI interpretation: "In the presence of minimally informative priors, credible intervals can be interpreted like
  conventional confidence intervals." (PMID 31591158)
- Frequentist model + inconsistency: "We used frequentist random-effects network meta-analyses to estimate the relative effect
  of all interventions, a design-by-treatment interaction model (global test) to assess the coherence assumption for the
  entire network, and node-splitting methods to assess the local incoherence between direct and indirect estimates in every
  closed loop of evidence." (PMID 39181596)
- Inconsistency: "To assess inconsistency (ie, the difference between direct and indirect evidence), we did both a local test
  using back-calculation and a global test using design-by-treatment interaction." (PMID 35835138)
- Transitivity: "The transitivity assumption underlying network meta-analysis was evaluated by comparing the distribution of
  clinical and methodological variables that could act as effect modifiers across treatment comparisons." (PMID 29477251)
- Heterogeneity: "To assess heterogeneity between studies, we compared the estimated τ² using Turner's empirical distribution
  for dichotomous data, and we also compared 95% prediction intervals to 95% CIs (appendix p 15)." (PMID 35835138)
- Ranking: "We ranked treatments according to their P-scores; P-scores took values between zero and one, where a higher
  P-score indicated a better outcome (ie, lower risk of treatment failure or preterm birth)." (PMID 35835138)
- Small-study effects: "We used comparison-adjusted funnel plots to investigate whether results in imprecise trials differ
  from those in more precise trials." (PMID 29477251)
- Certainty (CINeMA): "Certainty of evidence was evaluated using the CINeMA (confidence in network meta-analysis) framework,
  addressing six domains: within study bias, reporting bias, indirectness, imprecision, heterogeneity, and incoherence."
  (PMID 40897431)
- Certainty (GRADE): "Additionally, we assessed the certainty of evidence contributing to network estimates of the main
  outcomes with the Grading of Recommendations Assessment, Development and Evaluation (GRADE) framework." (PMID 29477251)
- Sparse network: "As only one trial connected each treatment in the networks of evidence, between-study heterogeneity could
  not be reliably estimated; therefore, NMA was performed with a fixed-effects assumption." (PMID 37612624)
- Untestable inconsistency: "Although formal testing for inconsistency was not feasible due to the star-shaped structure of
  the network, the assumption of transitivity was assessed by examining the distribution of potential effect modifiers across
  studies." (PMID 41079023)
- Software: "All analyses were performed using R software (version 4.4.2) employing the netmeta (version 2.9.1) and ggplot2
  (version 3.5.1) packages." (PMID 41079023)

### Templates

- `This systematic review and network meta-analysis was reported according to the PRISMA extension statement for network meta-analysis (appendix p <x>) and was registered with PROSPERO (<CRD number>).`
- `We did a Bayesian random-effects network meta-analysis with <non-informative/vague> priors in <software, version>. Three chains were run for <n> iterations after a burn-in of <n>; convergence was assessed with the Brooks–Gelman–Rubin diagnostic and trace plots.`
- `We assessed global inconsistency with the design-by-treatment interaction model and local inconsistency with node splitting.`
- `Treatments were ranked by SUCRA (P-score); because rankings do not account for the magnitude of differences, they were interpreted alongside the effect estimates.`
- `We rated the certainty of evidence with CINeMA (or GRADE for NMA).`

**[Pairwise]**: replace the framework, inconsistency and ranking material with the estimator (for example, REML with the
Hartung–Knapp adjustment), I² and τ², prediction intervals, Egger's test (only with ≥10 studies) and GRADE. For example:
"We applied the Hartung–Knapp–Sidik–Jonkman random-effects model to synthesise the data for pairwise meta-analyses when fewer
than 20 studies included; otherwise, we used the DerSimonian and Laird random-effects model." (PMID 39181596)

---

## 4. Results

### Rules

1. **Order**: study selection → characteristics and risk of bias → network geometry → primary outcome (estimates →
   ranking → heterogeneity/inconsistency → certainty) → secondary outcomes → subgroup, sensitivity and small-study
   analyses → safety. Use subheadings named after outcomes or analyses (BMJ, eClinicalMedicine, BMC). Lancet Results are
   un-headed.
2. **Selection narrative** is one sentence, or two: records → full texts → included trials (participants), with a pointer
   to the flow diagram.
3. **Characteristics are reported as "n (%) of N"** ("243 (47%) of 522 studies").
4. **Name the comparator in every estimate sentence** ("Compared with <reference>, …"). Put the effect estimate in
   parentheses at the end of the clause it supports, never in a separate sentence.
5. **Every result sentence points to a figure, table or appendix page** ("(figure 2)", "(appendix pp 83–84)",
   "(eFig. 3)").
6. **Report null and unfavourable findings in the same register as favourable ones** ("was not associated with improved
   OS (…)").
7. **Rankings come after effect estimates** and are described with the metric value (SUCRA = 0.90; P-score 0.79).
8. **Interpretation belongs in the Discussion.** Results sentences report and do not explain mechanisms.

### Verbatim examples

- Selection: "A total of 1306 records were retrieved, of which 45 publications for 41 RCTs (N = 7109 TNBC patients) were
  eligible (eFig. 1)." (PMID 36265208)
- Selection: "We identified 1981 records from the initial title and abstract screening, and retrieved and reviewed 128 reports
  in full text (fig 1)." (PMID 31591158)
- Selection: "28 552 citations were identified by the search and 680 potentially eligible articles were retrieved in full text
  (figure 1)." (PMID 29477251)
- Characteristics: "243 (47%) of 522 studies randomly assigned participants to three or more groups, and 304 (58%) of 522 were
  placebo-controlled trials." (PMID 29477251)
- Transitivity: "The assumption of transitivity was accepted because no variability was identified in the study and population
  baselines (supplementary fig S2)." (PMID 31591158)
- Geometry: "In both networks, LLETZ had been assessed in the most studies, whereas radical diathermy and cold coagulation were
  assessed in the fewest studies (figure 2)." (PMID 35835138)
- Model choice: "A random-effects, consistency model was applied as it provided a better fit to the data." (PMID 36265208)
- Estimates: "the risk of treatment failure was found to be lower for laser conisation (OR 0·59 [95% CI 0·44–0·79]) and CKC
  (0·63 [0·50–0·81]) than for LLETZ." (PMID 35835138)
- Estimates, BMJ: "In terms of progression free survival (fig 3A), osimertinib yielded not only the best benefit of all
  EGFR-TKIs monotherapies (versus dacomitinib (hazard ratio 0.74, 95% credible interval 0.55 to 1.00), afatinib (0.52, 0.40
  to 0.68), (...)" (PMID 31591158)
- Null result: "Compared with anthracycline- and taxane-based ChT, PD-1 inhibitor plus platinum plus anthracycline- and
  taxane-based ChT was not associated with improved OS (0.55; 0.24–1.15; 0.82) (eTable 12-13)." (PMID 36265208)
- Ranking: "On the basis of P-scores, laser conisation and CKC were the highest-ranking treatments, whereas cryotherapy was the
  lowest-ranking treatment (appendix p 70)." (PMID 35835138)
- Ranking: "The Bayesian ranking results were consistent with the pooled analysis, with PD-1 inhibitor plus platinum plus
  anthracycline- and taxane-based ChT yielding the highest probability of being the most efficacious neoadjuvant treatment for
  TNBC (SUCRA = 0.90) (Fig. 3, eTable 3)." (PMID 36265208)
- Heterogeneity + inconsistency: "Heterogeneity in the network (τ²=0·10) was moderate compared with the empirical distribution
  (appendix p 15). We did not find substantial evidence of inconsistency between direct and indirect evidence (appendix pp
  83–84)." (PMID 35835138)
- Compact diagnostics: "Substantial heterogeneity was observed in two comparisons; no inconsistency between direct and indirect
  estimates was identified (Appendix 4). There was no strong evidence of publication bias (eFig. 3)." (PMID 36265208)
- Consistency model: "The fit of the consistency model was similar or better than that of inconsistency model (supplementary
  table S4)." (PMID 31591158)
- Certainty: "Estimates for most treatment comparisons were of low or very low quality mostly due to high risk of within-study
  bias (appendix pp 223–24)." (PMID 35835138)
- Sensitivity: "Results remained stable in sensitivity analyses, with minimal inconsistencies between direct and indirect
  results." (PMID 31826881)

### Templates

- `The search identified <N> records, of which <n> full-text articles were assessed and <k> trials (<n> participants) were included (figure 1).`
- `The network for <outcome> included <t> treatments and <k> trials (figure 2); <reference> was the most connected node, whereas <treatment> was informed by a single trial.`
- `Compared with <reference>, <intervention A> (OR <x>; 95% CrI <l>–<u>) and <intervention B> (<x>; <l>–<u>) were associated with higher <outcome>, whereas <intervention C> was not (<x>; <l>–<u>) (figure 3).`
- `<Intervention A> had the highest SUCRA (<0.xx>), although its CrIs overlapped with those of <B> (appendix p <x>).`
- `There was no evidence of global inconsistency (p=<x>), and node-splitting showed no important disagreement between direct and indirect estimates (appendix p <x>).`

---

## 5. Discussion

### Rules

1. **Opening paragraph**: restate the design and scope in one clause, then summarise the main findings in 3–5 sentences
   with hedged verbs and no new statistics. Common openers: "In this systematic review and network meta-analysis of …, we
   found that …" and "To our knowledge, this is the first …". Use "first" only if your search supports it. "To our
   knowledge" is always attached.
2. **Comparison with prior literature** follows: agreement or disagreement with named earlier meta-analyses or trials,
   with a plausible reason for any difference.
3. **Mechanistic or clinical interpretation** comes next, in a few paragraphs. Cite claims; use "might", "may", "could".
4. **Clinical implications** are phrased as considerations, not directives ("should rely on…", "warrants careful
   decision-making"). Do not issue a guideline-style recommendation from an NMA alone.
5. **Strengths** (optional, short) and then **limitations** as a prose paragraph with ordinal markers. Pair each
   limitation with its consequence for interpretation and, where one exists, the mitigation that was done.
6. **Close with a conclusion paragraph** ("In conclusion, …"), or with a separate Conclusions heading (BMJ, BMC, Breast).
   It is 2–4 sentences: main answer → caveat → implication for practice or research.
7. **Hedging vocabulary actually used**: may, might, could, probably, suggest(s), appear(s) to, was associated with, likely,
   potentially, should be interpreted with caution / with care / cautiously, exploratory and hypothesis-generating, warrants
   confirmation. In observational or indirect contexts, "associated with" replaces "causes", "leads to" and "improves".

### Verbatim examples

- Opening: "In this systematic review and network meta-analysis of randomised controlled trials of antiviral prophylaxis of
  influenza compared with placebo or standard care, we found that oseltamivir, laninamivir, zanamivir, and baloxavir can each
  reduce the risk of symptomatic seasonal influenza (...)" (PMID 39181596)
- Opening: "To our knowledge, this is the first network meta-analysis to explore the comparative effectiveness and reproductive
  morbidity for different treatments for CIN." (PMID 35835138)
- Opening, hedged: "This systematic review and network meta-analysis has shown that “test and treat” might be the most
  effective first line strategy for the management of uninvestigated dyspepsia in primary care, in terms of effect on
  symptoms, although prompt endoscopy performed similarly in this respect." (PMID 31826881)
- Prior literature, disagreement: "Our findings are in contrast with those of a Cochrane meta-analysis of randomised controlled
  trials that found no difference in efficacy among different CIN treatments, probably due to the small number of studies
  included in each pairwise comparison." (PMID 35835138)
- Prior literature, agreement: "The estimates of treatment effect from our study are in line with previous reviews on the same
  matter, but they are considerably more precise because of our larger quantity of data and resulting statistical power."
  (PMID 29477251)
- Guidelines: "Our findings corroborate recommendations on treatment selection provided by international guidelines and offer
  additional insights into the optimization of therapeutic sequencing in the post-CDK4/6i setting." (PMID 41079023)
- Implication: "Although LLETZ seemed to have balanced effectiveness and reproductive morbidity, the choice of treatment should
  rely on a woman's age, size and location of lesion, and fertility wishes because the relative weight of each outcome might
  vary." (PMID 35835138)
- Limitations opener: "Our study has several limitations. First, the NMA relied on a star-shaped configuration, which limited
  the number of direct head-to-head comparisons; this may have reduced the robustness of certain indirect estimates."
  (PMID 41079023)
- Limitations opener, BMJ: "Despite these strengths, the study has several limitations. Firstly, the analysis relied on
  reported trial data rather than individual patient data, limiting insights into specific EGFR mutation subtypes."
  (PMID 40897431)
- Limitation + mitigation: "We did a series of subgroup and sensitivity analyses that had consistent results with the main
  analysis." (PMID 35835138)
- Indirect evidence caveat: "Furthermore, it is important to acknowledge that indirect comparisons within the network
  meta-analysis are exploratory and hypothesis-generating rather than confirmatory. As such, the results should be
  interpreted with appropriate caution." (PMID 41079023)
- Ranking caveat: "Ninth, the SUCRA curve has limitations, and the interpretation of SUCRA values should be in the context of
  the size of treatment effect." (PMID 36265208)
- Ranking caveat: "Nevertheless, when comparing these two regimens, we see that the CrI are wide (table 3), meaning that these
  rankings should be interpreted with caution, as there was no significant difference between these treatments."
  (PMID 32847835)
- Bridge to conclusion: "Notwithstanding these limitations, the findings from this network meta-analysis represent the most
  comprehensive currently available evidence base to guide the initial choice about pharmacological treatment for acute major
  depressive disorder in adults." (PMID 29477251)
- Conclusion: "In conclusion, following exposure to people with seasonal influenza, prompt initiation of post-exposure
  prophylaxis with oseltamivir, zanamivir, laninamivir, or baloxavir probably provides an important reduction in the risk of
  symptomatic influenza in individuals who are at high risk for severe influenza." (PMID 39181596)
- Conclusion: "These findings could complement current standard of care and enhance future trial design for advanced EGFR
  mutated NSCLC." (PMID 31591158)
- Conclusion caveat: "All statements comparing the merits of one antidepressant with another must be tempered by the potential
  limitations of the methodology, the complexity of specific patient populations, and the uncertainties that might result
  from choice of dose or treatment setting." (PMID 29477251)

### Templates

- `In this systematic review and network meta-analysis of <k> randomised trials including <n> patients with <condition>, <intervention A> was associated with the largest improvement in <outcome> compared with <reference>, whereas <B> and <C> were not clearly different from <reference>.`
- `Our findings are consistent with <prior meta-analysis>, which reported <result>, but extend them by <new trials / indirect comparisons / outcome>.`
- `This study has several limitations. First, <limitation>, which may <consequence>; we therefore <mitigation>. Second, …`
- `In conclusion, <intervention A> may be the most effective <setting> option for <outcome> in <population>, although <key caveat>. Head-to-head trials of <A versus B> are needed to confirm this ranking.`

**Recurring NMA limitation topics** (choose the ones that apply): few trials per comparison / star-shaped network;
heterogeneity in populations, doses or definitions (for example, pCR ypT0/is ypN0 vs ypT0 ypN0); lack of individual patient
data; immature or unavailable time-to-event data; transitivity concerns; ranking metrics that ignore effect size; small-study
effects that could not be tested; open-label designs; surrogate end points.

---

## 6. General conventions

### Numbers and statistics

| Item | Lancet / Lancet Oncology | BMJ | JAMA family | Elsevier (eClinicalMedicine, Breast), BMC, ESMO Open |
| --- | --- | --- | --- | --- |
| Decimal | middle dot "0·59" | "0.59" | "0.68" | "0.34" |
| Interval | "OR 0·59 [95% CI 0·44–0·79]" or "0·35, 95% CI 0·25–0·50" | "0.74, 0.55 to 1.00" (word "to") | "HR, 0.68; 95% CI, 0.57-0.81" | "HR 0.34, 95% CI 0.14–0.82" or "OR 3.95; 95% CrI 1.81–9.44" |
| Thousands | space "116 477" | space "15 370" | space "11 043" | comma "107,684" (eClinicalMedicine) |
| ie / eg | "ie," "eg," (no periods) | "eg," | not assessed (abstract only) | "i.e.," (BMC) |
| Figures | "(figure 1)", "(appendix p 15)" | "(fig 1)", "(supplementary fig S2)" | not assessed (abstract only) | "(Fig. 1)", "(eTable 1)" (Breast), "(Additional file 1: Table S3)" (BMC) |
| p values | "p<0·0001" (lower-case p) | "P value of 0.05" | — | "P < 0.05" (Breast) |

- Use an en dash (–) for numeric ranges and interval bounds unless the journal uses "to" (BMJ).
- Always state the interval type: CI (frequentist) or CrI (Bayesian), plus the measure (OR/RR/HR) at first mention in each
  paragraph.
- Starting a sentence with a numeral is accepted by the Lancet and BMJ ("28 552 citations were identified…", "36
  head-to-head phase II and III randomised trials (n=15 370) were included."). eClinicalMedicine spells it out
  ("Twenty-eight randomized trials (n = 6544) were included in the NMA."). Follow the journal. The AMA guide ([style-ama-guide.md](style-ama-guide.md)) spells it out.
- Report ranking metrics with the effect estimate they summarise. A SUCRA value is never the only result.

### Abbreviations

- Define every abbreviation at first use in the abstract, and again at first use in the main text. Example: "pathologic
  complete response (pCR)", "surface under the cumulative ranking curve (SUCRA)" (PMIDs 36265208, 32847835).
- Published oncology NMAs often abbreviate long regimen names (for example "ChT", "F500", "DCT-anti-EGFR/BRAF") and define
  them in table or figure footnotes. Keep this to a minimum, and add a glossary box if there are more than about 8 (BMJ PMID
  41355781 used a "Definition of abbreviations" box).

### Typical vs atypical vocabulary

| Typical in published NMAs | Atypical / reads as AI-generated |
| --- | --- |
| "was associated with", "compared with", "versus" | "outperformed", "crushed", "clear winner", "game-changer" |
| "may", "might", "probably", "suggest" | "proves", "definitively shows", "demonstrates conclusively" |
| "First, … Second, …" inside a paragraph | Bulleted limitations with bold labels |
| "Our study has several limitations." | "It is important to note that…" repeated; "Notably," at every paragraph start |
| "(figure 2)", "(appendix p 14)" | Results with no figure or table pointer |
| "highest-ranking", "SUCRA 0.90" | "best treatment" based on rank alone |
| "did a", "did not find substantial evidence of" | "robust", "comprehensive", "novel" used repeatedly as self-praise |
| "To our knowledge, this is the first…" (once) | "This groundbreaking study…" |

---

## 7. Features that make text read as non-standard or AI-like

| AI-draft pattern | Published-style fix |
| --- | --- |
| Many sentences under 10 words ("This matters. The gap is large.") | Merge into 20–35-word sentences joined by subordinate clauses. Published NMAs have only 2–7% sentences under 10 words |
| Bold run-in bullet lists in Results or Discussion (**Key finding:** …) | Prose paragraphs. None of the 14 full texts used bold run-ins |
| Headings such as "Why this matters" or "The bottom line" | Journal headings only (Discussion; Strengths and limitations; Conclusions) |
| Rhetorical questions and dramatic framing ("But which regimen wins?") | A declarative gap statement plus the aim sentence |
| Present tense in Methods ("We search…"), or future tense from the protocol ("We will…") | Past tense throughout Methods and Results |
| Missing "we" and inconsistent voice | One voice per paper. "We" plus active voice suits Lancet and BMJ |
| Causal verbs from indirect evidence ("A improves survival vs B") | "A was associated with longer <outcome> than B (HR …)" |
| Ranking presented as the conclusion ("A is the best treatment (SUCRA 0.92)") | Effect sizes first, ranking second, with a caveat about overlapping intervals |
| Estimates without an interval type or comparator | "Compared with <reference>, … (OR x; 95% CrI l–u)" |
| Limitations as a short list of noun phrases | A prose paragraph, each limitation with its consequence and any mitigation |
| Generic conclusion ("Further research is needed.") | A specific next step ("Head-to-head trials of A versus B in <subgroup> are needed.") |
| Colloquial words ("huge", "a lot of", "pretty", "basically") | "substantial", "many", "relatively", omit |
| Repeated self-description ("robust and comprehensive analysis") | State the methods. Let readers judge robustness |
| Spelling mixed between British and American | Match the journal (Section 0) |

---

## 8. Checklist before submission

- [ ] Abstract headings match the target journal exactly (Lancet: Background/Methods/Findings/Interpretation/Funding; BMJ:
      Objective/Design/Data sources/…/Conclusions; JAMA: Key Points + Importance/Objective/…; others:
      Background/Methods/Results/Conclusions).
- [ ] The abstract gives records → trials → participants, at least one fully formatted estimate with an interval, and the
      registration number.
- [ ] The Introduction is 2–4 paragraphs, follows burden → standard → specific gap → why NMA → aim, and ends with a
      "we … to …" aim sentence. No results appear in it.
- [ ] Methods are in past tense with one consistent voice, and open with PRISMA-NMA (or PRISMA 2020 for pairwise) plus PROSPERO.
- [ ] The statistical analysis states framework, software and version, model choice, priors and convergence (Bayesian),
      heterogeneity, transitivity, global and local inconsistency, ranking metric, small-study effects, and GRADE/CINeMA.
- [ ] Any check that was not feasible (for example, inconsistency in a star network) is reported with the reason.
- [ ] Results follow selection → characteristics/RoB → geometry → estimates → ranking → heterogeneity/inconsistency →
      certainty → sensitivity. Every paragraph points to a figure, table or appendix.
- [ ] Every estimate names its comparator, measure, interval type (CI vs CrI) and bounds, formatted in journal style.
- [ ] Null and unfavourable results are reported in the same way as favourable ones.
- [ ] Discussion opens with a hedged summary of findings. "First" claims are qualified with "to our knowledge".
- [ ] Comparison with prior meta-analyses and trials is included, with reasons for any differences.
- [ ] Limitations are a prose paragraph with ordinal markers, each with its consequence or mitigation. No bullets or bold.
- [ ] The conclusion is 2–4 hedged sentences with a specific research or practice implication.
- [ ] No bold run-in bullets, rhetorical questions, colloquialisms or contractions remain, and few sentences are under 10 words.
- [ ] Abbreviations are defined at first use in both the abstract and the main text, and spelling follows the journal.
- [ ] Number formatting (decimal mark, en dash or "to", thousands separator, p-value style) matches the journal.

---

## Appendix: articles read

Retrieved via the PubMed MCP (search, then PMC full text) on 2026-12-08. "Full text" means Abstract, Introduction, Methods,
Results and Discussion were read. "Abstract" means PMC did not release the full-text XML.

| # | PMID | Journal | Year | Title | Read |
| --- | --- | --- | --- | --- | --- |
| 1 | 36265208 | Breast | 2022 | Neoadjuvant therapy in triple-negative breast cancer: a systematic review and network meta-analysis | Full text |
| 2 | 37612624 | BMC Cancer | 2023 | Neoadjuvant immunotherapy and chemotherapy regimens for the treatment of high-risk, early-stage triple-negative breast cancer: a systematic review and network meta-analysis | Full text |
| 3 | 38212842 | BMC Medicine | 2024 | A network meta-analysis of efficacy and safety for first-line and second/further-line therapies in postmenopausal women with hormone receptor-positive, HER2-negative, advanced breast cancer | Full text |
| 4 | 41079023 | eClinicalMedicine | 2025 | Efficacy and safety of systemic therapies following progression on CDK4/6 inhibitors in patients with HR+/HER2- metastatic breast cancer: a systematic review and network meta-analysis | Full text |
| 5 | 40034565 | eClinicalMedicine | 2025 | Adjuvant endocrine treatment strategies for non-metastatic breast cancer: a network meta-analysis | Full text |
| 6 | 32847835 | ESMO Open | 2020 | Endocrine therapy-based treatments in hormone receptor-positive/HER2-negative advanced breast cancer: systematic review and network meta-analysis | Full text |
| 7 | 31187142 | J Natl Cancer Inst | 2019 | A Network Meta-Analysis of Surgical Treatment in Patients With Early Breast Cancer | Abstract |
| 8 | 35835138 | Lancet Oncology | 2022 | Comparative effectiveness and risk of preterm birth of local treatments for cervical intraepithelial neoplasia and stage IA1 cervical cancer: a systematic review and network meta-analysis | Full text |
| 9 | 30409774 | BMJ | 2018 | Comparative safety of immune checkpoint inhibitors in cancer: systematic review and network meta-analysis | Full text |
| 10 | 31591158 | BMJ | 2019 | Efficacy and safety of first line treatments for patients with advanced epidermal growth factor receptor mutated, non-small cell lung cancer: systematic review and network meta-analysis | Full text |
| 11 | 40897431 | BMJ | 2025 | Cardiovascular adverse events associated with epidermal growth factor receptor tyrosine kinase inhibitors in EGFR-mutated non-small cell lung cancer: systematic review and network meta-analysis | Full text |
| 12 | 41355781 | BMJ | 2025 | Targeted therapy in advanced BRAF-mutated colorectal cancer: systematic review and network meta-analysis | Full text |
| 13 | 36862387 | JAMA Oncology | 2023 | First-line Systemic Treatment Options for Metastatic Castration-Sensitive Prostate Cancer: A Living Systematic Review and Network Meta-analysis | Abstract |
| 14 | 29477251 | Lancet | 2018 | Comparative efficacy and acceptability of 21 antidepressant drugs for the acute treatment of adults with major depressive disorder: a systematic review and network meta-analysis | Full text |
| 15 | 39181596 | Lancet | 2024 | Antivirals for post-exposure prophylaxis of influenza: a systematic review and network meta-analysis | Full text |
| 16 | 31826881 | BMJ | 2019 | Effectiveness of management strategies for uninvestigated dyspepsia: systematic review and network meta-analysis | Full text |

Count: 16 articles; 14 full texts and 2 abstract-only. 13 are oncology (7 breast cancer, 2 of them neoadjuvant TNBC/pCR;
1 cervical precancer/early cancer), and 3 are non-oncology (depression, influenza, dyspepsia).
Quantitative style metrics in Section 0 were computed on the 13 full texts saved locally (all except PMID 36265208, which was
read in full but not included in the automated count).
