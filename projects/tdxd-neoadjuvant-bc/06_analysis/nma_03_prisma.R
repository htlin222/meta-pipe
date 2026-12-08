# PRISMA 2020 flow diagram. Counts live in prisma_spec.yaml (from 02_search logs,
# 03_screening/screening_final.csv, 04_fulltext and 05_extraction); layout is computed.
status <- system2("Rscript", c("../../../ma-search-bibliography/scripts/prisma2020_flow.R",
                                "prisma_spec.yaml", "figures/prisma_flow"))
if (status != 0) stop("PRISMA count checks failed; see figures/prisma_flow_qc.md")
