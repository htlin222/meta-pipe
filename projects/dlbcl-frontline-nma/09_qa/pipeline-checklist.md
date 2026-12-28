# Pipeline Checklist — dlbcl-frontline-nma

- [x] 01_protocol complete (PICO, eligibility, outcomes, search plan)
- [x] 02_search round-01 complete (queries, results, log)
- [x] 03_screening complete (7/194 included, NMA confirmed)
- [x] 04_fulltext complete (all Phase III RCTs published in major journals)
- [x] 05_extraction complete (nma_pfs_input.csv, subgroup_pfs_input.csv, RoB 2)
- [x] 06_analysis complete (Bayesian+frequentist NMA, 8 figures, 8 tables)
- [x] 07_manuscript complete (IMRaD ~4,800 words)
- [x] 08_reviews complete (PRISMA, peer review notes)
- [x] Meta-regression run and recorded as not estimable (7 trials; `06_analysis/tables/meta_regression_pfs.csv`)
- [ ] Scopus/Embase search (for full PRISMA compliance)
- [ ] CINeMA/GRADE assessment (template generated)
- [ ] PROSPERO registration

## Quality Metrics

| Metric | Target | Actual | Pass? |
|--------|--------|--------|-------|
| NMA convergence (Rhat) | <1.05 | 1.001 | ✅ |
| Heterogeneity (I²) | <75% | 0% | ✅ |
| Figure DPI | ≥300 | 300 | ✅ |
| Bayesian-frequentist concordance | Yes | Yes | ✅ |
| RoB assessment | Complete | RoB 2 all trials | ✅ |
| Sensitivity analyses | ≥2 | 4 (LOO, ROBUST excl, OS, FE/RE) | ✅ |
