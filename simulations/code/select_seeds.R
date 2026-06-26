# select_seeds.R
# -----------------------------------------------------------------------------
# Draw a balanced set of seeds for the INFORMATIVE / UNINFORMATIVE variant.
#
# Design (12 PAID rounds, round numbers 3-14):
#   * 6 INFORMATIVE rounds: the imbalance predicts the next return
#     (corr(r_pred, lag-1 imbalance) ~ target_corr ~ 0.67).
#   * 6 UNINFORMATIVE rounds: the imbalance carries no signal
#     (corr(r, lag-1 imbalance) ~ 0).
#   * Within EACH group: 3 rounds with positive last imbalance and 3 with
#     negative last imbalance (the bar that "would" predict the next return).
#   * Imbalance magnitudes matched: within each imbalance-sign cell, the mean
#     |last imbalance| of the uninformative rounds is matched to that of the
#     informative rounds, so the size of the last imbalance bar does not by
#     itself reveal whether a round was informative -- only the in-chart
#     predictive pattern does.
#   * 2 TRAINING rounds (1-2): one informative, one uninformative.
#
# Output: simulations/generated_data/selected_seeds.csv with columns
#   round_number, seed, role, informative, last_imbalance, next_return, corr
# This is the single source of truth for the rest of the pipeline.
# -----------------------------------------------------------------------------

# ---- Locate this script and set the working directory to simulations/ -------
.this_file <- local({
  args <- commandArgs(trailingOnly = FALSE)
  fa <- grep("^--file=", args, value = TRUE)
  if (length(fa)) return(normalizePath(sub("^--file=", "", fa[1])))
  if (requireNamespace("rstudioapi", quietly = TRUE) && rstudioapi::isAvailable())
    return(normalizePath(rstudioapi::getActiveDocumentContext()$path))
  NA_character_
})
if (!is.na(.this_file)) setwd(dirname(dirname(.this_file)))  # code/ -> simulations/

source("code/config.R")
source("code/market_simulation.R")

# ---- Tunable parameters -----------------------------------------------------
set.seed(20260625)            # reproducible draw; change to redraw a new set
candidate_seeds <- 1:12000    # pool of candidate seeds to scan
target_corr     <- 0.67       # predictive correlation for informative rounds
tol_info        <- 0.03       # |corr_info - target| tolerance
tol_uninf       <- 0.03       # |corr_uninf| tolerance (near zero)
n_per_cell      <- 3          # rounds per (group x imbalance sign) cell
target_imb_mag  <- 0.07       # target |last imbalance| (fraction) for ALL cells,
                              # so +imb and -imb magnitudes match too (~7%).
match_tol_pct   <- 1.0        # max gap (pct pts) between matched |imbalance| means

# ---- Scan candidates: both informative and uninformative realizations -------
# The imbalance series and the in-sample paths depend only on the seed; the
# `informative` flag only selects which return path is shown and how the next
# return is formed. So we simulate each seed in both modes.
scan <- data.frame(
  seed = integer(), last_imb = numeric(),
  corr_info = numeric(), nr_info = numeric(),
  corr_uninf = numeric(), nr_uninf = numeric()
)

for (s in candidate_seeds) {
  sim1 <- marketsim(N = config$N_plot, mu = config$mu, sigma = config$sigma,
                    sigma_imb = config$sigma_imb, seed = s, informative = 1,
                    plot = FALSE, save_png = FALSE, save_excel = FALSE)
  sim0 <- marketsim(N = config$N_plot, mu = config$mu, sigma = config$sigma,
                    sigma_imb = config$sigma_imb, seed = s, informative = 0,
                    plot = FALSE, save_png = FALSE, save_excel = FALSE)

  imb_lag1   <- c(NA, sim1$data$imb[-nrow(sim1$data)])
  corr_info  <- cor(sim1$data$r_pred, imb_lag1, use = "complete.obs")
  corr_uninf <- cor(sim0$data$r,      imb_lag1, use = "complete.obs")
  if (is.na(corr_info) || is.na(corr_uninf)) next

  scan <- rbind(scan, data.frame(
    seed = s, last_imb = tail(sim1$data$imb, 1),
    corr_info = corr_info,  nr_info = sim1$next_return,    # already in percent
    corr_uninf = corr_uninf, nr_uninf = sim0$next_return
  ))
}

# Pick the n seeds whose |last imbalance| is closest to a target magnitude.
closest <- function(df, target_mag, n) {
  df <- df[order(abs(abs(df$last_imb) - target_mag)), , drop = FALSE]
  df[seq_len(n), , drop = FALSE]
}

# ---- Build the informative cells (corr ~ target) ----------------------------
# Select both sign cells around the SAME target magnitude, so +imb and -imb
# cells have matched average |imbalance| (not just info vs uninfo).
info_pool <- scan[abs(scan$corr_info - target_corr) <= tol_info, ]
info_pos  <- info_pool[info_pool$last_imb > 0, ]
info_neg  <- info_pool[info_pool$last_imb < 0, ]
if (nrow(info_pos) < n_per_cell || nrow(info_neg) < n_per_cell) {
  stop("Not enough informative seeds per imbalance sign; widen tol_info or pool.")
}
info_pos_sel <- closest(info_pos, target_imb_mag, n_per_cell)
info_neg_sel <- closest(info_neg, target_imb_mag, n_per_cell)

# Realized mean |last imbalance| per sign cell (fraction units).
m_pos <- mean(abs(info_pos_sel$last_imb))
m_neg <- mean(abs(info_neg_sel$last_imb))

# ---- Build the uninformative cells, matching the imbalance magnitudes -------
used <- c(info_pos_sel$seed, info_neg_sel$seed)
uninf_pool <- scan[abs(scan$corr_uninf) <= tol_uninf & !(scan$seed %in% used), ]
uninf_pos  <- uninf_pool[uninf_pool$last_imb > 0, ]
uninf_neg  <- uninf_pool[uninf_pool$last_imb < 0, ]
if (nrow(uninf_pos) < n_per_cell || nrow(uninf_neg) < n_per_cell) {
  stop("Not enough uninformative seeds per imbalance sign; widen tol_uninf or pool.")
}
# Match each uninformative cell to its informative counterpart's mean magnitude
# (since both informative cells target the same magnitude, all four cells line up).
uninf_pos_sel <- closest(uninf_pos, m_pos, n_per_cell)
uninf_neg_sel <- closest(uninf_neg, m_neg, n_per_cell)

# ---- Diagnostics: report the matched imbalance magnitudes (percent) ---------
cat(sprintf("Informative   mean |last imbalance|: +imb %5.2f%%   -imb %5.2f%%\n",
            100 * m_pos, 100 * m_neg))
cat(sprintf("Uninformative mean |last imbalance|: +imb %5.2f%%   -imb %5.2f%%\n",
            100 * mean(abs(uninf_pos_sel$last_imb)),
            100 * mean(abs(uninf_neg_sel$last_imb))))
gap_pos  <- 100 * abs(mean(abs(uninf_pos_sel$last_imb)) - m_pos)
gap_neg  <- 100 * abs(mean(abs(uninf_neg_sel$last_imb)) - m_neg)
gap_sign <- 100 * abs(m_pos - m_neg)   # +imb vs -imb cell magnitudes
cat(sprintf("Matched-magnitude gaps: info/uninfo +imb %.2f, -imb %.2f | +imb/-imb %.2f (pts)\n",
            gap_pos, gap_neg, gap_sign))
if (gap_pos > match_tol_pct || gap_neg > match_tol_pct || gap_sign > match_tol_pct) {
  warning("Matched imbalance magnitudes differ by more than match_tol_pct; ",
          "consider a larger candidate pool or different seed.")
}

# ---- Assemble paid rounds (informative=1/0) and training --------------------
make_rows <- function(df, informative) {
  data.frame(
    seed = df$seed,
    informative = informative,
    last_imbalance = df$last_imb,
    next_return = if (informative == 1) df$nr_info else df$nr_uninf,
    corr = if (informative == 1) df$corr_info else df$corr_uninf
  )
}
paid <- rbind(
  make_rows(info_pos_sel, 1), make_rows(info_neg_sel, 1),
  make_rows(uninf_pos_sel, 0), make_rows(uninf_neg_sel, 0)
)
paid <- paid[sample(nrow(paid)), ]   # randomize round order

# Two training seeds: one informative, one uninformative, not already used.
used <- c(used, uninf_pos_sel$seed, uninf_neg_sel$seed)
train_info  <- scan[abs(scan$corr_info - target_corr) <= tol_info & !(scan$seed %in% used), ][1, ]
used <- c(used, train_info$seed)
train_uninf <- scan[abs(scan$corr_uninf) <= tol_uninf & !(scan$seed %in% used), ][1, ]
train <- rbind(make_rows(train_info, 1), make_rows(train_uninf, 0))
train <- train[sample(nrow(train)), ]

selected <- rbind(
  data.frame(round_number = 1:2, train),
  data.frame(round_number = 3:14, paid)
)
selected$role <- ifelse(selected$round_number <= 2, "training", "paid")
selected <- selected[, c("round_number", "seed", "role", "informative",
                         "last_imbalance", "next_return", "corr")]

out_dir <- "generated_data"
if (!dir.exists(out_dir)) dir.create(out_dir, recursive = TRUE)
out_file <- file.path(out_dir, "selected_seeds.csv")
write.csv(selected, out_file, row.names = FALSE)
cat("\nSaved:", out_file, "\n")
print(selected)

# ---- Balance report ---------------------------------------------------------
paid_only <- selected[selected$role == "paid", ]
cat("\nPaid-round balance:\n")
cat("  informative:", sum(paid_only$informative == 1),
    "| uninformative:", sum(paid_only$informative == 0), "\n")
for (inf in c(1, 0)) {
  g <- paid_only[paid_only$informative == inf, ]
  cat(sprintf("  %s: last imbalance >0 = %d, <0 = %d\n",
              ifelse(inf == 1, "informative", "uninformative"),
              sum(g$last_imbalance > 0), sum(g$last_imbalance < 0)))
}
