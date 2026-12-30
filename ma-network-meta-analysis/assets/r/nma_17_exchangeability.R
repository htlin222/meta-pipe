# =============================================================================
# nma_17_exchangeability.R — Look at the data before choosing an NMA model
# =============================================================================
# Network meta-analysis models differ in WHAT they assume exchangeable across
# trials, not only in statistical technique:
#   - contrast-based (Lu-Ades; netmeta, gemtc): treatment CONTRASTS are
#     exchangeable; each trial keeps its own baseline (fixed study effects).
#   - arm-based (pcnetmeta) and the causal meta-analysis estimators
#     (Berenfeld/Josse 2025-26): absolute RISKS are exchangeable; estimates are
#     "average risk" comparisons, so they also reflect which trials (high or
#     low baseline risk) each treatment was tested in.
#   - baseline model: contrasts AND baseline levels exchangeable (Tu & Hodges,
#     Res Synth Methods 2026, Lord's paradox).
# When the families disagree, transitivity/exchangeability is doubtful and
# neither result should be read at face value.
#
# This script produces the graphical checks of Tu et al. (Res Synth Methods
# 2024;15:1175-82, doi:10.1002/jrsm.1760) and Tu & Hodges (Value Health
# 2026;29:1851-6, doi:10.1016/j.jval.2026.04.013), plus a model comparison:
#   1. figures/exchangeability_arms.png      absolute outcome of every arm vs
#      each effect modifier, arms of one trial joined by a line
#   2. figures/exchangeability_baseline.png  trial risk level by treatment:
#      were some treatments tested mainly in low- or high-risk trials?
#   3. figures/exchangeability_labbe.png     log OR vs comparator-arm risk
#      (is baseline risk a relative-effect modifier?)
#   4. figures/exchangeability_models.png    OR vs reference from
#      contrast-based NMA, direct evidence only, arm-based NMA (pcnetmeta, if
#      installed) and naive pooled arms
#   tables/exchangeability_*.csv and exchangeability_report.md (verdicts)
#
# Input CSV (arm level): study, treatment, event, n  [+ numeric study-level
# columns such as followup, mean_age, year: used as candidate effect modifiers]
# Optional second CSV: study-level modifiers (study, <modifier columns>)
#
# Usage (from 06_analysis/):
#   Rscript nma_17_exchangeability.R [arm_csv] [modifier_csv]
#   defaults: ../05_extraction/nma_input.csv  (no modifier file)
# Configuration (environment variables):
#   NMA_REF_TREAT        reference node (default: most connected node)
#   NMA_OUTCOME          outcome label (default "event")
#   NMA_EXCH_MARGIN      ratio-of-ORs margin flagged as disagreement (default 1.25)
#   NMA_EXCH_ARMBASED    "0" or "no" to skip the arm-based Bayesian model (default: run if pcnetmeta present)
#   NMA_LABELS           CSV (treatment,label) of display names for figures and tables
#   NMA_SEED             RNG seed (default 20260101)
# =============================================================================
suppressPackageStartupMessages({
  library(ggplot2); library(dplyr); library(readr); library(tidyr)
  library(meta); library(netmeta)
})
env <- function(k, d) { v <- Sys.getenv(k); if (nzchar(v)) v else d }
# Reproducible MCMC. rjags seeds each chain from the clock unless the inits carry .RNG.seed,
# so set.seed() alone never made gemtc / pcnetmeta fits repeatable. Give every chain a seed
# drawn from R's RNG (inits that already set one are kept); NMA_SEED then fixes every fit,
# serial or parallel.
if (requireNamespace("rjags", quietly = TRUE)) invisible(suppressMessages(trace(
  "jags.model", where = asNamespace("rjags"), print = FALSE, tracer = quote({
    nc <- if (is.numeric(n.chains)) n.chains else 1L
    base_inits <- if (is.function(inits)) lapply(seq_len(nc), function(i) inits())
                  else if (is.list(inits) && length(inits) && is.list(inits[[1]])) inits
                  else if (is.list(inits) && length(inits)) rep(list(inits), nc) else rep(list(list()), nc)
    inits <- lapply(seq_len(nc), function(i) {
      x <- base_inits[[i]]
      if (is.null(x[[".RNG.seed"]])) {
        x[[".RNG.name"]] <- "base::Mersenne-Twister"
        x[[".RNG.seed"]] <- sample.int(.Machine$integer.max, 1)
      }
      x
    })
  }))))
set.seed(as.integer(env("NMA_SEED", "20260101")))
args   <- commandArgs(trailingOnly = TRUE)
infile <- if (length(args) >= 1) args[1] else "../05_extraction/nma_input.csv"
modfile <- if (length(args) >= 2) args[2] else ""
OUT    <- env("NMA_OUTCOME", "event")
MARGIN <- as.numeric(env("NMA_EXCH_MARGIN", "1.25"))
dir.create("tables", showWarnings = FALSE); dir.create("figures", showWarnings = FALSE)

d <- read_csv(infile, show_col_types = FALSE)
stopifnot(all(c("study", "treatment", "event", "n") %in% names(d)))
d <- d %>% mutate(study = as.character(study), treatment = as.character(treatment))
if (nzchar(modfile) && file.exists(modfile)) {
  m <- read_csv(modfile, show_col_types = FALSE) %>% mutate(study = as.character(study))
  d <- left_join(d, m, by = "study", suffix = c("", ".mod"))
}
REF <- env("NMA_REF_TREAT", names(sort(table(d$treatment), decreasing = TRUE))[1])
# optional display labels (CSV treatment,label), as in nma_15: applied to data and reference alike
lab_file <- env("NMA_LABELS", "")
if (nzchar(lab_file) && file.exists(lab_file)) {
  lb <- read_csv(lab_file, show_col_types = FALSE)
  relab <- function(x) ifelse(x %in% lb$treatment, lb$label[match(x, lb$treatment)], x)
  d <- d %>% mutate(treatment = relab(treatment)); REF <- relab(REF)
}
stopifnot(REF %in% d$treatment)

# --- arm-level absolute outcome (logit with 0.5 correction for 0 / n) --------
d <- d %>% mutate(p = (event + 0.5) / (n + 1), logit = qlogis(p))
d <- d %>% group_by(study) %>% mutate(study_level = mean(logit), n_arms = n()) %>% ungroup()

# candidate modifiers: numeric columns constant within study
core <- c("study", "treatment", "event", "n", "p", "logit", "study_level", "n_arms")
num  <- names(d)[vapply(d, is.numeric, logical(1)) & !names(d) %in% core]
const <- num[vapply(num, function(v) all(tapply(d[[v]], d$study, function(x) length(unique(x[!is.na(x)])) <= 1)), logical(1))]
mods <- c(const, "study_level")
lab_mod <- function(v) if (v == "study_level") "Trial risk level (mean logit risk of its arms)" else v

# --- figure layout ------------------------------------------------------------
# Every panel is 7.2 in wide whatever the treatment names are, so the names are wrapped and the
# bottom legend takes as many columns as fit that width (one long name used to push the legend off
# both edges), and the right margin holds half a tick label (a tick at the end of the axis was cut).
wrap_trt <- scales::label_wrap(30)
leg_cols <- function(trts) {
  longest <- max(nchar(unlist(strsplit(wrap_trt(trts), "\n"))))
  max(1, min(length(trts), floor((7.2 - 1.0) / (0.065 * longest + 0.35))))   # 9 pt base: about 0.065 in per character, 0.35 in key
}
leg_rows <- function(trts) sum(vapply(split(lengths(strsplit(wrap_trt(trts), "\n")), ceiling(seq_along(trts) / leg_cols(trts))), max, 0))
leg_guide <- function(trts) guides(colour = guide_legend(ncol = leg_cols(trts), byrow = TRUE))
fig_margin <- theme(plot.margin = margin(6, 18, 6, 6))

# --- 1. arms vs modifiers -----------------------------------------------------
long <- bind_rows(lapply(mods, function(v) d %>% transmute(study, treatment, logit, modifier = lab_mod(v), x = .data[[v]])))
long <- long %>% filter(!is.na(x))
# binary (0/1) modifiers: spread trials sideways around No/Yes so their arms do not overlap
is_bin <- long %>% group_by(modifier) %>% summarise(b = all(x %in% c(0, 1)), .groups = "drop")
long <- long %>% left_join(is_bin, by = "modifier") %>% group_by(modifier, x) %>%
  mutate(x = if (first(b)) x + 0.5 * (match(study, unique(study)) / (n_distinct(study) + 1) - 0.5) else x) %>% ungroup()
bin_breaks <- function(l) if (l[1] > -0.5 && l[2] < 1.5) c(0, 1) else scales::extended_breaks()(l)
bin_labels <- function(b) if (identical(sort(b[!is.na(b)]), c(0, 1))) c("No", "Yes") else format(b, trim = TRUE)
p1 <- ggplot(long, aes(x, logit, colour = treatment)) +
  geom_line(aes(group = study), colour = "grey70", linewidth = 0.35) +
  geom_point(size = 1.9, alpha = 0.9) +
  facet_wrap(~modifier, scales = "free_x") +
  scale_x_continuous(breaks = bin_breaks, labels = bin_labels) +
  scale_colour_discrete(labels = wrap_trt) + leg_guide(unique(long$treatment)) +
  labs(x = NULL, y = sprintf("Arm %s risk (logit)", OUT), colour = "Treatment",
       title = "Absolute outcome of every arm against candidate effect modifiers",
       subtitle = "Grey lines join arms of the same trial. Exchangeable contrasts: within-trial gaps\nsimilar across the x-axis. Exchangeable risks: arm levels overlap across trials.") +
  theme_minimal(base_size = 9) + theme(legend.position = "bottom", plot.title.position = "plot", panel.spacing.x = unit(1.5, "lines")) + fig_margin
ggsave("figures/exchangeability_arms.png", p1, width = 7.2,
       height = 3 + 2.2 * ceiling(length(mods) / 2) + 0.17 * leg_rows(unique(long$treatment)), dpi = 300, bg = "white")

# --- 2. where was each treatment tested? -------------------------------------
tl <- d %>% group_by(treatment) %>%
  summarise(trials = n(), median_trial_level = median(study_level),
            q1 = quantile(study_level, 0.25), q3 = quantile(study_level, 0.75), .groups = "drop") %>%
  mutate(median_trial_risk = plogis(median_trial_level))
kw <- tryCatch(kruskal.test(study_level ~ factor(treatment), data = d)$p.value, error = function(e) NA_real_)
write_csv(tl, "tables/exchangeability_trial_level_by_treatment.csv")
p2 <- ggplot(d, aes(reorder(treatment, study_level, median), study_level)) +
  geom_boxplot(outlier.shape = NA, fill = "grey95", colour = "grey55") +
  geom_jitter(aes(colour = treatment), width = 0.12, height = 0, size = 1.8, show.legend = FALSE) +
  scale_x_discrete(labels = wrap_trt) +
  coord_flip() +
  labs(x = NULL, y = "Risk level of the trials it appears in (mean logit risk of the trial's arms)",
       title = "In which trials was each treatment tested?",
       subtitle = sprintf("Kruskal-Wallis P = %s (descriptive). Large shifts mean average-risk estimators\n(arm-based, causal MA) partly compare trial populations, not treatments.",
                          ifelse(is.na(kw), "NA", format.pval(kw, digits = 2)))) +
  theme_minimal(base_size = 9) + theme(plot.title.position = "plot") + fig_margin
ggsave("figures/exchangeability_baseline.png", p2, width = 7.2, height = 1.6 + 0.35 * nrow(tl), dpi = 300, bg = "white")

# --- 3. relative effect vs comparator-arm risk (L'Abbe-type) ------------------
ref_arm <- d %>% filter(treatment == REF) %>% select(study, ref_logit = logit)
lab <- d %>% inner_join(ref_arm, by = "study") %>% filter(treatment != REF) %>%
  mutate(logor = logit - ref_logit)
slope <- if (nrow(lab) >= 3 && length(unique(lab$study)) >= 3) {
  f <- lm(logor ~ ref_logit, data = lab, weights = 1 / (1 / (lab$event + 0.5) + 1 / (lab$n - lab$event + 0.5)))
  c(slope = unname(coef(f)[2]), p = summary(f)$coefficients[2, 4])
} else c(slope = NA, p = NA)
if (nrow(lab)) {
  p3 <- ggplot(lab, aes(ref_logit, logor, colour = treatment)) +
    geom_hline(yintercept = 0, colour = "grey50") +
    geom_point(size = 2) + geom_smooth(method = "lm", se = FALSE, formula = y ~ x, linewidth = 0.5) +
    labs(x = sprintf("%s-arm risk (logit)", REF), y = sprintf("log OR vs %s", REF), colour = "Treatment",
         title = "Is the comparator-arm risk a relative-effect modifier?",
         subtitle = sprintf("Pooled weighted slope %.2f (P = %s). Note: regression to the mean biases this slope;\ntreat it as a prompt for meta-regression on baseline risk, not a test.",
                            slope["slope"], format.pval(slope["p"], digits = 2))) +
    scale_colour_discrete(labels = wrap_trt) + leg_guide(unique(lab$treatment)) +
    theme_minimal(base_size = 9) + theme(legend.position = "bottom", plot.title.position = "plot") + fig_margin
  ggsave("figures/exchangeability_labbe.png", p3, width = 7.2, height = 4.6 + 0.17 * leg_rows(unique(lab$treatment)), dpi = 300, bg = "white")
}

# --- 4. model comparison ------------------------------------------------------
pw <- pairwise(treat = treatment, event = event, n = n, studlab = study, data = as.data.frame(d), sm = "OR")
nm <- netmeta(pw, reference.group = REF, common = FALSE, random = TRUE, details.chkmultiarm = FALSE)
trts <- setdiff(nm$trts, REF)
est <- function(method, te, lo, hi) data.frame(method = method, treatment = trts, or = exp(te), lo = exp(lo), hi = exp(hi))
res <- est("Contrast-based NMA (netmeta, random)", nm$TE.random[trts, REF], nm$lower.random[trts, REF], nm$upper.random[trts, REF])

dir_rows <- lapply(trts, function(t) {
  s <- pw[(pw$treat1 == t & pw$treat2 == REF) | (pw$treat1 == REF & pw$treat2 == t), ]
  if (!nrow(s)) return(NULL)
  sign <- ifelse(s$treat1 == t, 1, -1)
  # Hartung-Knapp, never narrower than the conventional interval [jackson2017; vanaert2019], as in 03_models.R
  m <- metagen(sign * s$TE, s$seTE, studlab = s$studlab, sm = "OR", common = FALSE, random = TRUE,
               method.random.ci = if (nrow(s) >= 2) "HK" else "classic", adhoc.hakn.ci = if (nrow(s) >= 2) "ci" else "")
  data.frame(method = "Direct evidence only (pairwise, HK)", treatment = t,
             or = exp(m$TE.random), lo = exp(m$lower.random), hi = exp(m$upper.random))
})
res <- bind_rows(res, bind_rows(dir_rows))

naive <- d %>% group_by(treatment) %>% summarise(e = sum(event), n = sum(n), .groups = "drop") %>%
  mutate(lo = log((e + 0.5) / (n - e + 0.5)))
naive_ref <- naive$lo[naive$treatment == REF]
res <- bind_rows(res, naive %>% filter(treatment != REF) %>%
  transmute(method = "Naive pooled arms (breaks randomisation; diagnostic)", treatment,
            or = exp(lo - naive_ref), lo = NA_real_, hi = NA_real_))

if (!(env("NMA_EXCH_ARMBASED", "1") %in% c("0", "no", "false")) && requireNamespace("pcnetmeta", quietly = TRUE)) {
  ids <- setNames(seq_along(c(REF, trts)), c(REF, trts))
  ab <- tryCatch({
    sink(tempfile()); on.exit(sink(), add = TRUE)
    pcnetmeta::nma.ab.bin(s.id = as.integer(factor(d$study)), t.id = unname(ids[d$treatment]),
                         event.n = d$event, total.n = d$n,
                         trtname = names(ids), param = "OR", model = "het_cor",
                         n.adapt = 1000, n.iter = 20000, n.burnin = 5000, n.chains = 3, n.thin = 2,
                         conv.diag = FALSE, dic = FALSE, trace = NULL, postdens = FALSE)
  }, error = function(e) { message("arm-based model skipped: ", conditionMessage(e)); NULL })
  if (!is.null(ab) && !is.null(ab$OddsRatio)) {
    q <- ab$OddsRatio$Median_CI
    # matrix of "median (lo, hi)" strings; pcnetmeta convention: [i, j] = OR of treatment i vs treatment j
    # (checked on toy data where B is clearly better than A: [B, A] > 1)
    parse <- function(s) as.numeric(regmatches(s, gregexpr("[0-9.]+(e-?[0-9]+)?", s))[[1]][1:3])
    ab_rows <- lapply(trts, function(t) {
      v <- parse(q[t, REF]); data.frame(method = "Arm-based NMA (pcnetmeta, average risks)", treatment = t,
                                       or = v[1], lo = v[2], hi = v[3])
    })
    res <- bind_rows(res, bind_rows(ab_rows))
  }
}
write_csv(res, "tables/exchangeability_model_comparison.csv")

lv <- unique(res$method)
p4 <- ggplot(res, aes(or, treatment, colour = method)) +
  geom_vline(xintercept = 1, colour = "grey50") +
  geom_linerange(aes(xmin = lo, xmax = hi), position = position_dodge(width = 0.6), na.rm = TRUE) +
  geom_point(aes(shape = is.na(lo)), position = position_dodge(width = 0.6), size = 1.9) +
  scale_shape_manual(values = c(`FALSE` = 16, `TRUE` = 4), guide = "none") +
  scale_x_log10() + scale_y_discrete(labels = wrap_trt) +
  labs(x = sprintf("Odds ratio vs %s (log scale)", REF), y = NULL, colour = NULL,
       title = "Same data, different exchangeability assumptions",
       subtitle = "Contrast-based models keep each trial's own baseline; arm-based and naive estimates compare average risks.") +
  theme_minimal(base_size = 9) + theme(legend.position = "bottom", legend.direction = "vertical", plot.title.position = "plot") + fig_margin
ggsave("figures/exchangeability_models.png", p4, width = 7.2, height = 2.4 + 0.45 * length(trts) + 0.25 * length(lv), dpi = 300, bg = "white")

# --- verdicts -----------------------------------------------------------------
cb <- res %>% filter(grepl("^Contrast", method)) %>% select(treatment, or_cb = or)
cmp <- res %>% filter(!grepl("^Contrast", method)) %>% inner_join(cb, by = "treatment") %>%
  mutate(ratio = or / or_cb, flag = ratio > MARGIN | ratio < 1 / MARGIN)
write_csv(cmp, "tables/exchangeability_disagreement.csv")
ab_flag <- cmp %>% filter(grepl("^Arm-based", method), flag)
dir_flag <- cmp %>% filter(grepl("^Direct", method), flag)
# The direct-only check exists only for treatments that some trial compared with the reference.
# "Agreed for all treatments" was written when it had been made for none or for some of them.
dir_done <- unique(cmp$treatment[grepl("^Direct", cmp$method)])
dir_none <- setdiff(trts, dir_done)
dir_cell <- if (!length(dir_done)) sprintf("not assessable: no treatment was compared directly with %s", REF) else
  paste0(if (nrow(dir_flag)) paste(dir_flag$treatment, collapse = ", ") else "none",
         sprintf(" (compared: %s", paste(dir_done, collapse = ", ")),
         if (length(dir_none)) sprintf("; no direct comparison with %s: %s", REF, paste(dir_none, collapse = ", ")) else "", ")")
lines <- c(
  "# Exchangeability check", "",
  sprintf("Reference: %s. Margin for disagreement: ratio of ORs outside %.2f-%.2f.", REF, 1 / MARGIN, MARGIN), "",
  "| Check | Result |", "|---|---|",
  sprintf("| Trial risk level differs by treatment (Kruskal-Wallis, descriptive) | P = %s |", ifelse(is.na(kw), "NA", format.pval(kw, digits = 2))),
  sprintf("| Comparator-arm risk vs log OR (weighted slope) | %.2f (P = %s) |", slope["slope"], format.pval(slope["p"], digits = 2)),
  sprintf("| Arm-based vs contrast-based disagree | %s |", if (any(grepl("^Arm-based", cmp$method))) (if (nrow(ab_flag)) paste(ab_flag$treatment, collapse = ", ") else "none") else "not run"),
  sprintf("| Direct-only vs network disagree | %s |", dir_cell),
  "",
  "## How to read this",
  "- Look at the figures before the numbers. If arm levels shift with a modifier but within-trial gaps stay parallel, contrasts are exchangeable and the contrast-based model is the defensible primary analysis.",
  "- If treatments were tested in trials of different risk level (figure 2) and arm-based/causal estimates disagree with contrast-based ones, the average-risk estimators partly reflect *where* each treatment was tested. Report the contrast-based NMA as primary, show the disagreement, and discuss transitivity.",
  "- If within-trial gaps change with a modifier (non-parallel lines; slope in figure 3), relative effects are not exchangeable: use meta-regression on that modifier (nma_12) or restrict the network, and downgrade for intransitivity in CINeMA.",
  "- A model running cleanly with plausible intervals does not show its assumptions hold (Tu & Hodges 2026).",
  "", "Figures: exchangeability_arms.png, exchangeability_baseline.png, exchangeability_labbe.png, exchangeability_models.png."
)
writeLines(lines, "exchangeability_report.md")
cat(paste(lines[1:10], collapse = "\n"), "\n")

# --- manuscript snippets (collected by ma-manuscript-quarto/scripts/collect_snippets.py) ----
dir.create("manuscript_snippets", showWarnings = FALSE)
mods_txt <- paste(sub("^study_level$", "trial risk level", mods), collapse = ", ")
writeLines(paste0(
  "Before choosing the network model we examined whether its exchangeability assumption was plausible ",
  "(Tu et al. 2024; Tu & Hodges 2026). We plotted the absolute outcome of every arm against candidate effect modifiers ",
  sprintf("(%s), joining arms of the same trial, and compared the trial-level risk across treatments. ", mods_txt),
  "We compared odds ratios from the contrast-based network model with those from direct evidence only",
  if (any(grepl("^Arm-based", res$method))) ", an arm-based model (pcnetmeta)" else "",
  sprintf(" and naive pooling of arms; a ratio of odds ratios outside %.2f to %.2f was taken to indicate doubtful exchangeability. ", 1 / MARGIN, MARGIN),
  "The contrast-based model was prespecified as primary."),
  "manuscript_snippets/exchangeability_methods.md")
flag_txt <- function(x, what) if (nrow(x)) sprintf("%s estimates differed from the contrast-based model for %s", what, paste(unique(x$treatment), collapse = ", ")) else sprintf("%s estimates agreed with the contrast-based model for all treatments", what)
writeLines(paste0(
  sprintf("Trial-level risk %s across treatments (P = %s). ",
          if (!is.na(kw) && kw < 0.05) "differed" else "did not differ clearly",
          ifelse(is.na(kw), "NA", format.pval(kw, digits = 2))),
  if (!length(dir_done)) sprintf("No treatment was compared directly with %s, so direct-only and network estimates could not be compared", REF) else
    paste0(if (nrow(dir_flag)) sprintf("Direct-only estimates differed from the contrast-based model for %s", paste(unique(dir_flag$treatment), collapse = ", "))
           else sprintf("Direct-only estimates agreed with the contrast-based model for %s",
                        if (length(dir_none)) paste(dir_done, collapse = ", ") else "all treatments"),
           if (length(dir_none)) sprintf("; %s had no direct comparison with %s, so this check does not cover %s",
                                         paste(dir_none, collapse = ", "), REF, if (length(dir_none) > 1) "them" else "it") else ""), ". ",
  if (any(grepl("^Arm-based", cmp$method))) paste0(flag_txt(ab_flag, "Arm-based"), ". ") else "",
  "Exchangeability plots are shown in the supplement."),
  "manuscript_snippets/exchangeability_results.md")
