#!/usr/bin/env Rscript
# Regression tests for nmakit: formats, directions, edge cases, figure QC.
#   Rscript scripts/selftest.R            (about 1-2 min)
args <- commandArgs(trailingOnly = FALSE)
here <- dirname(normalizePath(sub("^--file=", "", args[grep("^--file=", args)][1])))
source(file.path(here, "nmakit.R"))
assets <- if (dir.exists(file.path(here, "examples"))) file.path(here, "examples") else file.path(dirname(here), "assets")
td <- file.path(tempdir(), "nmakit_selftest"); unlink(td, recursive = TRUE)
ok <- 0; fail <- 0
check <- function(name, expr) {
  r <- tryCatch(isTRUE(expr), error = function(e) { message("  error: ", conditionMessage(e)); FALSE })
  if (r) { ok <<- ok + 1; cat("PASS ", name, "\n") } else { fail <<- fail + 1; cat("FAIL ", name, "\n") }
}
run <- function(data, ...) suppressWarnings(nma_run(data, ..., formats = "png", dpi = 150, nsim = 2000, verbose = FALSE))

# 1 binary, wide arm format, multi-arm
b <- run(file.path(assets, "example_binary_wide.csv"), small_values = "undesirable", outdir = file.path(td, "bin"))
check("binary: wide format detected", b$fit$prep$format == "long_binary")
check("binary: OR default", b$fit$net$sm == "OR")
check("binary: reference auto = No contact", b$fit$net$reference.group == "No contact")
check("binary: higher-is-better ranks counselling top", b$fit$rank$table$treatment[1] == "Group counselling")
check("binary: all figures pass QC", all(b$figures$qc$pass))
check("binary: P-score matches netrank", abs(b$fit$rank$table$Pscore[1] - max(netmeta::netrank(b$fit$net, small.values = "undesirable")$ranking.random)) < 1e-8)
check("binary: league xlsx written", file.exists(file.path(td, "bin", "tables", "league_table.xlsx")))

# 2 flipping small_values must invert the ranking
b2 <- run(file.path(assets, "example_binary_wide.csv"), small_values = "desirable", outdir = file.path(td, "bin2"))
check("direction: desirable flips top/bottom", b2$fit$rank$table$treatment[1] == "No contact")

# 3 fast GLS engine reproduces netmeta P-scores (used for LOO)
f <- .fast_nma(as.data.frame(b$fit$prep$pairwise)[, c("studlab", "treat1", "treat2", "TE", "seTE")], b$fit$net$tau2)
ps <- .fast_pscore(f, "undesirable"); ref <- b$fit$net$P.fixed
ps_nm <- netmeta::netrank(b$fit$net, small.values = "undesirable")$ranking.random
check("fast engine == netmeta (P-score, 1e-4)", max(abs(ps[names(ps_nm)] - ps_nm)) < 1e-4)

# 4 contrast data (MD)
c1 <- run(file.path(assets, "example_contrast_md.csv"), sm = "MD", small_values = "desirable", reference = "Placebo", outdir = file.path(td, "con"))
check("contrast: 10 treatments", c1$fit$net$n == 10)
check("contrast: funnel made (>=10 studies)", "funnel" %in% names(c1$figures$figures))
check("contrast: all figures pass QC", all(c1$figures$qc$pass))

# 5 continuous long + RoB -> within-study bias domain filled
k1 <- run(file.path(assets, "example_continuous_long.csv"), small_values = "desirable", outdir = file.path(td, "cont"))
check("continuous: MD", k1$fit$net$sm == "MD")
check("continuous: RoB domain assessed", any(k1$fit$quality$cinema$within_study_bias != "not assessed"))

# 6 CJK labels -> CJK font chosen, figures render
d <- read.csv(file.path(assets, "example_continuous_long.csv"))
map <- c(Placebo = "\u5b89\u6170\u5291", Pramipexole = "\u666e\u62c9\u514b\u7d22", Ropinirole = "\u7f85\u5339\u5c3c\u7f85", Bromocriptine = "\u6eb4\u96b1\u4ead", Cabergoline = "\u5361\u9ea5\u89d2\u6797")
d$treatment <- map[d$treatment]
z <- run(d, small_values = "desirable", outdir = file.path(td, "cjk"))
check("CJK: reference auto = \u5b89\u6170\u5291", z$fit$net$reference.group == "\u5b89\u6170\u5291")
check("CJK: CJK font picked", grepl("CJK|TC|JhengHei|PingFang|Han", z$figures$font))
check("CJK: figures pass QC", all(z$figures$qc$pass))

# 7 disconnected network -> informative error; allow_subnet -> runs
dd <- rbind(d, data.frame(study = c("X1", "X1"), treatment = c("\u7532", "\u4e59"), mean = c(-1, -2), sd = c(3, 3), n = c(50, 50), rob = "low"))
e <- tryCatch({ run(dd, small_values = "desirable", outdir = file.path(td, "dis")); "no error" }, error = function(e) conditionMessage(e))
check("disconnected: stops with subnetwork list", grepl("disconnected", e))
s <- run(dd, small_values = "desirable", allow_subnet = TRUE, outdir = file.path(td, "dis2"))
check("disconnected: allow_subnet analyses largest", s$fit$net$n == 5 && length(s$summary$issues) > 0)

# 8 bad data -> clear errors
bad <- data.frame(study = c("a", "a"), treatment = c("A", "B"), event = c(5, 60), n = c(50, 50))
e2 <- tryCatch({ nma_prepare(bad); "no error" }, error = function(e) conditionMessage(e))
check("validation: event > n rejected", grepl("event > n", e2))
bad2 <- data.frame(study = c("a", "a", "b", "b"), treatment = c("A:1", "B", "A:1", "B"), event = c(5, 6, 7, 8), n = 50)
p2 <- nma_prepare(bad2)
check("validation: ':' in names repaired", all(!grepl(":", c(p2$pairwise$treat1, p2$pairwise$treat2))))

# 9 cache: second run reuses fit and is faster
t1 <- system.time(run(file.path(assets, "example_binary_wide.csv"), small_values = "undesirable", outdir = file.path(td, "cache")))[3]
t2 <- system.time(run(file.path(assets, "example_binary_wide.csv"), small_values = "undesirable", outdir = file.path(td, "cache")))[3]
check(sprintf("cache: re-run faster (%.1fs -> %.1fs)", t1, t2), t2 < t1)

# 10 summary.json is valid and complete
js <- jsonlite::fromJSON(file.path(td, "bin", "summary.json"))
check("summary.json has flags, ranking, files", all(c("flags", "ranking", "files", "figure_qc") %in% names(js)))

# 11 journal styles render and pass QC
for (sty in c("lancet", "bmj", "heat")) {
  y <- run(file.path(assets, "example_contrast_md.csv"), sm = "MD", small_values = "desirable", reference = "Placebo",
           style = sty, extras = character(0), outdir = file.path(td, paste0("sty_", sty)))
  check(sprintf("style %s: 4 figures pass QC within 7.5 in", sty), all(y$figures$qc$pass) && nrow(y$figures$qc) == 4 &&
          all(y$figures$qc$width_in[y$figures$qc$figure != "fig2_league"] <= 7.5))
}
check("style lancet: mid-line decimal point", grepl("\u00b7", .fmtS(1.25, 2, .style(list(style = "lancet")))))

# 12 effect + 95% CI input (HR), near-duplicate names, star network (no loops)
hr <- data.frame(trial = c("T1", "T2", "T3", "T4", "T5"), intervention = c("Drug A", "Drug B", "Drug-B", "Drug C", "Drug A"),
                 comparator = "Control", hr = c(0.77, 0.92, 0.85, 0.94, 0.70), lci = c(0.62, 0.71, 0.63, 0.78, 0.50),
                 uci = c(0.97, 1.18, 1.14, 1.13, 0.98))
ph <- nma_prepare(hr, modifyList(nma_defaults(), list(sm = "HR")))
check("HR + CI -> log TE / SE", abs(ph$pairwise$TE[1] - log(0.77)) < 1e-9 &&
        abs(ph$pairwise$seTE[1] - (log(0.97) - log(0.62)) / (2 * qnorm(0.975))) < 1e-9)
check("near-duplicate names flagged ('Drug B' vs 'Drug-B')", any(grepl("same treatment", ph$issues)))
e3 <- tryCatch({ nma_prepare(hr, modifyList(nma_defaults(), list(sm = "HR", strict_names = TRUE))); "no error" }, error = function(e) "stopped")
check("strict_names stops on near-duplicates", e3 == "stopped")
hr$intervention[3] <- "Drug B"
st <- run(hr, sm = "HR", small_values = "desirable", reference = "Control", outdir = file.path(td, "star"))
check("star network: inconsistency reported as not assessable", st$summary$flags$inconsistency_global == "na")
check("star network: figures pass QC", all(st$figures$qc$pass))
check("ranking table has 95% rank interval", all(c("rank_lower", "rank_upper", "ci") %in% names(st$fit$rank$table)))

# 13 multi-arm contrast HR trial given in standard k-1 rows vs shared control (e.g. 3-arm oncology RCT)
hr3 <- data.frame(
  study = c("Trial3Arm", "Trial3Arm", "Trial2A", "Trial2B"),
  treat1 = c("DrugA+Chemo", "DrugB+Chemo", "DrugC+Chemo", "DrugA+Chemo"),
  treat2 = c("Chemo", "Chemo", "Chemo", "Chemo"),
  hr = c(0.71, 0.81, 0.60, 0.74),
  lci = c(0.59, 0.67, 0.49, 0.58),
  uci = c(0.85, 0.97, 0.73, 0.94)
)
p3 <- nma_prepare(hr3, modifyList(nma_defaults(), list(sm = "HR")))
check("multi-arm contrast: 3rd pairwise contrast completed", nrow(p3$pairwise) == 5 &&
        any(grepl("Completed 1 implied pairwise contrast", p3$issues)))
m3 <- run(hr3, sm = "HR", small_values = "desirable", reference = "Chemo", extras = character(0), outdir = file.path(td, "m3"))
check("multi-arm contrast: nma_run succeeds and passes QC", m3$fit$net$k == 3 && all(m3$figures$qc$pass))

cat(sprintf("\n%d passed, %d failed\n", ok, fail))
quit(status = if (fail) 1 else 0)
