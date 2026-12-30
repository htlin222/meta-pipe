# =============================================================================
# nmakit.R — one-call network meta-analysis (NMA) figures + quality report
#
#   source("nmakit.R")
#   res <- nma_run("data.csv", small_values = "undesirable", outdir = "nma_out")
#
# Pipeline: nma_read() -> nma_prepare() -> nma_fit() -> nma_rank()
#           -> nma_quality() -> nma_figures() (+ QC loop) -> nma_report()
# Every step is a plain function taking/returning lists, so it can be called
# piecewise (API) or end-to-end (nma_run / run_nma.R CLI).
# Engine: netmeta (frequentist graph-theoretical NMA, REML tau^2).
# =============================================================================

suppressPackageStartupMessages({
  library(meta)
  library(netmeta)
  library(ggplot2)
})

NMAKIT_VERSION <- "1.2.0"

# Rscript often starts in the "C" locale, which breaks UTF-8 (CJK) labels: switch to UTF-8.
if (!isTRUE(l10n_info()[["UTF-8"]])) {
  for (loc in c("C.UTF-8", "en_US.UTF-8", "zh_TW.UTF-8", "UTF-8", "English_United States.utf8"))
    if (nzchar(suppressWarnings(Sys.setlocale("LC_CTYPE", loc)))) break
}

# ---------------------------------------------------------------- defaults ----
nma_defaults <- function() list(
  # analysis
  sm            = NULL,          # OR RR RD HR MD SMD ROM ... (auto: OR binary / MD continuous)
  model         = "random",      # "random" | "common"
  method_tau    = "REML",
  reference     = NULL,          # auto: placebo/control-like name, else best-connected node
  small_values  = NULL,          # "desirable" (lower = better) | "undesirable" (higher = better)
  outcome       = "Outcome",
  mid           = NULL,          # minimal important difference on natural scale (e.g. 1.25 for OR, 0.5 for MD)
  allow_subnet  = FALSE,
  strict_names  = FALSE,         # TRUE: stop on near-duplicate treatment names (R2-CHOP vs R2CHOP)         # FALSE: stop if disconnected; TRUE: analyse largest subnetwork
  nsim          = 10000,         # resamples for SUCRA / P(best)
  seed          = 2026,
  loo           = TRUE,          # leave-one-study-out ranking stability (auto-off if > 150 studies)
  # figures
  figures       = c("network", "league", "forest", "beading"),
  extras        = c("netsplit", "rankogram", "funnel"),
  formats       = c("pdf", "png"),   # + "tiff", "svg", "eps"
  dpi           = 600,
  journal       = "double",      # "single" (3.5 in) | "onehalf" (5.5 in) | "double" (7.2 in)
  font          = "auto",        # auto -> Arial/Liberation Sans/CJK font if labels need it
  base_size     = 8,             # pt; QC enforces >= 6
  palette       = "okabe",       # okabe | viridis (extras only)
  style         = "lancet",      # lancet | bmj | heat  (journal house looks; see ma-network-meta-analysis/references/nma-figure-styles.md)
  colour_by     = NULL,          # forest markers: significance | certainty | none (default from style)
  digits        = 2,
  number_style  = NULL,          # "bmj": full-stop decimals and "1.60 (0.72 to 3.52)" intervals in any style
  league_note   = TRUE,          # FALSE: no in-figure footnote (the manuscript caption carries it)
  labels        = NULL,          # named vector: c(A = "Placebo", B = "Drug B") display names
  columns       = list(),        # explicit column mapping, e.g. list(study="trial", est="pfs_hr", lci="pfs_hr_lci", uci="pfs_hr_uci")
  scale         = list(),        # per-figure size multiplier, e.g. list(network = 1.2, league = 0.9)
  qc_loop       = TRUE,
  qc_max_iter   = 3,
  # io
  outdir        = "nma_out",
  cache         = TRUE,
  verbose       = TRUE
)

.msg <- function(cfg, ...) if (isTRUE(cfg$verbose)) message("[nmakit] ", ...)
`%||%` <- function(a, b) if (is.null(a) || length(a) == 0) b else a
.ratio_sms <- c("OR", "RR", "HR", "ROM", "IRR", "rateratio")
.is_ratio <- function(sm) sm %in% .ratio_sms

# ------------------------------------------------------------------ input -----
.aliases <- list(
  study = c("study", "studlab", "studyid", "study_id", "author", "trial", "id", "\u7814\u7a76"),
  treatment = c("treatment", "treat", "arm", "intervention", "trt", "drug", "\u7d44\u5225", "\u6cbb\u7642"),
  event = c("event", "events", "r", "responders", "n_event", "cases", "\u4e8b\u4ef6"),
  n = c("n", "total", "sample_size", "n_total", "size", "nt", "\u4eba\u6578"),
  mean = c("mean", "m", "y", "\u5e73\u5747"),
  sd = c("sd", "s", "std", "stdev", "\u6a19\u6e96\u5dee"),
  time = c("time", "persontime", "person_time", "exposure"),
  treat1 = c("treat1", "t1", "treatment1", "trt1"),
  treat2 = c("treat2", "t2", "treatment2", "trt2"),
  te = c("te", "yi", "effect", "estimate", "loghr", "logor", "lnor", "lnhr"),
  sete = c("sete", "se", "sei", "se_te", "stderr"),
  rob = c("rob", "risk_of_bias", "riskofbias", "bias"),
  est = c("est", "hr", "or", "rr", "irr", "effect_size", "point_estimate"),
  lci = c("lci", "lower", "ci_lower", "ci_low", "lower_ci", "lcl", "hr_lci", "lower95"),
  uci = c("uci", "upper", "ci_upper", "ci_high", "upper_ci", "ucl", "hr_uci", "upper95")
)

nma_read <- function(x) {
  if (is.data.frame(x)) return(as.data.frame(x))
  if (!is.character(x) || !file.exists(x)) stop("Input file not found: ", x)
  ext <- tolower(tools::file_ext(x))
  d <- switch(ext,
    csv  = utils::read.csv(x, check.names = FALSE, stringsAsFactors = FALSE, fileEncoding = "UTF-8-BOM"),
    tsv  = , txt = utils::read.delim(x, check.names = FALSE, stringsAsFactors = FALSE, fileEncoding = "UTF-8-BOM"),
    xlsx = , xls = {
      if (!requireNamespace("openxlsx", quietly = TRUE)) stop("Install openxlsx to read Excel")
      openxlsx::read.xlsx(x, check.names = FALSE)
    },
    rds  = readRDS(x),
    stop("Unsupported file type: .", ext))
  as.data.frame(d)
}

.std_names <- function(d) {
  nm <- tolower(trimws(names(d)))
  nm <- gsub("[ .\\-]+", "_", nm)
  out <- nm
  for (key in names(.aliases)) {
    hit <- which(nm %in% .aliases[[key]])
    if (length(hit) >= 1 && !(key %in% out)) out[hit[1]] <- key
  }
  names(d) <- out
  d
}

.clean_trt <- function(x) {
  x <- trimws(as.character(x))
  x <- gsub(":", "-", x, fixed = TRUE)   # ':' is netmeta's separator
  x <- gsub("\\s+", " ", x)
  x
}

# Replacing ':' with '-' must not turn two treatment nodes into one: 'A:B' and 'A-B' both became
# 'A-B', and their studies were pooled as the same treatment with no message. Two labels that
# differ only in spacing are the same label; two that meet only after the ':' replacement are
# two nodes, and the analyst has to say which they are.
.check_trt_collision <- function(x) {
  raw <- unique(gsub("\\s+", " ", trimws(as.character(x))))
  raw <- raw[!is.na(raw) & nzchar(raw)]
  cleaned <- .clean_trt(raw)
  for (k in unique(cleaned[duplicated(cleaned)]))
    stop("Treatment labels ", paste(sprintf("'%s'", raw[cleaned == k]), collapse = " and "),
         " would both be analysed as '", k, "' (':' is replaced by '-', because ':' separates the two ",
         "treatments of a comparison in netmeta). Rename one of them in the data, or give both the same ",
         "label if they are one treatment.", call. = FALSE)
  invisible(NULL)
}

# Wide arm format (treat1, event1, n1, treat2, ...) -> long
.wide_to_long <- function(d) {
  idx <- sort(unique(as.integer(sub("^treat", "", grep("^treat[0-9]+$", names(d), value = TRUE)))))
  study <- d$study %||% d$studlab %||% paste0("Study", seq_len(nrow(d)))
  rows <- lapply(idx, function(i) {
    g <- function(v) if (paste0(v, i) %in% names(d)) d[[paste0(v, i)]] else NA
    data.frame(study = study, treatment = g("treat"), event = g("event"), n = g("n"),
               mean = g("mean"), sd = g("sd"), time = g("time"), stringsAsFactors = FALSE)
  })
  out <- do.call(rbind, rows)
  out <- out[!is.na(out$treatment) & out$treatment != "", ]
  if ("rob" %in% names(d)) out$rob <- d$rob[match(out$study, study)]
  out[, colSums(!is.na(out)) > 0, drop = FALSE]
}

# Complete missing pairwise contrasts for multi-arm contrast-level trials given in standard
# trial-reference format (k - 1 rows sharing one reference arm, e.g. 3-arm oncology HR RCTs).
# Uses TE_ab = TE_a0 - TE_b0 and shared-arm variance v0 = 0.5 * min(se_i0^2), which guarantees
# positive arm variances v_i = se_i0^2 - v0 > 0 (positive-definite covariance for netmeta).
.complete_multiarm_contrasts <- function(p) {
  added_rows <- list()
  notes <- character(0)
  for (s in unique(p$studlab)) {
    sub <- p[p$studlab == s, , drop = FALSE]
    arms <- unique(c(sub$treat1, sub$treat2))
    k <- length(arms)
    need_n <- k * (k - 1L) %/% 2L
    if (k < 3L || nrow(sub) >= need_n) next
    deg <- vapply(arms, function(a) sum(sub$treat1 == a | sub$treat2 == a), 1L)
    if (nrow(sub) != k - 1L || sum(deg == nrow(sub)) != 1L) next
    ref_arm <- arms[deg == nrow(sub)][1]
    other <- character(nrow(sub)); te0 <- numeric(nrow(sub)); v0_vec <- numeric(nrow(sub))
    for (r in seq_len(nrow(sub))) {
      if (sub$treat2[r] == ref_arm) {
        other[r] <- sub$treat1[r]; te0[r] <- sub$TE[r]
      } else {
        other[r] <- sub$treat2[r]; te0[r] <- -sub$TE[r]
      }
      v0_vec[r] <- sub$seTE[r]^2
    }
    v_ref <- 0.5 * min(v0_vec)
    n_add <- 0L
    for (i in seq_len(length(other) - 1L)) {
      for (j in (i + 1L):length(other)) {
        se_ij <- sqrt(v0_vec[i] + v0_vec[j] - 2 * v_ref)
        added_rows[[length(added_rows) + 1L]] <- data.frame(
          studlab = s, treat1 = other[i], treat2 = other[j],
          TE = te0[i] - te0[j], seTE = se_ij, stringsAsFactors = FALSE
        )
        n_add <- n_add + 1L
      }
    }
    notes <- c(notes, sprintf(
      "Completed %d implied pairwise contrast(s) for %d-arm trial '%s' (shared reference '%s'; shared-arm variance approximated as 0.5 * min(seTE^2))",
      n_add, k, s, ref_arm
    ))
  }
  if (length(added_rows)) p <- rbind(p, do.call(rbind, added_rows))
  list(p = p, issues = notes)
}

#' Detect format, validate, build netmeta pairwise object.
nma_prepare <- function(data, cfg = nma_defaults()) {
  d <- nma_read(data)
  issues <- character(0)
  # explicit column mapping wins over auto-detection, e.g.
  # columns = list(study = "trial", treat1 = "intervention", treat2 = "comparator",
  #                est = "pfs_hr", lci = "pfs_hr_lci", uci = "pfs_hr_uci")
  if (length(cfg$columns)) {
    miss <- setdiff(unlist(cfg$columns), names(d))
    if (length(miss)) stop("columns mapping refers to missing column(s): ", paste(miss, collapse = ", "))
    for (k in names(cfg$columns)) d[[paste0(".map_", k)]] <- d[[cfg$columns[[k]]]]
    d <- d[, grepl("^\\.map_", names(d)), drop = FALSE]; names(d) <- sub("^\\.map_", "", names(d))
  }
  d <- .std_names(d)
  # contrast data given as intervention/comparator
  if (!"treat1" %in% names(d) && all(c("intervention", "comparator") %in% tolower(names(d)))) {
    names(d)[tolower(names(d)) == "intervention"] <- "treat1"; names(d)[tolower(names(d)) == "comparator"] <- "treat2"
  }
  if ("treatment" %in% names(d) && !"treat1" %in% names(d) && "comparator" %in% names(d)) {
    names(d)[names(d) == "treatment"] <- "treat1"; names(d)[names(d) == "comparator"] <- "treat2"
  }
  # effect estimate + 95% CI on the natural scale (HR/OR/RR, or MD) -> TE, seTE
  if ("treat1" %in% names(d) && !all(c("te", "sete") %in% names(d)) && all(c("est", "lci", "uci") %in% names(d))) {
    sm0 <- cfg$sm %||% stop("Effect + CI columns found: set sm (e.g. 'HR') so they can be put on the analysis scale.")
    ok <- stats::complete.cases(d[, c("est", "lci", "uci")])
    if (any(!ok)) { issues <- c(issues, sprintf("Dropped %d rows with missing estimate/CI", sum(!ok))); d <- d[ok, ] }
    if (.is_ratio(sm0)) {
      if (any(d$est <= 0 | d$lci <= 0 | d$uci <= 0)) stop("Ratio estimates/CIs must be > 0")
      d$te <- log(d$est); d$sete <- (log(d$uci) - log(d$lci)) / (2 * stats::qnorm(0.975))
    } else { d$te <- d$est; d$sete <- (d$uci - d$lci) / (2 * stats::qnorm(0.975)) }
    issues <- c(issues, sprintf("TE/seTE derived from %s and 95%% CI (%s scale)", sm0, if (.is_ratio(sm0)) "log" else "natural"))
  }

  if (!"study" %in% names(d) && !("treat1" %in% names(d) && "te" %in% names(d)))
    stop("No study column found. Expected one of: ", paste(.aliases$study, collapse = ", "))

  fmt <- if (all(c("treat1", "treat2", "te", "sete") %in% names(d))) "contrast"
         else if ("treat1" %in% names(d) && any(grepl("^(event|mean)[0-9]+$", names(d)))) "wide"
         else if (all(c("treatment", "event", "n") %in% names(d))) "long_binary"
         else if (all(c("treatment", "mean", "sd", "n") %in% names(d))) "long_continuous"
         else if (all(c("treatment", "event", "time") %in% names(d))) "long_rate"
         else stop("Cannot detect data format. Columns seen: ", paste(names(d), collapse = ", "),
                   ". See ma-network-meta-analysis/references/nmakit-data-format.md")

  if (fmt == "wide") {
    d <- .wide_to_long(d)
    fmt <- if ("event" %in% names(d) && "n" %in% names(d)) "long_binary"
           else if ("mean" %in% names(d)) "long_continuous" else "long_rate"
  }

  rob <- NULL
  if (fmt == "contrast") {
    .check_trt_collision(c(d$treat1, d$treat2))
    d$treat1 <- .clean_trt(d$treat1); d$treat2 <- .clean_trt(d$treat2)
    d$study <- as.character(d$study %||% paste0("Study", seq_len(nrow(d))))
    bad <- is.na(d$te) | is.na(d$sete) | d$sete <= 0
    if (any(bad)) { issues <- c(issues, sprintf("Dropped %d contrast rows with missing TE or SE <= 0", sum(bad))); d <- d[!bad, ] }
    sm <- cfg$sm %||% { issues <- c(issues, "sm not given for contrast data; assumed MD. Set sm (e.g. HR, OR) for log-scale effects."); "MD" }
    p <- data.frame(studlab = d$study, treat1 = d$treat1, treat2 = d$treat2, TE = as.numeric(d$te),
                    seTE = as.numeric(d$sete), stringsAsFactors = FALSE)
    mc <- .complete_multiarm_contrasts(p)
    p <- mc$p
    if (length(mc$issues)) issues <- c(issues, mc$issues)
    if ("rob" %in% names(d)) rob <- tapply(d$rob, d$study, function(v) v[1])
  } else {
    .check_trt_collision(d$treatment)
    d$treatment <- .clean_trt(d$treatment)
    d$study <- as.character(d$study)
    need <- switch(fmt, long_binary = c("event", "n"), long_continuous = c("mean", "sd", "n"), long_rate = c("event", "time"))
    miss <- !stats::complete.cases(d[, need, drop = FALSE])
    if (any(miss)) { issues <- c(issues, sprintf("Dropped %d arms with missing %s", sum(miss), paste(need, collapse = "/"))); d <- d[!miss, ] }
    # Arm-level events are counts: r ~ Binomial(n, p), or Poisson for events per person-time [dias2013].
    # 10.5 events of 40 is not an observation from either. The odds ratio formula still returns a
    # number for it, so nothing stopped; nma_15 (the same data, exact likelihood) rejects it.
    cnt <- intersect(switch(fmt, long_binary = c("event", "n"), long_rate = "event", character(0)), names(d))
    for (v in cnt) {
      x <- d[[v]]
      bad <- if (is.numeric(x)) !is.finite(x) | x != floor(x) else rep(TRUE, nrow(d))
      if (any(bad)) stop("Column '", v, "' must hold whole-number counts; not so in: ",
                         paste(unique(d$study[bad]), collapse = ", "),
                         ". Counts adjusted for clustering or imputed from percentages have to be rounded ",
                         "explicitly in the extraction sheet, or the trial entered as a contrast (TE, seTE).", call. = FALSE)
    }
    if (fmt == "long_binary") {
      bad <- d$event < 0 | d$event > d$n | d$n <= 0
      if (any(bad)) stop("Invalid binary data (event > n, negative, or n <= 0) in: ",
                         paste(unique(d$study[bad]), collapse = ", "))
    }
    if (fmt == "long_rate" && (!is.numeric(d$time) || any(!is.finite(d$time) | d$time <= 0 | d$event < 0)))
      stop("Invalid rate data (negative events, or person-time missing, non-numeric or <= 0)")
    if (fmt == "long_continuous" && any(d$sd <= 0)) stop("SD <= 0 in: ", paste(unique(d$study[d$sd <= 0]), collapse = ", "))
    dup <- duplicated(d[, c("study", "treatment")])
    if (any(dup)) stop("Duplicated treatment within study (merge arms first): ",
                       paste(unique(d$study[dup]), collapse = ", "))
    one <- names(which(table(d$study) < 2))
    if (length(one)) { issues <- c(issues, paste("Dropped single-arm studies:", paste(one, collapse = ", "))); d <- d[!d$study %in% one, ] }
    lc <- tolower(d$treatment); clash <- tapply(d$treatment, lc, function(v) length(unique(v)))
    if (any(clash > 1)) issues <- c(issues, "Treatment names differ only by case: check spelling/harmonisation")

    sm <- cfg$sm %||% switch(fmt, long_binary = "OR", long_continuous = "MD", long_rate = "IRR")
    p <- switch(fmt,
      long_binary = meta::pairwise(treat = treatment, event = event, n = n, studlab = study, data = d, sm = sm),
      long_continuous = meta::pairwise(treat = treatment, mean = mean, sd = sd, n = n, studlab = study, data = d, sm = sm),
      long_rate = meta::pairwise(treat = treatment, event = event, time = time, studlab = study, data = d, sm = sm))
    if ("rob" %in% names(d)) rob <- tapply(d$rob, d$study, function(v) v[1])
  }

  # near-duplicate treatment names (differ only by case, spaces or punctuation): likely one treatment
  allt <- unique(c(p$treat1, p$treat2)); key <- gsub("[^[:alnum:]]", "", tolower(allt))
  dupk <- unique(key[duplicated(key)])
  for (k in dupk) issues <- c(issues, sprintf("Treatment names look like the same treatment: %s. Harmonise them (or pass labels) before trusting results.",
                                              paste(sprintf("'%s'", allt[key == k]), collapse = " vs ")))
  if (length(dupk) && isTRUE(cfg$strict_names)) stop(utils::tail(issues, 1))
  # connectivity
  nc <- netmeta::netconnection(p$treat1, p$treat2, p$studlab)
  subnet_info <- NULL
  if (nc$n.subnets > 1) {
    sn <- nc$subnet  # subnetwork membership of each comparison row
    trts <- lapply(sort(unique(sn)), function(k) sort(unique(c(nc$treat1[sn == k], nc$treat2[sn == k]))))
    subnet_info <- vapply(trts, paste, "", collapse = ", ")
    msg <- paste0("Network is disconnected (", nc$n.subnets, " subnetworks): ",
                  paste(sprintf("[%s]", subnet_info), collapse = " "))
    if (!isTRUE(cfg$allow_subnet)) stop(msg, ". Set allow_subnet = TRUE to analyse the largest subnetwork.")
    big <- trts[[which.max(lengths(trts))]]
    keep <- p$treat1 %in% big & p$treat2 %in% big
    p <- p[keep, ]
    issues <- c(issues, paste(msg, "-> analysed largest subnetwork only"))
  }

  .check_rob_labels(rob)
  structure(list(pairwise = p, format = fmt, sm = sm, arms = if (fmt != "contrast") d else NULL,
                 rob = rob, issues = issues), class = "nma_prep")
}

# ------------------------------------------------------------------- fit ------
# Reference treatment when cfg$reference is not set. A treatment is taken as the control only
# when its WHOLE name is a control name ("Placebo", "Usual care", "No contact", ...). The pattern
# used to be searched anywhere in the name, so "Isocarboxazid" (i-SOC-arboxazid), "Controlled-release
# oxycodone" and "Pembrolizumab + standard chemo" were each picked as the reference, without a
# message. Two control-named treatments are not chosen between: the run stops and asks.
.control_names <- paste0(
  "^(placebo|control|controls|usual care|standard care|standard of care|standard treatment|",
  "treatment as usual|tau|no treatment|no intervention|no contact|sham|vehicle|waiting list|wait list|waitlist|",
  "best supportive care|supportive care|bsc|soc|observation|",
  "\u5b89\u6170\u5291|\u5c0d\u7167|\u5e38\u898f\u6cbb\u7642|\u5e38\u898f\u7167\u8b77)(( control)? group|\u7d44)?$")
.guess_reference <- function(pw) {
  trts <- sort(unique(c(pw$treat1, pw$treat2)))
  key <- trimws(gsub("[[:space:]_.-]+", " ", tolower(trts)))
  hit <- trts[grepl(.control_names, key, perl = TRUE)]
  if (length(hit) > 1) stop("reference not set and more than one treatment is named like a control (",
                            paste(hit, collapse = ", "), "): set reference = to one of them.", call. = FALSE)
  if (length(hit) == 1) {
    message("reference not set: using '", hit, "' (named like a control). Set reference = to choose another.")
    return(hit)
  }
  k <- vapply(trts, function(t) length(unique(pw$studlab[pw$treat1 == t | pw$treat2 == t])), 1)
  ref <- names(which.max(k))[1]
  message("reference not set and no treatment is named like a control: using '", ref,
          "', the treatment in the most studies (", max(k), "). Set reference = to choose another.")
  ref
}

# netmeta call that works for meta::pairwise objects (keeps n per arm) and plain contrast data
.netmeta <- function(pw, ...) {
  if (inherits(pw, "pairwise")) netmeta::netmeta(pw, ...)
  else netmeta::netmeta(TE = pw$TE, seTE = pw$seTE, treat1 = pw$treat1, treat2 = pw$treat2, studlab = pw$studlab, ...)
}

nma_fit <- function(prep, cfg = nma_defaults()) {
  if (is.null(cfg$small_values)) {
    warning("small_values not set: assuming 'desirable' (lower values = better, e.g. mortality, adverse events). ",
            "Set 'undesirable' for outcomes where higher is better (e.g. response, abstinence).", call. = FALSE)
    cfg$small_values <- "desirable"
  }
  pw <- prep$pairwise
  trts <- unique(c(pw$treat1, pw$treat2))
  ref <- cfg$reference %||% .guess_reference(pw)
  if (!ref %in% trts) stop("reference '", ref, "' not among treatments: ", paste(sort(trts), collapse = ", "))
  args <- list(pw, sm = prep$sm, common = TRUE, random = TRUE, reference.group = ref,
               method.tau = cfg$method_tau, small.values = cfg$small_values,
               prediction = TRUE, details.chkmultiarm = FALSE, warn = FALSE)
  tryCatch(do.call(.netmeta, args), error = function(e) {
    args$method.tau <- "DL"
    warning("REML failed (", conditionMessage(e), "); fell back to DerSimonian-Laird.", call. = FALSE)
    do.call(.netmeta, args)
  })
}

# Fast contrast-based GLS NMA (Lu-Ades / Ruecker equivalent; tau^2 held fixed).
# Reproduces netmeta point estimates and P-scores to 1e-4 when tau^2 is the same.
# Used for leave-one-study-out ranking stability (~100x faster than refitting netmeta).
.fast_nma <- function(pw, tau2 = 0) {
  trts <- sort(unique(c(pw$treat1, pw$treat2))); ref <- trts[1]; P <- length(trts) - 1
  ys <- list(); Xs <- list(); Vs <- list()
  for (s in unique(pw$studlab)) {
    d <- pw[pw$studlab == s, c("treat1", "treat2", "TE", "seTE")]
    arms <- unique(c(d$treat1, d$treat2)); k <- length(arms)
    getTE <- function(a, b) { r <- which(d$treat1 == a & d$treat2 == b); if (length(r)) return(d$TE[r[1]]); -d$TE[which(d$treat1 == b & d$treat2 == a)[1]] }
    if (k == 2) { base <- d$treat2[1]; others <- d$treat1[1]; sa <- stats::setNames(rep(d$seTE[1]^2 / 2, 2), c(base, others)) }
    else {
      A <- t(apply(d[, c("treat1", "treat2")], 1, function(r) as.numeric(arms %in% r)))
      sa <- stats::setNames(pmax(as.numeric(qr.solve(A, d$seTE^2)), 1e-10), arms); base <- arms[1]; others <- arms[-1]
    }
    y <- vapply(others, function(o) getTE(o, base), 0)
    X <- matrix(0, length(others), P, dimnames = list(NULL, trts[-1]))
    for (i in seq_along(others)) { if (others[i] != ref) X[i, others[i]] <- 1; if (base != ref) X[i, base] <- X[i, base] - 1 }
    V <- matrix(sa[base] + tau2 / 2, length(others), length(others)); diag(V) <- sa[base] + sa[others] + tau2
    ys[[s]] <- y; Xs[[s]] <- X; Vs[[s]] <- V
  }
  y <- unlist(ys); X <- do.call(rbind, Xs)
  W <- matrix(0, length(y), length(y)); pos <- 0
  for (V in Vs) { idx <- pos + seq_len(nrow(V)); W[idx, idx] <- solve(V); pos <- pos + nrow(V) }
  XtW <- crossprod(X, W); C <- solve(XtW %*% X); b <- C %*% XtW %*% y
  Cf <- matrix(0, P + 1, P + 1, dimnames = list(trts, trts)); Cf[-1, -1] <- C
  list(theta = stats::setNames(c(0, as.numeric(b)), trts), cov = Cf)
}

.fast_pscore <- function(f, small = "desirable") {
  th <- f$theta; C <- f$cov; n <- length(th)
  D <- outer(th, th, "-"); Vd <- outer(diag(C), diag(C), "+") - 2 * C
  Z <- -D / sqrt(pmax(Vd, 1e-12)); if (small != "desirable") Z <- -Z
  Pm <- stats::pnorm(Z); diag(Pm) <- 0
  rowSums(Pm) / (n - 1)
}

# ---------------------------------------------------------------- ranking -----
nma_rank <- function(net, cfg = nma_defaults()) {
  rnd <- cfg$model == "random"
  ps  <- netmeta::netrank(net, small.values = cfg$small_values %||% "desirable")
  pscore <- if (rnd) ps$ranking.random else ps$ranking.common
  set.seed(cfg$seed)
  rg <- netmeta::rankogram(net, nsim = cfg$nsim, common = !rnd, random = rnd,
                           small.values = cfg$small_values %||% "desirable")
  sucra <- if (rnd) rg$ranking.random else rg$ranking.common
  rmat  <- if (rnd) rg$ranking.matrix.random else rg$ranking.matrix.common
  mrank <- if (rnd) rg$meanranks.random else rg$meanranks.common
  # netmeta < 3 has no meanranks.* in rankogram(): derive the mean rank from the rank-probability matrix
  if (is.null(mrank)) mrank <- setNames(as.numeric(rmat %*% seq_len(ncol(rmat))), rownames(rmat))
  trts <- names(pscore)
  tab <- data.frame(treatment = trts, Pscore = as.numeric(pscore),
                    SUCRA = as.numeric(sucra[trts]), Pbest = as.numeric(rmat[trts, 1]),
                    mean_rank = as.numeric(mrank[trts]), stringsAsFactors = FALSE)
  # 95% rank interval from the resampled rank distribution
  cum <- t(apply(rmat[trts, , drop = FALSE], 1, cumsum))
  tab$rank_lower <- apply(cum, 1, function(p) which(p >= 0.025)[1])
  tab$rank_upper <- apply(cum, 1, function(p) which(p >= 0.975)[1])
  tab$ci <- sprintf("%d-%d", tab$rank_lower, tab$rank_upper)
  tab <- tab[order(-tab$Pscore), ]
  tab$rank <- seq_len(nrow(tab))
  rownames(tab) <- NULL
  list(table = tab, rank_matrix = rmat, order = tab$treatment)
}

# ----------------------------------------------------------------- tables -----
.tf <- function(x, sm) if (.is_ratio(sm)) exp(x) else x
.fmt <- function(x, d) { x[!is.na(x) & abs(x) < 0.5 * 10^-d] <- 0; formatC(x, format = "f", digits = d) }
.fmt_ci <- function(te, lo, hi, sm, d, sep = if (.is_ratio(sm)) "\u2013" else " to ") {
  ifelse(is.na(te), "",
         sprintf("%s (%s%s%s)", .fmt(.tf(te, sm), d), .fmt(.tf(lo, sm), d), sep, .fmt(.tf(hi, sm), d)))
}

#' League table: row treatment vs column treatment.
#' Lower triangle = NMA estimate; upper triangle = direct (pairwise) estimate.
nma_league <- function(net, rank, cfg = nma_defaults()) {
  rnd <- cfg$model == "random"; sm <- net$sm; d <- cfg$digits
  ord <- rank$order
  g <- function(nm) { m <- net[[paste0(nm, if (rnd) ".random" else ".common")]]; m[ord, ord] }
  TE <- g("TE"); LO <- g("lower"); HI <- g("upper")
  TEd <- g("TE.direct"); LOd <- g("lower.direct"); HId <- g("upper.direct")
  n <- length(ord)
  cells <- expand.grid(i = seq_len(n), j = seq_len(n))
  cells$row <- ord[cells$i]; cells$col <- ord[cells$j]
  cells$part <- ifelse(cells$i == cells$j, "diag", ifelse(cells$i > cells$j, "nma", "direct"))
  pick <- function(A, B) ifelse(cells$part == "nma", A[cbind(cells$i, cells$j)],
                         ifelse(cells$part == "direct", B[cbind(cells$i, cells$j)], NA))
  cells$TE <- pick(TE, TEd); cells$lower <- pick(LO, LOd); cells$upper <- pick(HI, HId)
  cells$est <- ifelse(is.na(cells$TE), "", .fmt(.tf(cells$TE, sm), d))
  cells$ci  <- ifelse(is.na(cells$TE), "", sprintf("(%s, %s)", .fmt(.tf(cells$lower, sm), d), .fmt(.tf(cells$upper, sm), d)))
  cells$sig <- !is.na(cells$TE) & (cells$lower > 0 | cells$upper < 0)
  # orient: positive "benefit" = row better than column
  sv <- cfg$small_values %||% "desirable"
  cells$benefit <- if (sv == "desirable") -cells$TE else cells$TE
  # matrix form for csv/xlsx
  M <- matrix("", n, n, dimnames = list(ord, ord))
  for (k in seq_len(nrow(cells))) {
    M[cells$i[k], cells$j[k]] <- if (cells$part[k] == "diag") cells$row[k]
                                 else if (cells$est[k] == "") "\u2013"
                                 else paste(cells$est[k], cells$ci[k])
  }
  list(cells = cells, matrix = M, order = ord)
}

#' Effects of every treatment vs reference (+ prediction interval)
nma_vs_reference <- function(net, rank, cfg = nma_defaults()) {
  rnd <- cfg$model == "random"; ref <- net$reference.group
  sfx <- if (rnd) ".random" else ".common"
  trts <- rank$order
  te <- net[[paste0("TE", sfx)]][trts, ref]; se <- net[[paste0("seTE", sfx)]][trts, ref]
  lo <- net[[paste0("lower", sfx)]][trts, ref]; hi <- net[[paste0("upper", sfx)]][trts, ref]
  plo <- if (rnd) net$lower.predict[trts, ref] else rep(NA, length(trts))
  phi <- if (rnd) net$upper.predict[trts, ref] else rep(NA, length(trts))
  kdir <- vapply(trts, function(t) if (t == ref) NA_integer_ else
    length(unique(net$studlab[(net$treat1 == t & net$treat2 == ref) | (net$treat1 == ref & net$treat2 == t)])), integer(1))
  data.frame(treatment = trts, TE = te, seTE = se, lower = lo, upper = hi,
             lower.pred = plo, upper.pred = phi, k_direct = kdir,
             Pscore = rank$table$Pscore[match(trts, rank$table$treatment)],
             is_ref = trts == ref, stringsAsFactors = FALSE)
}

# --------------------------------------------------------------- quality ------
.verdict <- function(level) c(ok = "no concerns", some = "some concerns", major = "major concerns", na = "not assessable")[level]

nma_quality <- function(net, rank, prep, cfg = nma_defaults()) {
  rnd <- cfg$model == "random"; sm <- net$sm
  q <- list()
  # geometry
  q$geometry <- list(
    n_studies = net$k, n_treatments = net$n, n_comparisons_pairwise = net$m,
    n_designs = length(unique(net$designs)), n_multiarm = sum(net$narms > 2),
    n_direct_pairs = sum(net$A.matrix[upper.tri(net$A.matrix)] > 0),
    n_possible_pairs = net$n * (net$n - 1) / 2,
    total_participants = if (!is.null(net$n.trts)) sum(net$n.trts, na.rm = TRUE) else NA,
    reference = net$reference.group,
    star_shaped = all(net$A.matrix[upper.tri(net$A.matrix)][net$A.matrix[upper.tri(net$A.matrix)] > 0] >= 0) &&
      sum(net$A.matrix[upper.tri(net$A.matrix)] > 0) == net$n - 1)
  q$geometry$density <- q$geometry$n_direct_pairs / q$geometry$n_possible_pairs
  # a tree (e.g. star-shaped: everything vs one comparator) has no closed loops
  q$geometry$closed_loops <- q$geometry$n_direct_pairs > net$n - 1 || any(net$narms > 2)
  single <- names(which(net$k.trts == 1))
  q$geometry$treatments_single_study <- single

  # heterogeneity
  I2 <- net$I2; tau <- net$tau
  q$heterogeneity <- list(tau2 = net$tau2, tau = tau, I2 = I2, I2_lower = net$lower.I2, I2_upper = net$upper.I2,
                          Q = net$Q, df = net$df.Q, p = net$pval.Q, method_tau = net$method.tau,
                          level = if (is.na(I2)) "ok" else if (I2 >= 0.75) "major" else if (I2 >= 0.5) "some" else "ok")

  # global inconsistency (design-by-treatment)
  dd <- tryCatch(netmeta::decomp.design(net), error = function(e) NULL)
  if (!is.null(dd)) {
    bt <- dd$Q.decomp["Between designs", ]; btr <- dd$Q.inc.random
    pglob <- if (rnd) btr$pval else bt$pval
    q$inconsistency_global <- list(Q_between_common = bt$Q, df = bt$df, p_common = bt$pval,
                                   Q_between_random = btr$Q, p_random = btr$pval,
                                   level = if (is.na(pglob)) "ok" else if (pglob < 0.05) "major" else if (pglob < 0.10) "some" else "ok")
  } else q$inconsistency_global <- list(level = "ok", note = "No closed loops: inconsistency not assessable")

  # local inconsistency (SIDE / node-splitting via back-calculation)
  ns <- tryCatch(netmeta::netsplit(net), error = function(e) NULL)
  split_tab <- NULL
  if (!is.null(ns)) {
    pick <- if (rnd) "random" else "common"
    cmp <- ns[[paste0("compare.", pick)]]; dir <- ns[[paste0("direct.", pick)]]; ind <- ns[[paste0("indirect.", pick)]]
    nm <- ns[[pick]]
    split_tab <- data.frame(comparison = cmp$comparison, k = ns$k,
                            prop_direct = ns[[paste0("prop.", pick)]],
                            nma_TE = nm$TE, nma_lower = nm$lower, nma_upper = nm$upper,
                            direct_TE = dir$TE, direct_lower = dir$lower, direct_upper = dir$upper,
                            indirect_TE = ind$TE, indirect_lower = ind$lower, indirect_upper = ind$upper,
                            diff = cmp$TE, diff_lower = cmp$lower, diff_upper = cmp$upper, p = cmp$p,
                            stringsAsFactors = FALSE)
    split_tab <- split_tab[!is.na(split_tab$p), ]
  }
  q$inconsistency_local <- split_tab
  q$n_split_flag <- if (is.null(split_tab)) 0 else sum(split_tab$p < 0.10)

  # small-study effects (comparison-adjusted funnel Egger), needs >= 10 studies
  q$small_study <- list(assessable = net$k >= 10)
  if (net$k >= 10) {
    fe <- tryCatch({
      grDevices::pdf(NULL); on.exit(grDevices::dev.off(), add = TRUE)
      f <- meta::funnel(net, order = rev(rank$order))
      x <- f$TE.adj; s <- f$seTE
      fit <- stats::lm(I(x / s) ~ I(1 / s))
      sm_ <- summary(fit)$coefficients
      list(egger_intercept = sm_[1, 1], egger_p = sm_[1, 4])
    }, error = function(e) list(note = paste("funnel failed:", conditionMessage(e))))
    q$small_study <- c(q$small_study, fe)
    # a test that did not run is "not assessable", not "no concerns"
    q$small_study$level <- if (is.null(fe$egger_p) || is.na(fe$egger_p)) "na" else if (fe$egger_p < 0.10) "some" else "ok"
  } else {
    # Funnel-asymmetry tests are not used with fewer than 10 studies [sterne2011; chaimani2013]:
    # the check was not done, and the checklist must say so.
    q$small_study$level <- "na"
    q$small_study$note <- sprintf("%d studies: fewer than the 10 needed for a funnel-asymmetry test", net$k)
  }

  # ranking robustness: P-score vs SUCRA agreement + leave-one-study-out
  rt <- rank$table
  q$ranking <- list(spearman_pscore_sucra = suppressWarnings(stats::cor(rt$Pscore, rt$SUCRA, method = "spearman")),
                    top = rt$treatment[1], top_pscore = rt$Pscore[1],
                    top_gap = if (nrow(rt) > 1) rt$Pscore[1] - rt$Pscore[2] else NA)
  if (isTRUE(cfg$loo) && net$k <= 400 && net$k >= 4) {
    studs <- unique(net$studlab)
    base_rank <- stats::setNames(rt$rank, rt$treatment)
    shifts <- matrix(NA_real_, length(studs), length(base_rank), dimnames = list(studs, names(base_rank)))
    top_same <- logical(length(studs))
    pw <- as.data.frame(prep$pairwise)[, c("studlab", "treat1", "treat2", "TE", "seTE")]
    pw <- pw[is.finite(pw$TE) & is.finite(pw$seTE), ]
    tau2 <- if (rnd) net$tau2 else 0
    for (s in seq_along(studs)) {
      sub <- pw[pw$studlab != studs[s], ]
      r <- tryCatch({
        if (length(unique(c(sub$treat1, sub$treat2))) < net$n ||
            netmeta::netconnection(sub$treat1, sub$treat2, sub$studlab)$n.subnets > 1) NULL else {
          v <- .fast_pscore(.fast_nma(sub, tau2), cfg$small_values %||% "desirable")
          stats::setNames(rank(-v), names(v))
        }
      }, error = function(e) NULL)
      if (!is.null(r)) {
        com <- intersect(names(r), names(base_rank))
        shifts[s, com] <- abs(r[com] - base_rank[com])
        top_same[s] <- names(which.min(r)) == rt$treatment[1]
      } else top_same[s] <- NA
    }
    # leave-one-out runs that could be done (removing the study kept every treatment and a connected network)
    q$ranking$loo_n <- sum(!is.na(top_same))
    q$ranking$loo_max_shift <- apply(shifts, 2, function(v) if (all(is.na(v))) NA_real_ else max(v, na.rm = TRUE))
    q$ranking$loo_top_stable <- if (q$ranking$loo_n > 0) mean(top_same, na.rm = TRUE) else NA_real_
    q$ranking$loo_influential <- studs[!is.na(top_same) & !top_same]
  }

  # CINeMA-style automated pre-assessment of every NMA comparison
  q$cinema <- .cinema_table(net, rank, prep, split_tab, cfg)

  # overall flags
  loops <- q$geometry$closed_loops
  if (!loops) q$inconsistency_global <- list(level = "na", note = "No closed loops (tree/star network): inconsistency not assessable")
  q$flags <- c(
    heterogeneity = if (q$heterogeneity$df == 0 || is.na(q$heterogeneity$I2)) "na" else q$heterogeneity$level,
    inconsistency_global = if (!loops) "na" else q$inconsistency_global$level,
    inconsistency_local = if (!loops || is.null(split_tab) || !nrow(split_tab)) "na" else if (q$n_split_flag > 0) "some" else "ok",
    small_study = q$small_study$level,
    sparse = if (length(single) > 0 || q$geometry$density < 0.25) "some" else "ok",
    # ranking stability was checked only if at least one leave-one-study-out run was possible
    ranking = if (is.null(q$ranking$loo_top_stable) || is.na(q$ranking$loo_top_stable)) "na"
              else if (q$ranking$loo_top_stable < 0.9) "some" else "ok")
  q
}

# Study-level risk of bias -> 1 (low), 2 (some concerns), 3 (high); NA = not assessed.
# "High risk", "Low risk of bias" and "Some concerns" are the labels RoB 2 itself uses: read the
# judgement, whatever follows it. A label that is not understood must not count as "no bias"
# (see .check_rob_labels).
.rob_missing <- function(v) { v <- tolower(trimws(as.character(v))); is.na(v) | v %in% c("", "na", "n/a", "nr", "not assessed", "not rated") }
.rob_score <- function(v) {
  v <- tolower(trimws(as.character(v)))
  v <- trimws(gsub("[^a-z0-9]+", " ", v))
  v <- trimws(sub("( risk)?( of bias)?$", "", sub(" concerns?$", "", v)))
  ifelse(v %in% c("low", "l", "1", "green"), 1,
  ifelse(v %in% c("some", "unclear", "moderate", "m", "2", "yellow"), 2,
  ifelse(v %in% c("high", "h", "3", "red", "critical", "serious"), 3, NA)))
}
.check_rob_labels <- function(rob) {
  if (is.null(rob)) return(invisible(NULL))
  lab <- trimws(as.character(rob))
  bad <- unique(lab[!.rob_missing(lab) & is.na(.rob_score(lab))])
  if (length(bad)) stop("Risk-of-bias label(s) not understood: ", paste(sprintf("'%s'", bad), collapse = ", "),
                        ". Use low / some concerns / high (with or without 'risk' or 'risk of bias'), ",
                        "1 / 2 / 3, or leave the cell empty for a study that was not assessed.", call. = FALSE)
  invisible(NULL)
}

.cinema_table <- function(net, rank, prep, split_tab, cfg) {
  rnd <- cfg$model == "random"; sfx <- if (rnd) ".random" else ".common"; sm <- net$sm
  trts <- rank$order; pairs <- utils::combn(trts, 2)
  null <- 0
  mid <- if (is.null(cfg$mid)) NULL else if (.is_ratio(sm)) abs(log(cfg$mid)) else abs(cfg$mid)
  # contribution-weighted risk of bias (within-study bias domain)
  contrib <- NULL
  if (!is.null(prep$rob) && net$n <= 15) {
    contrib <- tryCatch(netmeta::netcontrib(net, common = !rnd, random = rnd), error = function(e) NULL)
  }
  rows <- lapply(seq_len(ncol(pairs)), function(k) {
    a <- pairs[1, k]; b <- pairs[2, k]
    te <- net[[paste0("TE", sfx)]][a, b]; lo <- net[[paste0("lower", sfx)]][a, b]; hi <- net[[paste0("upper", sfx)]][a, b]
    plo <- if (rnd) net$lower.predict[a, b] else NA; phi <- if (rnd) net$upper.predict[a, b] else NA
    # imprecision
    crosses_null <- lo < null & hi > null
    imp <- if (is.null(mid)) { if (crosses_null) "some" else "ok" } else {
      if (lo < -mid && hi > mid) "major" else if (crosses_null || (lo < -mid & hi > -mid & te < 0) || (hi > mid & lo < mid & te > 0)) "some" else "ok" }
    # heterogeneity: does the prediction interval change the conclusion vs the CI?
    # Without a prediction interval (common-effect model, or too few studies for netmeta to
    # give one) the comparison of the two intervals was not made: not assessed, never "ok".
    het <- if (!rnd || is.na(plo) || is.na(phi)) "not assessed" else {
      pi_null <- plo < null & phi > null
      if (!crosses_null && pi_null) "some" else if (!is.null(mid) && plo < -mid && phi > mid && !(lo < -mid && hi > mid)) "some" else "ok" }
    # incoherence
    inc <- "not assessable"
    if (!is.null(split_tab)) {
      hit <- split_tab[split_tab$comparison %in% c(paste(a, b, sep = ":"), paste(b, a, sep = ":")), ]
      if (nrow(hit)) inc <- if (hit$p[1] < 0.05) "major" else if (hit$p[1] < 0.10) "some" else "ok"
    }
    # within-study bias
    wsb <- "not assessed"
    if (!is.null(contrib) && !is.null(prep$rob)) {
      cm <- if (rnd) contrib$random else contrib$common
      rn <- rownames(cm); key <- c(paste(a, b, sep = ":"), paste(b, a, sep = ":"))
      ri <- which(rn %in% key)
      if (length(ri)) {
        w <- cm[ri[1], ]; w <- w / sum(w)
        # direct comparison columns -> mean RoB score of studies in that comparison
        sc <- vapply(colnames(cm), function(cc) {
          tt <- strsplit(cc, ":", fixed = TRUE)[[1]]
          ss <- unique(net$studlab[(net$treat1 == tt[1] & net$treat2 == tt[2]) | (net$treat1 == tt[2] & net$treat2 == tt[1])])
          mean(.rob_score(prep$rob[ss]))          # NA when a study of this comparison has no rating
        }, numeric(1))
        # Contribution-weighted mean score; the cut-offs 1.5 and 2.25 are pipeline settings
        # [nikolakopoulou2020]. A comparison that contributes but has an unrated study leaves the
        # domain "not assessed": dropping its weight (as before) pulled the mean towards "no concerns".
        if (!any(is.na(sc) & w > 1e-8)) {
          s <- sum((w * sc)[w > 1e-8])
          wsb <- if (s < 1.5) "ok" else if (s <= 2.25) "some" else "major"
        }
      }
    }
    # Reporting bias and indirectness are judgements about the review and the trials' populations:
    # nothing here assesses them, and the table says so [nikolakopoulou2020].
    doms <- c(within_study_bias = wsb, reporting_bias = "not assessed", indirectness = "not assessed",
              imprecision = imp, heterogeneity = het, incoherence = inc)
    data.frame(comparison = paste(a, "vs", b), estimate = .fmt_ci(te, lo, hi, sm, cfg$digits),
               prediction = if (rnd) .fmt_ci(te, plo, phi, sm, cfg$digits) else "",
               within_study_bias = .verdict2(wsb), reporting_bias = .verdict2(doms[["reporting_bias"]]),
               indirectness = .verdict2(doms[["indirectness"]]), imprecision = .verdict2(imp),
               heterogeneity = .verdict2(het), incoherence = .verdict2(inc),
               domains_assessed = sprintf("%d of %d", sum(doms %in% c("ok", "some", "major")), length(doms)),
               confidence = .cinema_confidence(doms), stringsAsFactors = FALSE)
  })
  do.call(rbind, rows)
}
# Confidence in one network estimate from the levels of concern in the six CINeMA domains
# (within-study bias, reporting bias, indirectness, imprecision, heterogeneity, incoherence).
# CINeMA's output is the table of concerns; a reviewer "may" then summarise it by starting at
# High and dropping one level per domain with some concerns and two per domain with major
# concerns, judging related domains jointly [nikolakopoulou2020]. That summary needs a judgement
# in every domain: a domain that was not assessed is not a domain without concerns, so with any
# such domain there is no rating. (This function used to start at High over four domains and
# count "not assessed" / "not assessable" as no downgrade.)
.cinema_confidence <- function(doms) {
  if (!all(doms %in% c("ok", "some", "major"))) return("not rated")
  down <- sum(doms == "some") + 2 * sum(doms == "major")
  c("High", "Moderate", "Low", "Very low")[min(down, 3) + 1]
}
.verdict2 <- function(x) ifelse(x %in% c("ok", "some", "major"), .verdict(x), x)

# ----------------------------------------------------------- figure engine ----
.journal_width <- function(j) c(single = 3.5, onehalf = 5.5, double = 7.2)[[j %||% "double"]] %||% 7.2

.pick_font <- function(cfg, labels) {
  if (!identical(cfg$font, "auto")) return(cfg$font)
  fams <- unique(systemfonts::system_fonts()$family)
  need_cjk <- any(grepl("[^\\x01-\\x7F]", labels, perl = TRUE))
  if (need_cjk) {
    for (f in c("Noto Sans CJK TC", "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", "Noto Sans CJK SC", "Source Han Sans TW"))
      if (f %in% fams) return(f)
  }
  for (f in c("Arial", "Helvetica", "Liberation Sans", "Arimo", "DejaVu Sans")) if (f %in% fams) return(f)
  "sans"
}

.pal <- function(n, cfg) {
  okabe <- c("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#F0E442", "#000000")
  if (cfg$palette == "okabe" && n <= 8) return(okabe[seq_len(n)])
  grDevices::hcl.colors(n, "Dark 3")
}

#' A figure spec: what to draw and at what size. Rendering happens later so the
#' QC loop can iterate on a cheap 150-dpi preview before the 600-dpi export.
.spec <- function(draw, name, w, h, cfg, font) list(draw = draw, name = name, width = w, height = h)

# Width of text in inches. Measured at 600 dpi: at 72 dpi the glyph advances are rounded to whole
# pixels and an 8 pt label came out 6% too narrow (2.60 in for 2.77 in), so a column sized from it
# was overprinted by the next one.
.str_in <- function(s, font, size_pt, weight = "normal")
  systemfonts::string_width(s, family = font, size = size_pt, weight = weight, res = 600) / 600

# pad (inches): draw the figure at its own size in the middle of a canvas that is `pad` larger on
# every side, without clipping, so that anything the real canvas would cut off lands in the border.
.plot_it <- function(draw, font, pad = 0, w = NULL, h = NULL) {
  if (inherits(draw, "ggplot") || inherits(draw, "gtable")) {
    g <- if (inherits(draw, "ggplot")) ggplotGrob(draw) else draw
    grid::grid.newpage()
    if (pad > 0) grid::pushViewport(grid::viewport(width = grid::unit(w, "in"), height = grid::unit(h, "in"), clip = "off"))
    grid::grid.draw(g)
  } else { graphics::par(family = font); draw(pad) }
}

.qc_pad <- 1  # inches of border around the QC rendering
.render_preview <- function(sp, cfg, font) {
  pv <- file.path(cfg$outdir, "figures", ".preview", paste0(sp$name, ".png"))
  dir.create(dirname(pv), showWarnings = FALSE, recursive = TRUE)
  ragg::agg_png(pv, width = sp$width, height = sp$height, units = "in", res = 150, background = "white")
  .plot_it(sp$draw, font); grDevices::dev.off()
  # second rendering with a border, read by nma_qc_figure(): ink in the border is content outside the canvas
  pvp <- sub("\\.png$", "_padded.png", pv)
  ragg::agg_png(pvp, width = sp$width + 2 * .qc_pad, height = sp$height + 2 * .qc_pad, units = "in", res = 150, background = "white")
  .plot_it(sp$draw, font, pad = .qc_pad, w = sp$width, h = sp$height); grDevices::dev.off()
  c(sp, list(preview = pv, padded = pvp, files = character(0)))
}

#' Export one figure to all requested formats (vector + raster).
.export_fig <- function(sp, cfg, font) {
  draw <- sp$draw; name <- sp$name; w <- sp$width; h <- sp$height
  dir.create(file.path(cfg$outdir, "figures"), recursive = TRUE, showWarnings = FALSE)
  out <- character(0)
  plot_it <- function() .plot_it(draw, font)
  for (fmt in cfg$formats) {
    f <- file.path(cfg$outdir, "figures", paste0(name, ".", fmt))
    ok <- tryCatch({
      switch(fmt,
        pdf  = grDevices::cairo_pdf(f, width = w, height = h, family = font),
        png  = ragg::agg_png(f, width = w, height = h, units = "in", res = cfg$dpi, background = "white"),
        tiff = ragg::agg_tiff(f, width = w, height = h, units = "in", res = cfg$dpi, compression = "lzw", background = "white"),
        svg  = svglite::svglite(f, width = w, height = h, system_fonts = list(sans = font)),
        eps  = grDevices::cairo_ps(f, width = w, height = h, family = font),
        stop("unknown format ", fmt))
      plot_it(); grDevices::dev.off(); TRUE
    }, error = function(e) { try(grDevices::dev.off(), silent = TRUE); warning(name, ".", fmt, ": ", conditionMessage(e), call. = FALSE); FALSE })
    if (ok) out <- c(out, f)
  }
  sp$files <- out
  sp
}

.theme_pub <- function(cfg, font) {
  theme_classic(base_size = cfg$base_size, base_family = font) +
    theme(axis.line = element_line(linewidth = 0.3), axis.ticks = element_line(linewidth = 0.3),
          plot.title = element_text(face = "bold", size = cfg$base_size + 1, hjust = 0),
          plot.title.position = "plot", legend.key.size = unit(0.8, "lines"),
          plot.margin = margin(6, 8, 6, 6))
}

.lab <- function(x, cfg) { if (is.null(cfg$labels)) x else ifelse(x %in% names(cfg$labels), cfg$labels[x], x) }

# --- journal style presets ----------------------------------------------------
# Derived from open-access NMAs in high-impact journals (see ma-network-meta-analysis/references/nma-figure-styles.md):
#  lancet : Cipriani et al. Lancet 2018;391:1357 (antidepressants), Huhn et al. Lancet 2019
#  bmj    : Karlsson et al. BMJ 2024;386:e080107 (migraine), Yao et al. BMJ 2024;384:e076410 (GLP-1RA)
#  heat   : nmakit's original continuous-colour look (kept for exploratory use)
# The beading plot follows Chiang et al. BMC Med Res Methodol 2024;24:233 in every style.
.style <- function(cfg) {
  s <- switch(cfg$style %||% "lancet",
    lancet = list(
      name = "lancet", dec = "\u00b7", ci_sep_ratio = "\u2013", ci_sep_diff = " to ",
      node = "#1B7A46", node_line = "#1B7A46", edge = "black",
      good = "#2CA6C9", ns = "#A8A8A8", bad = "#C1272D",
      diag = "#0B4F9C", tri_nma = "#E4E4F0", tri_dir = "#E8CCDF", grid = "#2B2B2B", grid_lwd = 0.25,
      forest_box = FALSE, arrows = TRUE, colour_by = "significance", abbrev = 4,
      lab_case = "title", network_order = "min_crossing"),
    bmj = list(
      name = "bmj", dec = ".", ci_sep_ratio = " to ", ci_sep_diff = " to ",
      node = "#6A5AAE", node_line = "#6A5AAE", edge = "#1F1F1F",
      good = "#6A5AAE", ns = "#9A9A9A", bad = "#E3423B",
      certainty = c(High = "#6A5AAE", Moderate = "#1BA8A2", Low = "#E3423B", `Very low` = "#8C8C8C"),
      diag = "#1565B2", tri_nma = "#BFE4F6", tri_dir = "#F7D2C6", grid = "white", grid_lwd = 0.7,
      forest_box = TRUE, arrows = FALSE, colour_by = "certainty", abbrev = 3,
      lab_case = "upper", network_order = "min_crossing"),
    heat = list(
      name = "heat", dec = ".", ci_sep_ratio = "\u2013", ci_sep_diff = " to ",
      node = "#0072B2", node_line = "#0072B2", edge = "grey40",
      good = "#0072B2", ns = "#0072B2", bad = "#0072B2",
      diag = "grey85", tri_nma = NA, tri_dir = "grey96", grid = "white", grid_lwd = 0.6,
      forest_box = FALSE, arrows = TRUE, colour_by = "none", abbrev = 0,
      lab_case = "title", network_order = "min_crossing"),
    stop("style must be lancet, bmj or heat"))
  if (!is.null(cfg$colour_by)) s$colour_by <- cfg$colour_by
  if (!is.null(cfg$network_order)) s$network_order <- cfg$network_order
  if (identical(cfg$number_style, "bmj")) { s$dec <- "."; s$ci_sep_ratio <- " to "; s$ci_sep_diff <- " to " }
  s
}

# Order treatments on the circle so that as few edges cross as possible.
# Two chords (a,b) and (c,d) cross iff exactly one of c, d lies strictly between a and b.
# Pairwise-swap hill climbing from the alphabetical order plus random restarts; ties keep
# the earlier (more alphabetical) order, so the result is deterministic.
.circle_order <- function(net, restarts = 40) {
  trts <- sort(net$trts); k <- length(trts)
  if (k <= 3) return(trts)
  pr <- unique(t(apply(cbind(net$treat1, net$treat2), 1, sort)))
  E <- matrix(match(pr, trts), ncol = 2)
  crossings <- function(ord) {
    pos <- integer(k); pos[ord] <- seq_len(k)
    a <- pos[E[, 1]]; b <- pos[E[, 2]]; lo <- pmin(a, b); hi <- pmax(a, b); n <- 0L
    for (i in seq_len(nrow(E) - 1)) for (j in (i + 1):nrow(E)) {
      if (length(intersect(E[i, ], E[j, ]))) next
      ci <- lo[j] > lo[i] && lo[j] < hi[i]; di <- hi[j] > lo[i] && hi[j] < hi[i]
      if (xor(ci, di)) n <- n + 1L
    }
    n
  }
  climb <- function(ord) {
    best <- crossings(ord); repeat {
      improved <- FALSE
      for (i in 1:(k - 1)) for (j in (i + 1):k) {
        o2 <- ord; o2[c(i, j)] <- ord[c(j, i)]; c2 <- crossings(o2)
        if (c2 < best) { ord <- o2; best <- c2; improved <- TRUE }
      }
      if (!improved) return(list(ord = ord, n = best))
    }
  }
  old <- if (exists(".Random.seed", envir = globalenv())) get(".Random.seed", envir = globalenv())
  set.seed(1)
  res <- climb(seq_len(k))
  for (r in seq_len(restarts)) { if (res$n == 0) break; cand <- climb(sample(k)); if (cand$n < res$n) res <- cand }
  if (!is.null(old)) assign(".Random.seed", old, envir = globalenv())
  trts[res$ord]
}

# number formatting honouring the style's decimal mark (Lancet uses a mid-line point: 1·37)
.fmtS <- function(x, d, st) {
  s <- sub(".", st$dec, .fmt(x, d), fixed = TRUE)
  if (st$name == "lancet") s <- gsub("-", "\u2212", s, fixed = TRUE)  # true minus sign (house style)
  s
}
.ciS <- function(te, lo, hi, sm, d, st, est = TRUE) {
  sep <- if (.is_ratio(sm)) st$ci_sep_ratio else st$ci_sep_diff
  ci <- sprintf("%s%s%s", .fmtS(.tf(lo, sm), d, st), sep, .fmtS(.tf(hi, sm), d, st))
  out <- if (est) sprintf("%s (%s)", .fmtS(.tf(te, sm), d, st), ci) else ci
  ifelse(is.na(te), "", out)
}

# journal-style abbreviations for league-table diagonals (Agom, Amit ... / ASA, ALM ...)
# Wrap a label at spaces or after hyphens so every line fits width_in at bold size_pt;
# NULL if it needs more than max_lines or a single token is too wide.
.fit_label <- function(x, width_in, size_pt, font, max_lines = 3, hyphenate = FALSE) {
  tok <- regmatches(x, gregexpr("[^ -]+-?|[^ -]+", x))[[1]]
  wd <- function(s) .str_in(s, font, size_pt, "bold")
  if (hyphenate) {   # break a word that is wider than the cell at the longest prefix that fits ("Anthra-" / "cycline-")
    out <- character()
    for (t in tok) {
      while (wd(t) > width_in && nchar(t) > 7) {
        k <- max(c(4, Filter(function(i) wd(paste0(substr(t, 1, i), "-")) <= width_in, 4:(nchar(t) - 3))))
        out <- c(out, paste0(substr(t, 1, k), "-")); t <- substring(t, k + 1)
      }
      out <- c(out, t)
    }
    tok <- out
  }
  lines <- character(); cur <- ""
  for (t in tok) {
    cand <- if (cur == "") t else if (grepl("-$", cur)) paste0(cur, t) else paste(cur, t)
    if (wd(cand) <= width_in) cur <- cand else {
      if (cur == "" || wd(t) > width_in) return(NULL)
      lines <- c(lines, cur); cur <- t
    }
  }
  lines <- c(lines, cur)
  if (length(lines) > max_lines) NULL else paste(lines, collapse = "\n")
}

.abbrev <- function(x, k, case) {
  if (k <= 0) return(x)
  a <- vapply(x, function(s) {
    if (nchar(s) <= k + 1) return(s)
    w <- strsplit(s, "[ -]+")[[1]]
    if (length(w) > 1 && k <= 3) paste0(substr(w, 1, 1), collapse = "") else sub("[[:punct:]]+$", "", substr(s, 1, k))
  }, "")
  if (case == "upper") a <- toupper(a)
  a <- make.unique(a, sep = "")
  stats::setNames(a, x)
}

# --- 1. network graph ---------------------------------------------------------
# Lancet/BMJ look: treatments on a circle (ordered to minimise edge crossings; set
# cfg$network_order = "alphabetical" for strict alphabetical order), one solid node colour, node area
# proportional to participants, plain dark edges whose width tracks the number of trials,
# no edge numbers and no multi-arm shading; labels sit outside the ring.
fig_network <- function(net, cfg, font, scale = 1) {
  st <- .style(cfg)
  labs <- .lab(net$trts, cfg)
  labs <- vapply(labs, function(s) paste(strwrap(s, 16), collapse = "\n"), "")
  lab_pt <- 12 * 1.0 * cfg$base_size / 8
  lab_in <- max(.str_in(unlist(strsplit(labs, "\n")), font, lab_pt))
  side <- min(lab_in, 1.7) + 0.12
  # A label hangs above or below its node by its whole height, so the top and bottom margins hold the
  # tallest label (0.4 in was room for one line: the last lines of a five-line label were not drawn).
  vert <- max(0.4, 0.2 + max(lengths(strsplit(labs, "\n"))) * lab_pt * 1.2 / 72)
  w <- min(.journal_width(cfg$journal), 6.5); h <- max(3.2, w - 2 * side + 2 * vert + 0.1)
  mai <- c(vert, side, vert, side) * scale
  size_var <- if (!is.null(net$n.trts) && all(!is.na(net$n.trts))) net$n.trts else net$k.trts
  # node AREA proportional to size_var (diameter ~ sqrt), no offset, so "proportional" in the legend is true
  cexp <- 5.8 * sqrt(size_var / max(size_var))
  journal <- st$name != "heat"
  seq <- switch(st$network_order, alphabetical = sort(net$trts), optimal = "optimal", .circle_order(net))
  draw <- function(pad = 0) {   # pad: wider margins around the same plot region (netgraph clips to the figure region)
    graphics::par(mai = mai + pad, family = font, xpd = NA)
    netmeta::netgraph(net, seq = seq, start.layout = "circle", iterate = FALSE, plastic = FALSE, points = TRUE, scale = 1.05,
                      cex.points = cexp[net$trts], col.points = st$node_line, bg.points = st$node, pch.points = 21,
                      thickness = "number.of.studies", lwd.max = if (journal) 6 else 9, lwd.min = if (journal) 0.6 else 1.2,
                      rescale.thickness = function(x) x,   # width proportional to trials (netmeta default is a square root)
                      col = st$edge,
                      number.of.studies = !journal, cex.number.of.studies = 0.95 * cfg$base_size / 8,
                      col.number.of.studies = "black", bg.number.of.studies = "white",
                      multiarm = !journal && any(net$narms > 2),
                      col.multiarm = if (!journal && any(net$narms > 2)) grDevices::adjustcolor(rep(.pal(8, cfg), length.out = sum(net$narms > 2)), 0.13) else NULL,
                      labels = labs, cex = 1.0 * cfg$base_size / 8, offset = 0.03 + 0.005 * max(cexp))
  }
  .spec(draw, "fig1_network", w, h, cfg, font)
}

# --- 2. league table ----------------------------------------------------------
# Journal look: solid dark diagonal cells with white bold (abbreviated) names, flat pale tints
# for the two triangles, bold for 95% CI excluding the null, swatch legend underneath.
fig_league <- function(lg, net, cfg, font, scale = 1) {
  st <- .style(cfg); sm <- net$sm; d <- cfg$digits
  cl <- lg$cells; n <- length(lg$order)
  full <- .lab(lg$order, cfg)
  # never wider than the journal text width: shrink cells (not the font) for big networks
  cell <- min(if (n > 8) 0.66 else 0.8, (.journal_width(cfg$journal) - 0.3) / n) * scale
  fs <- if (n > 8) max(5, cfg$base_size - 2.5) else max(5.5, min(7, cfg$base_size - 1))
  # Diagonal labels: use the full name, wrapped at spaces/hyphens to fit the cell; abbreviate
  # only names that cannot fit in 3 lines (never truncate to an ambiguous stub like "T-DM").
  # the diagonal names are the row/column keys: never smaller than the cell values (published tables print them
  # largest and boldest), so start at 7.5 pt and shrink only as far as 6 pt before abbreviating
  fd <- max(fs, 7.5)
  fitted <- vapply(full, function(x) .fit_label(x, cell - 0.08, fd, font) %||% NA_character_, "")
  dsize <- stats::setNames(rep(fd, length(full)), full)
  # fallbacks, in order, never below 6 pt: shrink; drop a trailing parenthetical qualifier
  # ("HP (chemotherapy-free)" -> "HP", noted in the caption); hyphenate inside a word; only then abbreviate
  dropped <- character()
  for (k in which(is.na(fitted))) {
    short <- trimws(sub("\\s*\\([^)]*\\)$", "", full[k]))
    tries <- list(list(full[k], FALSE), if (short != full[k]) list(short, FALSE), list(full[k], TRUE))
    for (tr in Filter(Negate(is.null), tries)) {
      for (f in c(fd, 7, 6.5, 6)) {
        z <- .fit_label(tr[[1]], cell - 0.08, f, font, hyphenate = tr[[2]])
        if (!is.null(z)) { fitted[k] <- z; dsize[k] <- f; if (tr[[1]] != full[k]) dropped[short] <- full[k]; break }
      }
      if (!is.na(fitted[k])) break
    }
  }
  ab <- stats::setNames(full, full)
  if (any(is.na(fitted))) {
    short <- .abbrev(full[is.na(fitted)], max(st$abbrev, 4), st$lab_case)
    ab[names(short)] <- short
    fitted[is.na(fitted)] <- short
  }
  cl$rowf <- factor(.lab(cl$row, cfg), levels = full)
  cl$colf <- factor(.lab(cl$col, cfg), levels = full)
  wrapn <- function(s) unname(fitted[names(ab)[match(s, ab)]])
  sep <- if (.is_ratio(sm)) st$ci_sep_ratio else st$ci_sep_diff
  cl$est2 <- ifelse(is.na(cl$TE), "", .fmtS(.tf(cl$TE, sm), d, st))
  cl$ci2 <- ifelse(is.na(cl$TE), "", sprintf("(%s%s%s)", .fmtS(.tf(cl$lower, sm), d, st), sep, .fmtS(.tf(cl$upper, sm), d, st)))
  cl$txt <- ifelse(cl$part == "diag", wrapn(ab[as.character(cl$rowf)]),
            ifelse(cl$est2 == "", "\u2013", paste0(cl$est2, "\n", cl$ci2)))
  # bold = interval excludes the null AS PRINTED (a bound that rounds to 1.00 / 0.00 is not bold)
  rlo <- round(.tf(cl$lower, sm), d); rhi <- round(.tf(cl$upper, sm), d); nul <- if (.is_ratio(sm)) 1 else 0
  cl$sig <- !is.na(cl$TE) & (rlo > nul | rhi < nul)
  cl$face <- ifelse(cl$part == "diag" | cl$sig, "bold", "plain")
  # cell text: the largest size (6.5-7 pt, never below 5.5) at which the widest interval fits the cell;
  # published league tables (e.g. Karlsson 2024 BMJ) print cell text at 6.5-7 pt
  wide <- cl$ci2[which.max(nchar(cl$ci2))]
  for (f in c(7, 6.5, 6, 5.5)) {
    if (.str_in(wide, font, f, "bold") <= 0.97 * cell || f == 5.5) { fs_cell <- max(fs, f); break }
  }
  cl$tsize <- ifelse(cl$part == "diag", dsize[as.character(cl$rowf)], fs_cell)
  heat <- st$name == "heat"
  if (heat) { cl$face[cl$part == "direct" & !cl$sig] <- "italic"; cl$face[cl$part == "direct" & cl$sig] <- "bold.italic" }
  cl$fillcat <- c(diag = "Treatment", nma = "Network estimate (row vs column)", direct = "Direct estimate (row vs column)")[cl$part]
  lim <- max(abs(cl$benefit), na.rm = TRUE); if (!is.finite(lim) || lim == 0) lim <- 1
  w <- max(3.5, n * cell + 0.25)
  ref_txt <- if (.is_ratio(sm)) "1" else "0"
  cap_txt <- if (heat) sprintf(paste0("Each cell: %s (95%% CI) of the row treatment vs the column treatment. ",
                           "Lower-left: network estimates; upper-right (italic, grey): direct pairwise estimates; \u2013 no direct evidence. ",
                           "Bold: 95%% CI excludes %s. Blue favours the row, orange the column; darker = larger effect. Ordered by P-score."), sm, ref_txt)
             else sprintf(paste0("Data are %s (95%% CI) of the row treatment vs the column treatment; \u2013 no direct evidence. ",
                                 "Bold: 95%% CI excludes %s. Treatments ordered by P-score.%s%s"), sm, ref_txt,
                          if (length(dropped)) paste0(" ", paste(sprintf("%s=%s", names(dropped), dropped), collapse = "; "), ".") else "",
                          if (any(ab != names(ab))) paste0(" ", paste(sprintf("%s=%s", ab[ab != names(ab)], names(ab)[ab != names(ab)]), collapse = "; "), ".") else "")
  cap <- if (isFALSE(cfg$league_note)) list(text = NULL, height = 0) else .wrapc(cap_txt, w - 0.1, cfg$base_size - 1.5)
  p <- ggplot(cl, aes(colf, rowf))
  if (heat) {
    cl$fillv <- ifelse(cl$part == "nma", cl$benefit, NA)
    p <- p + geom_tile(data = cl[cl$part == "diag", ], fill = st$diag, colour = st$grid, linewidth = st$grid_lwd) +
      geom_tile(data = cl[cl$part == "direct", ], fill = st$tri_dir, colour = st$grid, linewidth = st$grid_lwd) +
      geom_tile(data = cl[cl$part == "nma", ], aes(fill = cl$fillv[cl$part == "nma"]), colour = st$grid, linewidth = st$grid_lwd) +
      scale_fill_gradient2(low = "#D55E00", mid = "white", high = "#0072B2", midpoint = 0, limits = c(-lim, lim) * 1.15, na.value = "white", guide = "none")
    txtcol <- rep("black", nrow(cl))
  } else {
    fills <- c(Treatment = st$diag, `Network estimate (row vs column)` = st$tri_nma, `Direct estimate (row vs column)` = st$tri_dir)
    p <- p + geom_tile(aes(fill = fillcat), colour = st$grid, linewidth = st$grid_lwd) +
      scale_fill_manual(values = fills, breaks = names(fills)[-1], name = NULL)
    txtcol <- ifelse(cl$part == "diag", "white", "black")
  }
  p <- p + geom_text(aes(label = txt, fontface = face, size = tsize / .pt), colour = txtcol, family = font, lineheight = 0.9) + scale_size_identity() +
    scale_y_discrete(limits = rev, expand = c(0, 0)) + scale_x_discrete(expand = c(0, 0)) +
    labs(x = NULL, y = NULL, caption = cap$text) +
    coord_fixed(clip = "off") + theme_void(base_family = font, base_size = cfg$base_size) +
    theme(plot.caption = element_text(hjust = 0, size = cfg$base_size - 1.5, lineheight = 1.1, margin = margin(t = 6)),
          plot.caption.position = "plot", plot.margin = margin(5, 5, 5, 5),
          legend.position = "bottom", legend.justification = "left", legend.text = element_text(size = cfg$base_size - 1),
          legend.key.size = unit(9, "pt"), legend.margin = margin(4, 0, 0, 0))
  # the two legend entries side by side need about 4.3 in: under a narrower table (three or four
  # treatments) they are stacked, or the second ran off the canvas ("Direct estimate (row vs col")
  stack <- !heat && sum(.str_in(names(fills)[-1], font, cfg$base_size - 1)) + 0.75 > w - 0.14
  if (!heat) p <- p + guides(fill = guide_legend(override.aes = list(colour = "grey40", linewidth = 0.3), ncol = if (stack) 1 else 2))
  h <- n * cell + 0.25 + cap$height + if (heat) 0 else if (stack) 0.4 else 0.25
  .spec(p, "fig2_league", w, h, cfg, font)
}

# wrap a caption to a figure width; returns text and the height it needs (inches)
.wrapc <- function(txt, width_in, size_pt) {
  per_line <- max(20, floor(width_in * 72 / (size_pt * 0.50)))
  lines <- unlist(lapply(strsplit(txt, "\n")[[1]], strwrap, width = per_line))
  list(text = paste(lines, collapse = "\n"), height = length(lines) * size_pt * 1.25 / 72 + 0.12)
}

.x_scale <- function(sm, rng, st = NULL) {
  dec <- if (is.null(st)) "." else st$dec
  fx <- function(v) { v <- sub(".", dec, v, fixed = TRUE); if (!is.null(st) && st$name == "lancet") v <- gsub("-", "\u2212", v, fixed = TRUE); v }
  if (.is_ratio(sm)) {
    b <- c(0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100)
    lb <- log(b); lb <- lb[lb >= rng[1] - 0.05 & lb <= rng[2] + 0.05]
    if (length(lb) < 3) {  # narrow range: finer "round" ratio ticks
      fine <- c(0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4)
      lb <- log(fine); lb <- lb[lb >= rng[1] & lb <= rng[2]]
      if (length(lb) > 6) lb <- lb[unique(round(seq(1, length(lb), length.out = 6)))]
      if (!any(abs(lb) < 1e-9) && rng[1] < 0 && rng[2] > 0) lb <- sort(c(lb, 0))
    }
    scale_x_continuous(breaks = lb, labels = function(x) fx(format(signif(exp(x), 2), drop0trailing = TRUE, trim = TRUE)))
  } else scale_x_continuous(breaks = pretty(rng, 5), labels = function(x) fx(format(x, trim = TRUE, drop0trailing = TRUE)))
}

# --- 3. forest plot vs reference ----------------------------------------------
# Journal look: rules above/below the header row, treatment column left, estimate columns right,
# markers coloured by significance (Lancet) or by CINeMA-style certainty (BMJ), legend under the
# axis, "Favours ..." labels beneath the axis (with arrows in Lancet style).
fig_forest <- function(vr, net, cfg, font, scale = 1, q = NULL) {
  st <- .style(cfg)
  sm <- net$sm; ratio <- .is_ratio(sm); d <- cfg$digits; rnd <- cfg$model == "random"
  df <- vr; n <- nrow(df); df$y <- rev(seq_len(n)); top <- n + 1.1
  # prediction intervals are undefined with too few degrees of freedom (netmeta returns NA)
  if (rnd && all(is.na(df$lower.pred[!df$is_ref]))) rnd <- FALSE
  refl <- .lab(net$reference.group, cfg)
  df$lab <- ifelse(df$is_ref, paste0(.lab(df$treatment, cfg), " (reference)"), .lab(df$treatment, cfg))
  df$eff <- ifelse(df$is_ref, "Reference", .ciS(df$TE, df$lower, df$upper, sm, d, st))
  df$pi  <- ifelse(df$is_ref | !rnd, "", .ciS(df$TE, df$lower.pred, df$upper.pred, sm, d, st, est = FALSE))
  df$ps  <- .fmtS(df$Pscore, 2, st)
  df$kd  <- ifelse(is.na(df$k_direct), "", as.character(df$k_direct))
  sv <- cfg$small_values %||% "desirable"
  better <- if (sv == "desirable") df$upper < 0 else df$lower > 0
  worse  <- if (sv == "desirable") df$lower > 0 else df$upper < 0
  # marker class
  # Colour by certainty only when every plotted comparison has a rating. The automated table
  # rates none (reporting bias and indirectness are not assessed), and a marker in the colour of
  # "High" would be read as an assessment that was not made: such a forest is coloured by
  # significance, and the run says so.
  conf <- NULL
  if (st$colour_by == "certainty" && !is.null(q$cinema)) {
    key <- paste(df$treatment, "vs", net$reference.group); key2 <- paste(net$reference.group, "vs", df$treatment)
    conf <- q$cinema$confidence[match(key, q$cinema$comparison)]
    conf[is.na(conf)] <- q$cinema$confidence[match(key2, q$cinema$comparison)][is.na(conf)]
    if (!all(conf[!df$is_ref] %in% names(st$certainty))) {
      message("forest: confidence in the estimates is not rated (CINeMA domains not assessed); ",
              "markers are coloured by statistical significance, not by certainty.")
      conf <- NULL
    }
  }
  if (!is.null(conf)) {
    df$cls <- factor(conf, levels = names(st$certainty)); pal <- st$certainty
    leg_title <- "Confidence in evidence (automated pre-assessment)"
  } else if (st$colour_by %in% c("significance", "certainty")) {
    lv <- c(sprintf("Significantly favours treatment"), "Non-significant", sprintf("Significantly favours %s", refl))
    df$cls <- factor(ifelse(better, lv[1], ifelse(worse, lv[3], lv[2])), levels = lv)
    pal <- stats::setNames(c(st$good, st$ns, st$bad), lv); leg_title <- NULL
  } else { df$cls <- factor("est"); pal <- c(est = st$good); leg_title <- NULL }
  fin <- df[!df$is_ref, ]
  rng <- range(c(fin$lower, fin$upper, if (rnd) c(fin$lower.pred, fin$upper.pred), 0), na.rm = TRUE)
  rng <- rng + c(-1, 1) * diff(rng) * 0.06
  ylim <- c(0.4, top + 0.7)
  sz <- cfg$base_size / .pt
  base_t <- theme_void(base_family = font, base_size = cfg$base_size) + theme(plot.margin = margin(4, 0, 4, 0))
  lefttxt  <- if (sv == "desirable") "Favours treatment" else paste("Favours", refl)
  righttxt <- if (sv == "desirable") paste("Favours", refl) else "Favours treatment"
  rule <- function() list(
    annotate("segment", x = -Inf, xend = Inf, y = top + 0.65, yend = top + 0.65, linewidth = 0.4, colour = "grey20"),
    annotate("segment", x = -Inf, xend = Inf, y = n + 0.55, yend = n + 0.55, linewidth = 0.25, colour = "grey45"))
  tw <- function(s, bold = FALSE) {
    s <- unlist(strsplit(s[nzchar(s)], "\n")); if (!length(s)) return(0)
    max(.str_in(s, font, cfg$base_size, if (bold) "bold" else "normal"))
  }
  lcols <- c("lab", "kd"); lheads <- c(sprintf("Compared with %s", refl), "Direct\nstudies")
  rcols <- c("eff", if (rnd) "pi", "ps"); rheads <- c(sprintf("%s (95%% CI)", sm), if (rnd) "95% PI", "P-score")
  colw <- function(cols, heads) vapply(seq_along(cols), function(i) max(tw(df[[cols[i]]]), tw(heads[i], TRUE)) + 0.16, 0)
  # A treatment name that would push the figure past the journal width goes on two lines (a row holds two),
  # split at the space that leaves the shorter longest line.
  avail <- .journal_width(cfg$journal) * scale - sum(colw(rcols, rheads)) - colw("kd", lheads[2]) - 1.6 - 0.61 - 0.16
  df$lab <- vapply(df$lab, function(x) {
    sp <- gregexpr(" ", x, fixed = TRUE)[[1]]
    if (tw(x) <= avail || sp[1] < 0) return(x)
    two <- paste0(substring(x, 1, sp - 1), "\n", substring(x, sp + 1))
    two[which.min(vapply(two, tw, 0))]
  }, "", USE.NAMES = FALSE)
  lw <- colw(lcols, lheads); rw <- colw(rcols, rheads)
  txt_panel <- function(cols, heads, widths) {
    starts <- c(0, cumsum(widths))[seq_along(cols)] + 0.06
    long <- do.call(rbind, lapply(seq_along(cols), function(i) data.frame(x = starts[i], y = c(df$y, top), lab = c(df[[cols[i]]], heads[i]),
                                                                       face = c(rep("plain", n), "bold"))))
    ggplot(long, aes(x, y, label = lab, fontface = face)) + rule() +
      geom_text(hjust = 0, size = sz, family = font, lineheight = 0.9) +
      scale_x_continuous(limits = c(0, sum(widths) + 0.06), expand = c(0, 0)) +
      scale_y_continuous(limits = ylim, expand = c(0, 0)) + base_t
  }
  mid <- ggplot(fin, aes(y = y)) + rule() +
    annotate("segment", x = 0, xend = 0, y = 0.4, yend = n + 0.4, linewidth = 0.35, colour = "grey25") +
    { if (rnd) geom_errorbar(aes(xmin = lower.pred, xmax = upper.pred), orientation = "y", width = 0, linewidth = 0.35, colour = "grey72", na.rm = TRUE) } +
    geom_errorbar(aes(xmin = lower, xmax = upper, colour = cls), orientation = "y", width = 0, linewidth = 0.5, show.legend = FALSE) +
    geom_point(aes(x = TE, fill = cls, size = 1 / seTE^2), shape = 22, colour = "white", stroke = 0.3) +
    geom_point(data = df[df$is_ref, ], aes(x = 0, y = y), shape = 18, size = 2.4, colour = "grey35") +
    scale_size_area(max_size = 3.6, guide = "none") +
    scale_fill_manual(values = pal, drop = TRUE, name = leg_title) + scale_colour_manual(values = pal, guide = "none") +
    .x_scale(sm, rng, st) + coord_cartesian(xlim = rng, ylim = ylim, expand = FALSE, clip = "off") +
    { if (st$forest_box) annotate("rect", xmin = rng[1], xmax = rng[2], ymin = 0.4, ymax = n + 0.45, fill = NA, colour = "grey55", linewidth = 0.4) } +
    labs(x = sprintf("%s\u2003\u2003%s", if (st$arrows) paste("\u2190", lefttxt) else lefttxt,
                     if (st$arrows) paste(righttxt, "\u2192") else righttxt), y = NULL) +
    .theme_pub(cfg, font) +
    theme(axis.line.y = element_blank(), axis.ticks.y = element_blank(), axis.text.y = element_blank(),
          axis.title.x = element_text(face = if (st$name == "bmj") "bold" else "plain", margin = margin(t = 4)),
          legend.position = if (st$colour_by == "none") "none" else "bottom", legend.direction = "horizontal",
          legend.title = element_text(face = "bold", size = cfg$base_size - 0.5), legend.title.position = "top",
          legend.text = element_text(size = cfg$base_size - 1),
          plot.margin = margin(4, 0, 4, 0))
  if (st$forest_box) mid <- mid + theme(axis.line.x = element_blank())
  mid <- mid + guides(fill = guide_legend(override.aes = list(size = 3, shape = 22), nrow = 1))
  W <- .journal_width(cfg$journal) * scale
  mid_w <- max(1.6, W - sum(lw) - sum(rw) - 0.61)
  W <- sum(lw) + sum(rw) + mid_w + 0.45
  # build grobs on a systemfonts-aware device so text metrics match the final output
  tmpd <- tempfile(fileext = ".png"); ragg::agg_png(tmpd, width = 7, height = 7, units = "in", res = 72)
  gl <- ggplotGrob(txt_panel(lcols, lheads, lw)); gm <- ggplotGrob(mid); gr <- ggplotGrob(txt_panel(rcols, rheads, rw))
  grDevices::dev.off(); unlink(tmpd)
  pan <- function(g) unique(g$layout$l[g$layout$name == "panel"])
  gl$widths[pan(gl)] <- grid::unit(sum(lw), "in"); gr$widths[pan(gr)] <- grid::unit(sum(rw), "in")
  gm$widths[pan(gm)] <- grid::unit(1, "null")
  g <- cbind(gl, gm, gr, size = "max")
  pad <- grid::unit(0.08, "in")
  g <- gtable::gtable_add_cols(g, pad, pos = 0); g <- gtable::gtable_add_cols(g, pad, pos = -1)
  W <- W + 0.16
  H <- (0.25 * (n + 1.5) + 0.75 + if (st$colour_by == "none") 0 else 0.35) * max(1, scale * 0.9)
  note <- c(if (rnd) "Squares: network estimates (area \u221d precision); coloured bars: 95% CI; grey bars: 95% prediction interval (PI)."
            else "Squares: network estimates (area \u221d precision); bars: 95% CI.",
            if (cfg$model == "random" && !rnd) "Prediction intervals not estimable (too few degrees of freedom).",
            "Ordered by P-score.")
  cap <- grid::textGrob(paste(note, collapse = " "), x = grid::unit(6, "pt"), hjust = 0,
                        gp = grid::gpar(fontsize = cfg$base_size - 1.5, fontfamily = font, col = "grey25"))
  g <- gtable::gtable_add_rows(g, grid::unit(cfg$base_size * 1.8 / 72, "in"), pos = -1)
  g <- gtable::gtable_add_grob(g, cap, t = nrow(g), l = 1, r = ncol(g), clip = "off")
  H <- H + cfg$base_size * 1.8 / 72
  .spec(g, "fig3_forest", W, H, cfg, font)
}

# --- 4. beading plot ------------------------------------------------------------
# Follows Chiang et al. (BMC Med Res Methodol 2024): one thin grey string per ranking metric,
# one solid bead per treatment (colour = treatment, legend at right), the metric value printed
# small and rotated under each bead, and a "Worse <- metric -> Better" axis from 0 to 1.
fig_beading <- function(rank, cfg, font, scale = 1) {
  st <- .style(cfg)
  rt <- rank$table; n <- nrow(rt)
  metrics <- c("P-score", "SUCRA", "P(best)")
  long <- rbind(
    data.frame(metric = "P-score", treatment = rt$treatment, value = rt$Pscore),
    data.frame(metric = "SUCRA", treatment = rt$treatment, value = rt$SUCRA),
    data.frame(metric = "P(best)", treatment = rt$treatment, value = rt$Pbest))
  long$y <- 4 - match(long$metric, metrics)
  long$num <- match(long$treatment, rt$treatment)
  numbered <- n > 8
  keylab <- if (numbered) paste0(seq_len(n), "  ", .lab(rt$treatment, cfg)) else .lab(rt$treatment, cfg)
  long$key <- factor(keylab[long$num], levels = keylab)
  base_cols <- c("#E41A1C", "#F2C500", "#33B54A", "#2BC4E0", "#1F3FD6", "#E033D8", "#FF7F00", "#7B3F99", "#8C564B", "#1A1A1A", "#9E9E9E", "#9CB82E")
  cols <- stats::setNames(if (n <= length(base_cols)) base_cols[seq_len(n)] else grDevices::hcl.colors(n, "Dynamic"), keylab)
  long <- long[order(long$y, long$value), ]
  bead_w <- 0.022
  long$dy <- stats::ave(long$value, long$y, FUN = function(v) {
    lanes <- c(0, 0.12, -0.12, 0.24, -0.24); last <- rep(-Inf, length(lanes)); off <- numeric(length(v))
    for (i in seq_along(v)) { free <- which(v[i] - last >= bead_w); L <- if (length(free)) free[1] else which.min(last); off[i] <- lanes[L]; last[L] <- v[i] }
    off })
  long$yb <- long$y + long$dy
  long$vlab <- .fmtS(long$value, 2, st)
  # print a value only where it has room (beads in a crowded cluster are read from the ranking table)
  gap <- stats::ave(long$value, long$y, FUN = function(v) pmin(c(Inf, diff(v)), c(diff(v), Inf)))
  long$vlab[gap < 0.045] <- ""
  p <- ggplot(long, aes(value, yb)) +
    geom_segment(data = data.frame(y = 1:3), aes(x = 0, xend = 1, y = y, yend = y), inherit.aes = FALSE,
                 linewidth = 0.4, colour = "grey75") +
    geom_text(aes(y = y - 0.13 - pmax(0, -dy), label = vlab), angle = 45, hjust = 1, vjust = 1,
              size = (cfg$base_size - 2.5) / .pt, family = font, colour = "grey25") +
    geom_point(aes(fill = key), shape = 21, size = if (numbered) 3.9 else 3.2, colour = "white", stroke = 0.35)
  if (numbered) p <- p + geom_text(aes(label = num), colour = "white", fontface = "bold", size = (cfg$base_size - 2.5) / .pt, family = font)
  p <- p + scale_fill_manual(values = cols, name = "Treatment") +
    scale_x_continuous(limits = c(-0.04, 1.02), breaks = seq(0, 1, 0.2), labels = function(x) .fmtS(x, 1, st), expand = c(0, 0)) +
    scale_y_continuous(breaks = 1:3, labels = rev(metrics), limits = c(0.45, 3.45)) +
    labs(x = "Worse \u2190  ranking metric  \u2192 Better", y = NULL) +
    .theme_pub(cfg, font) +
    theme(axis.line.y = element_blank(), axis.ticks.y = element_blank(),
          axis.text.y = element_text(colour = "black", size = cfg$base_size),
          legend.position = "right", legend.title = element_text(face = "bold", size = cfg$base_size - 0.5),
          legend.text = element_text(size = cfg$base_size - 1), legend.key.height = unit(11, "pt")) +
    guides(fill = guide_legend(ncol = if (n > 14) 2 else 1, override.aes = list(size = 3)))
  w <- .journal_width(cfg$journal); h <- max(2.9, 0.16 * n + 0.8) * scale
  .spec(p, "fig4_beading", w, h, cfg, font)
}

nma_league_export <- function(lg, cfg) {
  dir.create(file.path(cfg$outdir, "tables"), recursive = TRUE, showWarnings = FALSE)
  M <- lg$matrix; colnames(M) <- rownames(M) <- .lab(lg$order, cfg)
  f_csv <- file.path(cfg$outdir, "tables", "league_table.csv")
  utils::write.csv(M, f_csv, fileEncoding = "UTF-8")
  out <- f_csv
  if (requireNamespace("openxlsx", quietly = TRUE)) {
    st <- .style(cfg)
    diag_fill <- if (st$name == "heat") "#D9D9D9" else st$diag
    nma_fill <- if (is.na(st$tri_nma)) "#FFFFFF" else st$tri_nma
    wb <- openxlsx::createWorkbook(); openxlsx::addWorksheet(wb, "League table")
    openxlsx::writeData(wb, 1, M, rowNames = FALSE, colNames = FALSE)
    n <- nrow(M); cl <- lg$cells
    bd <- if (st$name == "lancet") "#2B2B2B" else "#FFFFFF"
    st_diag <- openxlsx::createStyle(fgFill = diag_fill, fontColour = if (st$name == "heat") "#000000" else "#FFFFFF", textDecoration = "bold", halign = "center", valign = "center", wrapText = TRUE, border = "TopBottomLeftRight", borderColour = bd)
    st_nma  <- openxlsx::createStyle(fgFill = nma_fill, halign = "center", valign = "center", wrapText = TRUE, border = "TopBottomLeftRight", borderColour = bd)
    st_dir  <- openxlsx::createStyle(fgFill = st$tri_dir, halign = "center", valign = "center", wrapText = TRUE, border = "TopBottomLeftRight", borderColour = bd)
    st_sig  <- openxlsx::createStyle(textDecoration = "bold")
    for (k in seq_len(nrow(cl))) {
      openxlsx::addStyle(wb, 1, switch(cl$part[k], diag = st_diag, nma = st_nma, direct = st_dir), rows = cl$i[k], cols = cl$j[k])
      if (cl$sig[k]) openxlsx::addStyle(wb, 1, st_sig, rows = cl$i[k], cols = cl$j[k], stack = TRUE)
    }
    openxlsx::setColWidths(wb, 1, seq_len(n), widths = 20); openxlsx::setRowHeights(wb, 1, seq_len(n), heights = 32)
    openxlsx::writeData(wb, 1, startRow = n + 2, x = c(
      "Cell = row treatment vs column treatment. Lower-left: network estimates; upper-right: direct estimates.",
      "Bold: 95% CI excludes no effect."))
    f_x <- file.path(cfg$outdir, "tables", "league_table.xlsx"); openxlsx::saveWorkbook(wb, f_x, overwrite = TRUE)
    out <- c(out, f_x)
  }
  out
}

# --- extras -------------------------------------------------------------------
fig_netsplit <- function(q, net, cfg, font, scale = 1) {
  st <- q$inconsistency_local
  if (is.null(st) || !nrow(st)) return(NULL)
  sm <- net$sm; ratio <- .is_ratio(sm)
  long <- rbind(
    data.frame(comparison = st$comparison, src = "Direct", TE = st$direct_TE, lo = st$direct_lower, hi = st$direct_upper),
    data.frame(comparison = st$comparison, src = "Indirect", TE = st$indirect_TE, lo = st$indirect_lower, hi = st$indirect_upper),
    data.frame(comparison = st$comparison, src = "Network", TE = st$nma_TE, lo = st$nma_lower, hi = st$nma_upper))
  long$src <- factor(long$src, levels = c("Direct", "Indirect", "Network"))
  pl <- stats::setNames(sprintf("%s  (p = %s)", gsub(":", " vs ", st$comparison), formatC(st$p, format = "f", digits = 3)), st$comparison)
  long$cmp <- factor(pl[long$comparison], levels = rev(pl[order(st$p)]))
  p <- ggplot(long, aes(TE, cmp, colour = src)) +
    geom_vline(xintercept = 0, linewidth = 0.3) +
    geom_pointrange(aes(xmin = lo, xmax = hi), position = position_dodge(width = 0.6), size = 0.18, linewidth = 0.4, na.rm = TRUE) +
    scale_colour_manual(values = c(Direct = "#0072B2", Indirect = "#E69F00", Network = "black"), name = NULL) +
    .x_scale(sm, range(c(long$lo, long$hi), na.rm = TRUE)) +
    labs(x = sprintf("%s%s", sm, if (ratio) " (log scale)" else ""), y = NULL,
         caption = .wrapc("p: test of disagreement between direct and indirect evidence (back-calculation node-splitting).",
                          .journal_width(cfg$journal) * scale, cfg$base_size - 1.5)$text) +
    .theme_pub(cfg, font) + theme(legend.position = "top", plot.caption = element_text(hjust = 0, size = cfg$base_size - 1.5))
  .spec(p, "figS1_netsplit", .journal_width(cfg$journal) * scale, (0.36 * nrow(st) + 1.2) * scale, cfg, font)
}

fig_rankogram <- function(rank, cfg, font, scale = 1) {
  m <- rank$rank_matrix[rank$order, , drop = FALSE]
  df <- data.frame(treatment = rep(rownames(m), ncol(m)), rank = rep(seq_len(ncol(m)), each = nrow(m)), p = as.vector(m))
  df$treatment <- factor(.lab(df$treatment, cfg), levels = rev(.lab(rank$order, cfg)))
  p <- ggplot(df, aes(factor(rank), treatment, fill = p)) + geom_tile(colour = "white", linewidth = 0.4) +
    geom_text(aes(label = ifelse(p >= 0.005, sprintf("%.0f", 100 * p), "")), size = (cfg$base_size - 1.5) / .pt,
              family = font, colour = ifelse(df$p > 0.5, "white", "black")) +
    scale_fill_viridis_c(option = "G", direction = -1, limits = c(0, 1), name = "Probability", labels = scales::percent) +
    labs(x = "Rank (1 = best)", y = NULL, caption = "Cell values: probability (%) of each rank from resampling.") +
    .theme_pub(cfg, font) + theme(axis.line = element_blank(), axis.ticks = element_blank(),
                                  plot.caption = element_text(hjust = 0, size = cfg$base_size - 1.5))
  n <- nrow(m)
  .spec(p, "figS2_rankogram", min(.journal_width(cfg$journal), 1.6 + 0.42 * n) * scale, (0.3 * n + 1.1) * scale, cfg, font)
}

fig_funnel <- function(net, rank, cfg, font, scale = 1) {
  if (net$k < 10) return(NULL)
  # comparison-adjusted funnel drawn from meta::funnel's data, re-plotted in ggplot so the
  # legend never overlaps points (one shape per comparison is unreadable beyond ~6 comparisons)
  grDevices::pdf(NULL); f <- meta::funnel(net, order = rev(rank$order)); grDevices::dev.off()
  f <- as.data.frame(f)
  x <- f$TE.adj; s <- f$seTE
  eg <- tryCatch(summary(stats::lm(I(x / s) ~ I(1 / s)))$coefficients[1, 4], error = function(e) NA_real_)
  smax <- max(s) * 1.05
  tri <- data.frame(se = c(smax, 0, smax), x = c(-1.96 * smax, 0, 1.96 * smax))
  log_sm <- isTRUE(net$sm %in% c("OR", "RR", "HR", "IRR", "ROM"))
  brk <- if (log_sm) log(c(0.25, 0.5, 1, 2, 4)) else pretty(c(tri$x, x))
  lab <- if (log_sm) format(exp(brk), drop0trailing = TRUE) else format(brk)
  ptxt <- if (is.na(eg)) "" else sprintf("Egger test P = %s", if (eg < 0.001) "<0.001" else formatC(eg, format = "f", digits = 2))
  p <- ggplot(f, aes(TE.adj, seTE)) +
    geom_path(data = tri, aes(x, se), linetype = 2, linewidth = 0.3, colour = "grey40") +
    geom_vline(xintercept = 0, linewidth = 0.3) +
    geom_point(shape = 21, size = 1.8, fill = "grey70", colour = "black", stroke = 0.3) +
    annotate("text", x = -1.96 * smax, y = 0, label = ptxt, hjust = 0, vjust = 0, size = (cfg$base_size - 1) / .pt, family = font) +
    scale_y_reverse(limits = c(smax, 0), expand = expansion(mult = c(0.02, 0.06))) +
    scale_x_continuous(breaks = brk, labels = lab) +
    coord_cartesian(xlim = range(c(tri$x, x)) * 1.05) +
    labs(x = sprintf("%s centred at comparison-specific effect%s", if (log_sm) "Odds ratio" else "Effect", if (log_sm) " (log scale)" else ""),
         y = "Standard error") + .theme_pub(cfg, font)
  if (log_sm && net$sm != "OR") p$labels$x <- sub("Odds ratio", switch(net$sm, RR = "Risk ratio", HR = "Hazard ratio", "Ratio"), p$labels$x)
  w <- min(.journal_width(cfg$journal), 4.5) * scale
  .spec(p, "figS3_funnel", w, w * 0.8, cfg, font)
}

# ---------------------------------------------------------- figure QC loop ----
.ink <- function(f) {
  img <- png::readPNG(f)
  (if (length(dim(img)) == 3) rowMeans(img[, , 1:3, drop = FALSE], dims = 2) else img) < 0.92
}
# sides where ink touches the canvas edge: the rule of ma-publication-quality/scripts/figure_qc.py
# (strip of dpi/150 pixels, more than 0.2% of it inked), which is what the manuscript build applies
.edge_ink <- function(ink, dpi) {
  H <- nrow(ink); W <- ncol(ink); b <- max(2, round(dpi / 150))
  e <- c(top = mean(ink[1:b, ]), bottom = mean(ink[(H - b + 1):H, ]), left = mean(ink[, 1:b]), right = mean(ink[, (W - b + 1):W]))
  names(e)[e > 0.002]
}

#' Pixel-level QC: content outside the canvas (clipping), excess whitespace, file
#' presence/size, resolution. Returns data.frame of checks.
#' Clipping is read from the padded rendering: ink in the border is content that the canvas cuts
#' off. Ink at the edge of the preview alone misses a label whose last lines fall wholly outside,
#' and a legend cut between two letters.
nma_qc_figure <- function(fig, cfg) {
  res <- list(figure = basename(tools::file_path_sans_ext(fig$preview)))
  ink <- .ink(fig$preview)
  H <- nrow(ink); W <- ncol(ink)
  pad <- .ink(fig$padded); b <- round(.qc_pad * 150); PH <- nrow(pad); PW <- ncol(pad)
  out <- c(top = any(pad[1:b, ]), bottom = any(pad[(PH - b + 1):PH, ]), left = any(pad[, 1:b]), right = any(pad[, (PW - b + 1):PW]))
  clipped <- union(names(out)[out], .edge_ink(ink, 150))
  rr <- which(rowSums(ink) > 0); cc <- which(colSums(ink) > 0)
  fill_w <- if (length(cc)) (max(cc) - min(cc) + 1) / W else 0
  fill_h <- if (length(rr)) (max(rr) - min(rr) + 1) / H else 0
  res$clipped_edges <- paste(clipped, collapse = ",")
  res$fill_w <- round(fill_w, 3); res$fill_h <- round(fill_h, 3)
  res$blank <- !any(ink)
  res$width_in <- round(fig$width, 2); res$height_in <- round(fig$height, 2)
  res$width_ok <- fig$width <= 7.5 || grepl("league|rankogram", res$figure)
  res$pass <- !res$blank && res$clipped_edges == "" && fill_w > 0.55 && fill_h > 0.5
  as.data.frame(res, stringsAsFactors = FALSE)
}

#' Contact sheet of all previews for a single visual review by the agent.
nma_contact_sheet <- function(figs, cfg) {
  pv <- vapply(figs, `[[`, "", "preview")
  imgs <- lapply(pv, png::readPNG)
  n <- length(imgs); nc <- min(3, n); nr <- ceiling(n / nc)
  f <- file.path(cfg$outdir, "figures", "contact_sheet.png")
  ragg::agg_png(f, width = 4 * nc, height = 3.4 * nr, units = "in", res = 110, background = "white")
  grid::grid.newpage()
  lay <- grid::grid.layout(nr, nc)
  grid::pushViewport(grid::viewport(layout = lay))
  for (k in seq_len(n)) {
    r <- (k - 1) %/% nc + 1; c <- (k - 1) %% nc + 1
    grid::pushViewport(grid::viewport(layout.pos.row = r, layout.pos.col = c))
    grid::grid.rect(gp = grid::gpar(col = "grey80", fill = NA))
    ar <- ncol(imgs[[k]]) / nrow(imgs[[k]]); cell_ar <- 4 / (3.4 * 0.88)
    if (ar > cell_ar) grid::grid.raster(imgs[[k]], width = grid::unit(0.96, "npc"), y = grid::unit(0.47, "npc"))
    else grid::grid.raster(imgs[[k]], height = grid::unit(0.88, "npc"), y = grid::unit(0.47, "npc"))
    grid::grid.text(basename(pv[k]), y = grid::unit(0.97, "npc"), gp = grid::gpar(fontsize = 8, col = "grey30"))
    grid::popViewport()
  }
  grDevices::dev.off()
  f
}

nma_figures <- function(fit, cfg = nma_defaults()) {
  net <- fit$net; rank <- fit$rank; q <- fit$quality
  font <- .pick_font(cfg, c(net$trts, unlist(cfg$labels)))
  cfg$base_size <- max(cfg$base_size, 6)
  builders <- list(
    network   = function(s) fig_network(net, cfg, font, s),
    league    = function(s) fig_league(fit$league, net, cfg, font, s),
    forest    = function(s) fig_forest(fit$vs_ref, net, cfg, font, s, q = q),
    beading   = function(s) fig_beading(rank, cfg, font, s),
    netsplit  = function(s) fig_netsplit(q, net, cfg, font, s),
    rankogram = function(s) fig_rankogram(rank, cfg, font, s),
    funnel    = function(s) fig_funnel(net, rank, cfg, font, s))
  want <- intersect(c(cfg$figures, cfg$extras), names(builders))
  figs <- list(); qc <- list()
  for (nm in want) {
    s <- cfg$scale[[nm]] %||% 1; it <- 0; fg <- NULL
    repeat {
      it <- it + 1
      fg <- tryCatch({ sp <- builders[[nm]](s); if (is.null(sp)) NULL else .render_preview(sp, cfg, font) },
                     error = function(e) { warning("figure ", nm, " failed: ", conditionMessage(e), call. = FALSE); NULL })
      if (is.null(fg)) break
      chk <- nma_qc_figure(fg, cfg); chk$iteration <- it; chk$scale <- round(s, 3)
      if (!isTRUE(cfg$qc_loop) || chk$pass || it >= cfg$qc_max_iter) break
      # self-correct: ink on an edge -> enlarge canvas; excess whitespace -> shrink canvas
      s <- if (nzchar(chk$clipped_edges)) s * 1.12 else if (chk$fill_w < 0.55 || chk$fill_h < 0.5) s * 0.9 else s
    }
    if (!is.null(fg)) { figs[[nm]] <- fg; qc[[nm]] <- chk }
  }
  # export all formats; fork in parallel where available (figures are independent)
  cores <- if (.Platform$OS.type == "unix") min(length(figs), max(1, parallel::detectCores() - 1), 6) else 1
  exp <- if (cores > 1) parallel::mclapply(figs, .export_fig, cfg = cfg, font = font, mc.cores = cores)
         else lapply(figs, .export_fig, cfg = cfg, font = font)
  for (nm in names(figs)) {
    fg <- if (inherits(exp[[nm]], "try-error") || is.null(exp[[nm]]$files)) .export_fig(figs[[nm]], cfg, font) else exp[[nm]]
    chk <- qc[[nm]]
    chk$files_ok <- length(fg$files) == length(cfg$formats) && all(file.size(fg$files) > 1000)
    # the exported PNG is the file the manuscript embeds: it must pass the same edge rule
    png_f <- grep("\\.png$", fg$files, value = TRUE)
    if (length(png_f)) chk$clipped_edges <- paste(union(strsplit(chk$clipped_edges, ",")[[1]], .edge_ink(.ink(png_f[1]), cfg$dpi)), collapse = ",")
    chk$pass <- chk$pass && chk$files_ok && chk$clipped_edges == ""
    figs[[nm]] <- fg; qc[[nm]] <- chk
    .msg(cfg, sprintf("%-10s %s (iter %d, %.2f x %.2f in)", nm, if (chk$pass) "PASS" else "CHECK", chk$iteration, fg$width, fg$height))
  }
  sheet <- if (length(figs)) nma_contact_sheet(figs, cfg) else NULL
  list(figures = figs, qc = do.call(rbind, qc), contact_sheet = sheet, font = font)
}

# ----------------------------------------------------------------- report -----
nma_report <- function(fit, figs, cfg) {
  net <- fit$net; q <- fit$quality; rt <- fit$rank$table; sm <- net$sm
  ratio <- .is_ratio(sm); nul <- if (ratio) "1" else "0"
  fmtp <- function(p) if (is.null(p) || is.na(p)) "NA" else if (p < 0.001) "<0.001" else formatC(p, format = "f", digits = 3)
  g <- q$geometry; h <- q$heterogeneity; ig <- q$inconsistency_global
  vr <- fit$vs_ref[!fit$vs_ref$is_ref, ]
  sig <- vr[(vr$lower > 0 | vr$upper < 0), ]
  ver <- function(p) as.character(utils::packageVersion(p))
  # CINeMA domains: assessed for at least one comparison / for every comparison
  cin_dom <- c(within_study_bias = "within-study bias (risk of bias weighted by percentage contribution)", reporting_bias = "reporting bias",
               indirectness = "indirectness", imprecision = "imprecision", heterogeneity = "heterogeneity", incoherence = "incoherence")
  cin_ok <- vapply(names(cin_dom), function(d) q$cinema[[d]] %in% .verdict(c("ok", "some", "major")), logical(nrow(q$cinema)))
  cin_ok <- matrix(cin_ok, ncol = length(cin_dom))
  cin_any <- colSums(cin_ok) > 0; cin_all <- colSums(!cin_ok) == 0
  methods <- sprintf(paste0(
    "We performed a frequentist network meta-analysis based on graph theory using the R package netmeta (version %s; meta %s; R %s). ",
    "A %s-effects model was fitted with a common between-study heterogeneity variance (tau^2) across comparisons, estimated by %s; ",
    "multi-arm trials were accounted for by adjusting standard errors. Effects are reported as %s with 95%% confidence intervals%s. ",
    "Treatments were ranked by P-scores; SUCRA and the probability of being best were obtained from %d resamples. ",
    "Global inconsistency was assessed with the design-by-treatment interaction model (Q between designs, random-effects with full design-by-treatment variance) and local inconsistency by separating indirect from direct evidence (back-calculation). ",
    "Small-study effects were explored with a comparison-adjusted funnel plot ordered by ranking when at least 10 studies were available. ",
    "Ranking stability was examined by leave-one-study-out re-estimation of P-scores with tau^2 fixed at its full-network value. ",
    "Concerns about %s were pre-assessed for each estimate with CINeMA-style rules and require reviewer confirmation; %s not assessed, so no overall confidence rating is given."),
    ver("netmeta"), ver("meta"), paste(R.version$major, R.version$minor, sep = "."), cfg$model,
    if (net$method.tau == "REML") "restricted maximum likelihood" else net$method.tau,
    switch(sm, OR = "odds ratios", RR = "risk ratios", HR = "hazard ratios", MD = "mean differences",
           SMD = "standardised mean differences", RD = "risk differences", IRR = "incidence rate ratios", sm),
    if (cfg$model == "random") " and 95% prediction intervals" else "", cfg$nsim,
    paste(cin_dom[cin_any], collapse = ", "),
    if (all(cin_all)) "no domain was" else paste(paste(cin_dom[!cin_all], collapse = ", "),
      if (any(cin_any & !cin_all)) "were not assessed for every comparison (see the table), and the rest were" else "were"))
  results <- sprintf(paste0(
    "The network included %d studies%s comparing %d treatments (%d designs, %d multi-arm). ",
    "Direct evidence was available for %d of %d possible pairwise comparisons. ",
    "%s",
    "%s",
    "Compared with %s, %d treatment(s) showed a statistically significant difference%s. ",
    "%s ranked highest (P-score %.2f; SUCRA %.2f; P(best) %.2f)%s."),
    g$n_studies, if (!is.na(g$total_participants)) sprintf(" (%s participants)", format(g$total_participants, big.mark = ",")) else "",
    g$n_treatments, g$n_designs, g$n_multiarm, g$n_direct_pairs, g$n_possible_pairs,
    if (q$flags[["heterogeneity"]] == "na") "Heterogeneity could not be estimated: the network has as many treatment effects to estimate as independent comparisons (no residual degrees of freedom). "
    else sprintf("Heterogeneity was %s (tau^2 = %.3f; I^2 = %.0f%%%s). ",
                 c(ok = "low to moderate", some = "substantial", major = "considerable")[h$level], h$tau2, 100 * h$I2, if (is.na(h$I2_lower)) "" else sprintf(" [95%% CI %.0f%%-%.0f%%]", 100 * h$I2_lower, 100 * h$I2_upper)),
    if (!is.null(ig$p_random)) sprintf("There was %s evidence of global inconsistency (design-by-treatment Q = %.2f, df = %d, p = %s), and %d of %d split comparison(s) showed direct-indirect disagreement at p < 0.10. ",
                                       if (ig$level == "ok") "no" else "some", ig$Q_between_random, ig$df, fmtp(ig$p_random),
                                       q$n_split_flag, nrow(q$inconsistency_local %||% data.frame())) else "No closed loops were present, so inconsistency could not be assessed. ",
    .lab(net$reference.group, cfg), nrow(sig),
    if (nrow(sig)) paste0(" (", paste(sprintf("%s: %s %s", .lab(sig$treatment, cfg), sm, .fmt_ci(sig$TE, sig$lower, sig$upper, sm, cfg$digits)), collapse = "; "), ")") else "",
    .lab(rt$treatment[1], cfg), rt$Pscore[1], rt$SUCRA[1], rt$Pbest[1],
    if (is.null(q$ranking$loo_top_stable)) ""
    else if (is.na(q$ranking$loo_top_stable)) "; ranking stability could not be examined, because removing any one study drops a treatment or disconnects the network"
    else sprintf(", and remained top-ranked in %.0f%% of the %d leave-one-study-out analyses that were possible", 100 * q$ranking$loo_top_stable, q$ranking$loo_n))
  legends <- c(
    # the legend names only what fig_network() draws: edge numbers and multi-arm shading exist in the "heat" style only
    fig1_network = sprintf("Network of eligible comparisons. Node size is proportional to the number of %s; %s.",
                           if (!is.null(net$n.trts) && all(!is.na(net$n.trts))) "participants randomised" else "studies",
                           if (.style(cfg)$name == "heat") paste0("edge width and numbers show the number of studies directly comparing each pair",
                                                                  if (g$n_multiarm > 0) "; shaded areas mark multi-arm trials" else "")
                           else "edge width is proportional to the number of studies directly comparing each pair"),
    fig2_league = sprintf("League table of all pairwise comparisons (%s, 95%% CI). Lower-left triangle: network estimates (row vs column); upper-right triangle: direct estimates. Bold: 95%% CI excludes %s. Treatments ordered by P-score.", sm, nul),
    fig3_forest = sprintf("Forest plot of network estimates for each treatment versus %s (%s, 95%% CI%s), ordered by P-score.", .lab(net$reference.group, cfg), sm, if (cfg$model == "random") "; grey lines: 95% prediction intervals" else ""),
    fig4_beading = "Beading plot of ranking metrics. Each bead is one treatment placed on a 0-1 scale for P-score, SUCRA and probability of being best; beads further right indicate better ranking.",
    figS1_netsplit = "Direct, indirect and network estimates for comparisons informed by both sources, with the p-value for their disagreement.",
    figS2_rankogram = "Rank probabilities for each treatment (rankogram).",
    figS3_funnel = "Comparison-adjusted funnel plot: each point is a study-specific effect centred at its comparison-specific pooled effect (comparisons oriented by ranking); dashed lines show the pseudo 95% confidence region; Egger-type test P value shown.")
  fl <- function(df) paste(c(paste("|", paste(names(df), collapse = " | "), "|"),
                             paste("|", paste(rep("---", ncol(df)), collapse = " | "), "|"),
                             apply(df, 1, function(r) paste("|", paste(r, collapse = " | "), "|"))), collapse = "\n")
  flag_tab <- data.frame(check = names(q$flags), result = .verdict(q$flags), stringsAsFactors = FALSE)
  rank_tab <- data.frame(Rank = rt$rank, Treatment = .lab(rt$treatment, cfg), `P-score` = .fmt(rt$Pscore, 2), SUCRA = .fmt(rt$SUCRA, 2),
                         `P(best)` = .fmt(rt$Pbest, 2), `Mean rank` = .fmt(rt$mean_rank, 1), check.names = FALSE)
  if (!is.null(q$ranking$loo_max_shift)) rank_tab$`LOO max shift` <- q$ranking$loo_max_shift[rt$treatment]
  md <- c(sprintf("# Network meta-analysis report \u2014 %s", cfg$outcome), "",
          sprintf("_Generated %s by nmakit %s. Model: %s effects, %s, reference = %s, small values %s._", format(Sys.time(), "%Y-%m-%d %H:%M"),
                  NMAKIT_VERSION, cfg$model, sm, .lab(net$reference.group, cfg), cfg$small_values %||% "desirable"), "",
          if (length(fit$prep$issues)) c("## Data issues", "", paste("-", fit$prep$issues), "") else NULL,
          "## Quality checklist", "", fl(flag_tab), "",
          "## Methods (draft)", "", methods, "", "## Results (draft)", "", results, "",
          "## Ranking", "", fl(rank_tab), "",
          "## Confidence in estimates (CINeMA-style pre-assessment)", "",
          paste0("_Automated rules for the domains shown as assessed; the reviewer must confirm them. Reporting bias and indirectness are ",
                 "never assessed here, and a domain shown as \"not assessed\" or \"not assessable\" is not a domain without concerns: ",
                 "no overall confidence is given until every domain has been judged._"), "", fl(q$cinema), "",
          # with no figure (figures = character(0): tables only) this used to stop with "invalid 'times' argument"
          if (!length(figs$figures)) c("## Figures", "", "No figure was produced.") else c(
          "## Figure legends", "", paste0("**", names(figs$figures), "** \u2014 ", legends[vapply(names(figs$figures), function(n) grep(n, names(legends), value = TRUE)[1] %||% "", "")], "\n"),
          "## Figure QC", "", fl(figs$qc[, c("figure", "pass", "clipped_edges", "fill_w", "fill_h", "width_in", "height_in", "iteration")])))
  # map legend keys properly
  if (length(figs$figures)) {
    keys <- vapply(figs$figures, function(f) tools::file_path_sans_ext(basename(f$preview)), "")
    md[grepl("^\\*\\*", md)] <- paste0("**", keys, "** \u2014 ", legends[keys], "\n")
  }
  f <- file.path(cfg$outdir, "report.md"); writeLines(md, f, useBytes = TRUE)
  f
}

# --------------------------------------------------------------- one-call -----
.cache_key <- function(prep, cfg) {
  keep <- cfg[c("sm", "model", "method_tau", "reference", "small_values", "nsim", "seed", "loo", "mid", "allow_subnet")]
  tf <- tempfile(); saveRDS(list(prep$pairwise[, c("studlab", "treat1", "treat2", "TE", "seTE")], prep$rob, keep, NMAKIT_VERSION), tf)
  unname(tools::md5sum(tf))
}

#' Run everything. `data` = path or data.frame; any nma_defaults() key can be passed via ...
nma_run <- function(data, ..., config = NULL) {
  t0 <- Sys.time()
  cfg <- utils::modifyList(nma_defaults(), c(if (is.character(config)) jsonlite::fromJSON(config) else config %||% list(), list(...)))
  dir.create(cfg$outdir, recursive = TRUE, showWarnings = FALSE)
  .msg(cfg, "preparing data")
  prep <- nma_prepare(data, cfg)
  if (is.null(cfg$sm)) cfg$sm <- prep$sm
  key <- .cache_key(prep, cfg); cache_f <- file.path(cfg$outdir, ".cache", paste0(key, ".rds"))
  if (isTRUE(cfg$cache) && file.exists(cache_f)) {
    .msg(cfg, "cache hit: re-using fitted model (figures only)")
    fit <- readRDS(cache_f); fit$prep <- prep
  } else {
    .msg(cfg, "fitting network meta-analysis")
    net <- nma_fit(prep, cfg)
    if (is.null(cfg$small_values)) cfg$small_values <- "desirable"
    rank <- nma_rank(net, cfg)
    .msg(cfg, "quality assessment")
    fit <- list(net = net, rank = rank, prep = prep)
    fit$quality <- nma_quality(net, rank, prep, cfg)
    fit$league <- nma_league(net, rank, cfg)
    fit$vs_ref <- nma_vs_reference(net, rank, cfg)
    if (isTRUE(cfg$cache)) { dir.create(dirname(cache_f), showWarnings = FALSE); saveRDS(fit, cache_f) }
  }
  if (is.null(cfg$small_values)) cfg$small_values <- "desirable"
  .msg(cfg, "rendering figures")
  figs <- nma_figures(fit, cfg)
  tabs <- nma_league_export(fit$league, cfg)
  dir.create(file.path(cfg$outdir, "tables"), showWarnings = FALSE)
  utils::write.csv(fit$rank$table, file.path(cfg$outdir, "tables", "ranking.csv"), row.names = FALSE)
  utils::write.csv(fit$quality$cinema, file.path(cfg$outdir, "tables", "cinema_preassessment.csv"), row.names = FALSE)
  if (!is.null(fit$quality$inconsistency_local)) utils::write.csv(fit$quality$inconsistency_local, file.path(cfg$outdir, "tables", "netsplit.csv"), row.names = FALSE)
  vr <- fit$vs_ref; vr$effect <- .fmt_ci(vr$TE, vr$lower, vr$upper, fit$net$sm, cfg$digits)
  utils::write.csv(vr, file.path(cfg$outdir, "tables", "effects_vs_reference.csv"), row.names = FALSE)
  rep <- nma_report(fit, figs, cfg)
  saveRDS(fit, file.path(cfg$outdir, "nma_fit.rds"))
  summ <- list(
    status = if (!length(figs$figures)) "no_figures" else if (all(figs$qc$pass)) "ok" else "check_figures",
    nmakit = NMAKIT_VERSION, seconds = round(as.numeric(difftime(Sys.time(), t0, units = "secs")), 1),
    outdir = normalizePath(cfg$outdir), format = prep$format, sm = fit$net$sm, model = cfg$model,
    reference = fit$net$reference.group, small_values = cfg$small_values,
    geometry = fit$quality$geometry[c("n_studies", "n_treatments", "n_designs", "n_multiarm", "n_direct_pairs", "total_participants")],
    heterogeneity = fit$quality$heterogeneity[c("tau2", "I2", "I2_lower", "I2_upper", "level")],
    inconsistency_global = fit$quality$inconsistency_global[intersect(c("Q_between_random", "df", "p_random", "level"), names(fit$quality$inconsistency_global))],
    flags = as.list(fit$quality$flags), ranking = fit$rank$table[, c("treatment", "Pscore", "SUCRA", "Pbest")],
    issues = prep$issues, figure_qc = figs$qc, contact_sheet = figs$contact_sheet, font = figs$font,
    files = list(figures = unname(unlist(lapply(figs$figures, `[[`, "files"))), tables = c(tabs, list.files(file.path(cfg$outdir, "tables"), full.names = TRUE)) |> unique(),
                 report = rep, fit = file.path(cfg$outdir, "nma_fit.rds")))
  jsonlite::write_json(summ, file.path(cfg$outdir, "summary.json"), auto_unbox = TRUE, pretty = TRUE, digits = 6, null = "null", na = "null")
  .msg(cfg, sprintf("done in %.1fs -> %s", summ$seconds, file.path(cfg$outdir, "summary.json")))
  invisible(list(fit = fit, figures = figs, summary = summ, cfg = cfg))
}
