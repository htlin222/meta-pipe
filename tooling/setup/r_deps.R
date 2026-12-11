#!/usr/bin/env Rscript
# =============================================================================
# r_deps.R — the pipeline's R dependency tool: one manifest, binaries, one parallel install
# =============================================================================
# Usage (from the repo root):
#   Rscript tooling/setup/r_deps.R                     # install what is missing (all groups that can run here)
#   Rscript tooling/setup/r_deps.R --groups core,nma   # only these groups (see r-packages.txt)
#   Rscript tooling/setup/r_deps.R --check             # report only, install nothing (well under a second)
#   Rscript tooling/setup/r_deps.R --verify            # also load every package (catches broken system libs)
# Environment: MA_R_REPO overrides the repository; MA_R_NCPUS the parallel build count.
#
# Why our own tool (and not install.packages() from cloud.r-project.org, renv::init() or one
# installer per module):
#   * Binaries. On Linux the CRAN mirror serves SOURCE packages, so every package (and its ~100
#     dependencies) is compiled. Posit Package Manager serves prebuilt Linux binaries; on macOS and
#     Windows CRAN binaries are used and compiling from source is never chosen silently.
#     Measured, 11 core packages into an empty library (111 packages in all): see CHANGELOG.
#   * One install call for everything missing across all groups, built in parallel (Ncpus = cores),
#     instead of several scripts each resolving and installing on their own.
#   * Presence checks never load a package (system.file), so a fully installed machine is a no-op.
#   * The fixes the module installers carried: rjags matched to the system JAGS major version,
#     netmeta falling back to a version without Bioconductor dependencies, igraph's libglpk hint,
#     GitHub-only packages, one retry for packages that failed (usually a dropped download).
# Exit status: 0 when every required package of the selected groups is installed, else 1.
# =============================================================================

args <- commandArgs(trailingOnly = TRUE)
flag <- function(f) f %in% args
opt <- function(f, default = NULL) { i <- match(f, args); if (is.na(i) || i == length(args)) default else args[i + 1] }
CHECK <- flag("--check"); VERIFY <- flag("--verify")

script_dir <- local({
  f <- sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1])
  if (is.na(f)) "tooling/setup" else dirname(normalizePath(f))
})
manifest <- opt("--manifest", file.path(script_dir, "r-packages.txt"))

# --- manifest -------------------------------------------------------------------------------------
read_manifest <- function(path) {
  lines <- trimws(sub("#.*$", "", readLines(path, warn = FALSE)))
  rows <- lapply(strsplit(lines[nzchar(lines)], "[[:space:]]+"), function(x)
    data.frame(group = x[1], kind = x[2], spec = x[-(1:2)], stringsAsFactors = FALSE))
  m <- do.call(rbind, rows)
  m$package <- ifelse(m$kind == "github", sub("^.*=", "", m$spec), m$spec)
  m$repo <- ifelse(m$kind == "github", sub("=.*$", "", m$spec), NA_character_)
  bad <- setdiff(m$kind, c("required", "optional", "github"))
  if (length(bad)) stop("unknown kind in ", path, ": ", paste(bad, collapse = ", "))
  m
}
m <- read_manifest(manifest)

# --- system: JAGS (rjags, gemtc, pcnetmeta need it) -----------------------------------------------
jags_major <- local({
  v <- tryCatch(suppressWarnings(system2("pkg-config", c("--modversion", "jags"), stdout = TRUE, stderr = FALSE)),
                error = function(e) character(0))
  if (!length(v) || !nzchar(v[1])) {  # Windows / no pkg-config: look for the jags binary
    if (nzchar(Sys.which("jags"))) return(4L) else return(NA_integer_)
  }
  as.integer(strsplit(v[1], ".", fixed = TRUE)[[1]][1])
})
needs_jags <- c("rjags", "gemtc", "pcnetmeta")

groups <- opt("--groups")
groups <- if (is.null(groups)) {
  g <- unique(m$group)
  if (is.na(jags_major)) {
    cat("JAGS not found: skipping the nma and methods groups (install JAGS: apt install jags / brew install jags).\n")
    g <- setdiff(g, c("nma", "methods"))
  }
  g
} else strsplit(groups, ",")[[1]]
unknown <- setdiff(groups, m$group)
if (length(unknown)) stop("unknown group(s): ", paste(unknown, collapse = ", "), "; have: ", paste(unique(m$group), collapse = ", "))
m <- m[m$group %in% groups, ]

installed <- function(p) nzchar(system.file(package = p))           # never loads the package
missing_of <- function(p) p[!vapply(p, installed, logical(1))]

report <- function() {
  st <- vapply(m$package, installed, logical(1))
  cat("\n")
  for (g in unique(m$group)) {
    s <- m[m$group == g, ]
    ok <- st[m$group == g]
    cat(sprintf("%-11s %d/%d installed", g, sum(ok), length(ok)))
    miss <- s$package[!ok]
    if (length(miss)) cat("  missing:", paste0(miss, ifelse(s$kind[!ok] == "required", "", " (optional)")))
    cat("\n")
  }
  req_missing <- m$package[m$kind == "required" & !st]
  bioc_blocked <- intersect(c("pcnetmeta", "MBNMAdose"), m$package[!st])
  if (length(bioc_blocked))
    cat("Note:", paste(bioc_blocked, collapse = ", "), "can fail when a dependency needs a Bioconductor package",
        "(BigDataStatMeth -> Rhdf5lib) that the CRAN/Posit repository does not serve. They are not needed",
        "for pairwise MA or Bayesian NMA (gemtc). To add them: install.packages('BiocManager');",
        "BiocManager::install('Rhdf5lib'); then rerun r_deps.R. See ENVIRONMENT_QUICK_START.md.\n")
  if (length(req_missing) && is.na(jags_major) && any(req_missing %in% needs_jags))
    cat("Note: rjags, gemtc and pcnetmeta need the JAGS system library first.\n")
  invisible(req_missing)
}

if (CHECK) {
  req_missing <- report()
  quit(status = if (length(req_missing)) 1L else 0L)
}

# --- repository: binaries wherever they exist ------------------------------------------------------
sysname <- Sys.info()[["sysname"]]
codename <- if (sysname == "Linux" && file.exists("/etc/os-release")) {
  x <- readLines("/etc/os-release", warn = FALSE)
  sub("^VERSION_CODENAME=", "", grep("^VERSION_CODENAME=", x, value = TRUE))
} else character(0)
repo <- Sys.getenv("MA_R_REPO", "")
if (!nzchar(repo)) repo <- if (sysname == "Linux" && length(codename) == 1 && nzchar(codename)) {
  sprintf("https://packagemanager.posit.co/cran/__linux__/%s/latest", codename)
} else "https://cloud.r-project.org"
ncpus <- as.integer(Sys.getenv("MA_R_NCPUS", parallel::detectCores()))
options(repos = c(CRAN = repo),
        # Posit Package Manager decides binary vs source from the user agent
        HTTPUserAgent = sprintf("R/%s R (%s)", getRversion(),
                                paste(getRversion(), R.version$platform, R.version$arch, R.version$os)),
        Ncpus = max(1L, ncpus),
        install.packages.compile.from.source = "never")  # macOS/Windows: take the binary, never compile silently

todo <- missing_of(m$package)
if (!length(todo)) {
  cat("All", nrow(m), "R packages of", paste(groups, collapse = ", "), "are installed.\n")
  if (VERIFY) {
    bad <- m$package[!vapply(m$package, function(p) suppressWarnings(requireNamespace(p, quietly = TRUE)), logical(1))]
    if (length(bad)) { cat("Installed but failing to load:", bad, "\n"); quit(status = 1L) }
    cat("All load.\n")
  }
  quit(status = 0L)
}
cat("Repository:", repo, "| parallel builds:", getOption("Ncpus"), "\n")
cat("Missing:", paste(todo, collapse = " "), "\n")
t0 <- Sys.time()

install <- function(pk) if (length(pk)) withCallingHandlers(
  tryCatch(install.packages(pk, quiet = TRUE), error = function(e) cat("install error:", conditionMessage(e), "\n")),
  warning = function(w) { cat("note:", conditionMessage(w), "\n"); invokeRestart("muffleWarning") })
ensure_remotes <- function() if (!installed("remotes")) install("remotes")
rjags_loads <- function() installed("rjags") && isTRUE(tryCatch({ loadNamespace("rjags"); TRUE },
                                                              error = function(e) FALSE))

# 1. rjags first, matched to the system JAGS (gemtc and pcnetmeta build against it)
if ("rjags" %in% todo) {
  if (is.na(jags_major)) {
    cat("Skipping rjags: JAGS is not installed.\n")
  } else if (jags_major < 5) {
    # The current CRAN rjags source needs JAGS 5; JAGS 4 needs rjags 4-16. Try the archived
    # 4-16 (twice: the first build often fails on a dropped download), then the repository's
    # binary, which on Linux (Posit) is built against the distribution's JAGS 4 (#112).
    cat("JAGS", jags_major, ".x -> rjags 4-16\n")
    ensure_remotes()
    for (attempt in 1:2) {
      if (rjags_loads()) break
      tryCatch(remotes::install_version("rjags", version = "4-16", upgrade = "never", quiet = TRUE),
               error = function(e) cat("rjags 4-16 attempt", attempt, "failed:", conditionMessage(e), "\n"))
    }
    if (!rjags_loads()) {
      cat("rjags 4-16 from the archive did not load -> trying the repository binary\n")
      install("rjags")
      if (!rjags_loads()) cat("rjags still does not load: Bayesian NMA (gemtc) will be unavailable.\n",
                              "  Check: jags -v; then rerun: Rscript tooling/setup/r_deps.R --groups nma\n")
    }
  } else install("rjags")
}
if (!installed("rjags")) todo <- setdiff(todo, needs_jags)

# 2. everything else from the repository in ONE parallel call (dependencies resolved once)
batch <- setdiff(todo, c("rjags", m$package[m$kind == "github"]))
install(batch)
retry <- missing_of(batch)
if (length(retry)) { cat("Retrying:", retry, "\n"); install(retry) }

# 3. netmeta: the current release can pull Bioconductor-only dependencies; fall back to 2.9-0
if ("netmeta" %in% todo && !installed("netmeta")) {
  cat("netmeta failed -> installing netmeta 2.9-0 (no Bioconductor dependencies)\n")
  ensure_remotes()
  tryCatch(remotes::install_version("netmeta", version = "2.9-0", upgrade = "never", quiet = TRUE),
           error = function(e) cat("netmeta 2.9-0 failed:", conditionMessage(e), "\n"))
}

# 4. GitHub-only packages (never fatal: the scripts skip the step when they are missing)
for (i in which(m$kind == "github" & m$package %in% todo)) {
  ensure_remotes()
  cat("GitHub:", m$repo[i], "\n")
  tryCatch(remotes::install_github(m$repo[i], upgrade = "never", quiet = TRUE),
           error = function(e) cat(m$package[i], "from GitHub failed:", conditionMessage(e), "\n"))
}

# 5. load-test what was just installed (system libraries are only exercised on load)
fresh <- intersect(todo, m$package[vapply(m$package, installed, logical(1))])
for (p in if (VERIFY) m$package else fresh) {
  msg <- tryCatch({ loadNamespace(p); "" }, error = function(e) conditionMessage(e))
  if (nzchar(msg)) {
    cat(p, "is installed but does not load:", msg, "\n")
    if (grepl("glpk", msg)) cat("  -> install the GLPK library: sudo apt install libglpk40 (Debian/Ubuntu)\n")
  }
}

cat(sprintf("\nDone in %.0f s.", as.numeric(difftime(Sys.time(), t0, units = "secs"))))
req_missing <- report()
quit(status = if (length(req_missing)) 1L else 0L)
