\name{metapipe-package}
\alias{metapipe-package}
\alias{metapipe}
\alias{fig_beading}
\alias{fig_forest}
\alias{fig_funnel}
\alias{fig_league}
\alias{fig_netsplit}
\alias{fig_network}
\alias{fig_rankogram}
\alias{mp_bayes_figures}
\alias{mp_bayes_nma}
\alias{mp_example}
\alias{mp_nma}
\alias{mp_write}
\alias{mtc_run_par}
\alias{nma_contact_sheet}
\alias{nma_defaults}
\alias{nma_figures}
\alias{nma_fit}
\alias{nma_league}
\alias{nma_league_export}
\alias{nma_prepare}
\alias{nma_qc_figure}
\alias{nma_quality}
\alias{nma_rank}
\alias{nma_read}
\alias{nma_report}
\alias{nma_run}
\alias{nma_vs_reference}
\alias{with_parallel_chains}
\alias{print.mp_bayes}
\title{One-call network meta-analysis engines of the meta-pipe pipeline}
\description{
Frequentist NMA with journal figures and quality checks (\code{mp_nma}, = nmakit's
\code{nma_run}; \code{nma_*} and \code{fig_*} are its steps), and a Bayesian arm-level NMA of a
binary outcome with parallel, seed-reproducible chains (\code{mp_bayes_nma}, \code{mp_write},
\code{mp_bayes_figures}; \code{mtc_run_par} and \code{with_parallel_chains} run gemtc chains in
parallel). Results are identical to the pipeline's R templates (parity-tested).
}
\usage{
mp_nma(data, ...)
mp_bayes_nma(data, reference = NULL, small_values = c("undesirable", "desirable"),
             model = c("random", "fixed"), prior = c("unif2", "hn05"), labels = NULL,
             outcome = "event", seed = 20260101L, n_adapt = 5000, n_iter = 50000, thin = 10,
             nodesplit = TRUE, nodesplit_iter = 30000, parallel = TRUE, n_chain = 4)
mp_write(x, dir = ".", tag = "main")
mp_bayes_figures(x, dir = ".", tag = "main", ci_sep = " to ", width = 7.1, font = "sans")
mp_example(name = c("binary", "contrast", "continuous", "tdxd_pcr"))
}
\arguments{
\item{data}{CSV path or data frame. \code{mp_bayes_nma}: columns study, treatment, event, n.}
\item{...}{any \code{nma_defaults()} setting, e.g. \code{small_values}, \code{sm}, \code{outdir}.}
\item{reference}{reference treatment (default: most connected node).}
\item{small_values}{\code{"undesirable"} if a higher event rate is better, else \code{"desirable"}.}
\item{model, prior}{random or fixed effects; heterogeneity prior U(0, 2) or half-normal(0, 0.5).}
\item{labels}{named vector of display names, or a CSV with columns treatment,label.}
\item{outcome}{outcome label for figure axes.}
\item{seed, n_adapt, n_iter, thin, n_chain}{MCMC settings (defaults as in nma_15).}
\item{nodesplit, nodesplit_iter}{run node-splitting (random effects) and its iterations.}
\item{parallel}{run chains in parallel (same draws as serial).}
\item{x}{an \code{mp_bayes} object.}
\item{dir, tag}{output folder and run name used in file names.}
\item{ci_sep, width, font}{figure interval separator, width in inches and font family.}
\item{name}{bundled example dataset.}
}
\value{\code{mp_nma}: list with fit, figures, summary, cfg. \code{mp_bayes_nma}: object of class
\code{mp_bayes} with or_vs_ref, sucra, league, nodesplit, summary_text, fit, network.}
\examples{
\dontrun{
res <- mp_nma(mp_example("binary"), small_values = "undesirable", outdir = tempfile())
x <- mp_bayes_nma(mp_example("tdxd_pcr"), outcome = "pCR")
mp_write(x, tempdir()); mp_bayes_figures(x, tempdir())
}
}
