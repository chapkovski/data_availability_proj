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
imb_band        <- 0.015      # keep |last imbalance| within +/- this of the target
target_ret      <- 100 * config$mu  # common last_return target (percent, ~15%),
                              # picked within the imbalance band to even last_return.
match_tol_pct   <- 1.5        # max gap (pct pts) between matched cell means

# ---- Scan candidates: both informative and uninformative realizations -------
# The imbalance series and the in-sample paths depend only on the seed; the
# `informative` flag only selects which return path is shown and how the next
# return is formed. So we simulate each seed in both modes.
scan <- data.frame(
  seed = integer(), last_imb = numeric(),
  corr_info = numeric(), nr_info = numeric(), last_ret_info = numeric(),
  corr_uninf = numeric(), nr_uninf = numeric(), last_ret_uninf = numeric()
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
    corr_info = corr_info,  nr_info = sim1$next_return,    # percent
    last_ret_info = 100 * tail(sim1$data$r_pred, 1),       # last shown return (info)
    corr_uninf = corr_uninf, nr_uninf = sim0$next_return,
    last_ret_uninf = 100 * tail(sim0$data$r, 1)            # last shown return (uninfo)
  ))
}

# Pick n seeds in a sign cell: first keep |last imbalance| within the target
# band, then among those take the n whose last shown return is closest to
# target_ret. This matches BOTH the imbalance magnitude (~target_imb_mag) and
# the last return (~target_ret) across all four cells.
pick_cell <- function(df, positive, last_ret_col, label) {
  cell <- df[if (positive) df$last_imb > 0 else df$last_imb < 0, , drop = FALSE]
  cell <- cell[abs(abs(cell$last_imb) - target_imb_mag) <= imb_band, , drop = FALSE]
  if (nrow(cell) < n_per_cell) {
    stop(sprintf("Only %d seeds in cell '%s' within the imbalance band; ",
                 nrow(cell), label),
         "widen imb_band / tolerances or enlarge candidate_seeds.")
  }
  cell <- cell[order(abs(cell[[last_ret_col]] - target_ret)), , drop = FALSE]
  cell[seq_len(n_per_cell), , drop = FALSE]
}

# ---- Build the informative cells (corr ~ target) ----------------------------
info_pool <- scan[abs(scan$corr_info - target_corr) <= tol_info, ]
info_pos_sel <- pick_cell(info_pool, TRUE,  "last_ret_info", "info +imb")
info_neg_sel <- pick_cell(info_pool, FALSE, "last_ret_info", "info -imb")

# ---- Build the uninformative cells (corr ~ 0), excluding used seeds ----------
used <- c(info_pos_sel$seed, info_neg_sel$seed)
uninf_pool <- scan[abs(scan$corr_uninf) <= tol_uninf & !(scan$seed %in% used), ]
uninf_pos_sel <- pick_cell(uninf_pool, TRUE,  "last_ret_uninf", "uninfo +imb")
uninf_neg_sel <- pick_cell(uninf_pool, FALSE, "last_ret_uninf", "uninfo -imb")

# ---- Diagnostics: matched |imbalance| and last return per cell (percent) ----
cells <- list(
  list("info   +imb", info_pos_sel,  "last_ret_info"),
  list("info   -imb", info_neg_sel,  "last_ret_info"),
  list("uninfo +imb", uninf_pos_sel, "last_ret_uninf"),
  list("uninfo -imb", uninf_neg_sel, "last_ret_uninf")
)
cat(sprintf("%-12s %12s %12s\n", "cell", "mean|imb|%", "mean lastret%"))
mags <- c(); rets <- c()
for (cinfo in cells) {
  lab <- cinfo[[1]]; df <- cinfo[[2]]; rc <- cinfo[[3]]
  mag <- 100 * mean(abs(df$last_imb)); ret <- mean(df[[rc]])
  mags <- c(mags, mag); rets <- c(rets, ret)
  cat(sprintf("%-12s %12.2f %12.2f\n", lab, mag, ret))
}
cat(sprintf("Spread across cells: |imb| %.2f pts, last return %.2f pts\n",
            max(mags) - min(mags), max(rets) - min(rets)))
if ((max(mags) - min(mags)) > match_tol_pct) {
  warning("Imbalance magnitudes vary by more than match_tol_pct across cells.")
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
