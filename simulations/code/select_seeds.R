# select_seeds.R
# -----------------------------------------------------------------------------
# Draw a fresh, balanced set of seeds for the (all-informative) experiment.
#
# Selection criteria:
#   * Predictive correlation between r_pred and the lag-1 imbalance close to the
#     theoretical target (~0.67), within a tolerance that is widened only if a
#     cell cannot be filled.
#   * The 12 PAID rounds (round numbers 3-14) are balanced on the sign of the
#     LAST imbalance bar (the one that predicts the next return): 6 positive and
#     6 negative. Within each of those two batches, 3 rounds have a positive
#     last return and 3 a negative last return (a balanced 2x2 design).
#   * 2 TRAINING rounds (round numbers 1-2): one positive and one negative last
#     imbalance, for variety.
#
# Output: simulations/generated_data/selected_seeds.csv
#         (round_number, seed, role, last_imbalance, last_return, corr_pred)
# This CSV is the single source of truth consumed by run_simulations.R,
# merge_roundnumber_seed.py, rename_plots.py and build_round_series.py.
# -----------------------------------------------------------------------------

library(here)
library(rstudioapi)
setwd(dirname(getActiveDocumentContext()$path))
setwd("..")

source("code/config.R")
source("code/market_simulation.R")

# ---- Tunable parameters -----------------------------------------------------
set.seed(20260625)          # reproducible draw; change to redraw a new set
candidate_seeds   <- 1:8000 # pool of candidate seeds to scan
target_corr       <- 0.67   # theoretical predictive correlation
tol_start         <- 0.02   # initial acceptance tolerance around the target
tol_max           <- 0.10   # widen up to here if a cell is short
tol_step          <- 0.01
n_per_cell        <- 3      # paid rounds per (imb sign x return sign) cell
n_paid_rounds     <- 12
n_training_rounds <- 2

# ---- Scan candidates --------------------------------------------------------
scan <- data.frame(
  seed       = integer(),
  corr_pred  = numeric(),
  last_imb   = numeric(),
  last_ret   = numeric()
)

for (s in candidate_seeds) {
  sim <- marketsim(
    N           = config$N_plot,
    mu          = config$mu,
    sigma       = config$sigma,
    sigma_imb   = config$sigma_imb,
    seed        = s,
    informative = 1,
    plot        = FALSE,
    save_png    = FALSE,
    save_excel  = FALSE
  )

  imb_lag1  <- c(NA, sim$data$imb[-nrow(sim$data)])
  corr_pred <- cor(sim$data$r_pred, imb_lag1, use = "complete.obs")
  if (is.na(corr_pred)) next

  scan <- rbind(scan, data.frame(
    seed      = s,
    corr_pred = corr_pred,
    last_imb  = tail(sim$data$imb, 1),
    last_ret  = tail(sim$data$r_pred, 1)
  ))
}

# ---- Helper: draw a balanced set at a given tolerance -----------------------
pick_balanced <- function(tol) {
  ok <- scan[abs(scan$corr_pred - target_corr) <= tol, ]
  if (nrow(ok) == 0) return(NULL)

  cells <- list(
    pp = ok[ok$last_imb > 0 & ok$last_ret > 0, ],  # imb +, ret +
    pn = ok[ok$last_imb > 0 & ok$last_ret < 0, ],  # imb +, ret -
    np = ok[ok$last_imb < 0 & ok$last_ret > 0, ],  # imb -, ret +
    nn = ok[ok$last_imb < 0 & ok$last_ret < 0, ]   # imb -, ret -
  )
  # Need n_per_cell paid in each cell, plus 1 training in a + and a - imb cell.
  need <- c(pp = n_per_cell + 1, pn = n_per_cell,
            np = n_per_cell + 1, nn = n_per_cell)
  if (any(sapply(names(need), function(k) nrow(cells[[k]]) < need[[k]]))) {
    return(NULL)
  }

  take <- function(df, n) df[sample(nrow(df), n), , drop = FALSE]
  pp <- take(cells$pp, n_per_cell + 1)
  pn <- take(cells$pn, n_per_cell)
  np <- take(cells$np, n_per_cell + 1)
  nn <- take(cells$nn, n_per_cell)

  # Last row of pp / np become the two training seeds (one +imb, one -imb).
  train <- rbind(pp[n_per_cell + 1, ], np[n_per_cell + 1, ])
  pp <- pp[seq_len(n_per_cell), ]
  np <- np[seq_len(n_per_cell), ]

  paid <- rbind(pp, pn, np, nn)
  paid <- paid[sample(nrow(paid)), ]            # randomize round order
  train <- train[sample(nrow(train)), ]

  list(paid = paid, train = train, tol = tol)
}

# ---- Widen tolerance until the design is satisfiable ------------------------
result <- NULL
tol <- tol_start
while (is.null(result) && tol <= tol_max + 1e-9) {
  result <- pick_balanced(tol)
  if (is.null(result)) tol <- tol + tol_step
}
if (is.null(result)) {
  stop("Could not assemble a balanced seed set even at the maximum tolerance. ",
       "Increase candidate_seeds or tol_max.")
}

cat(sprintf("Balanced set found at tolerance +/-%.2f around corr=%.2f\n",
            result$tol, target_corr))

# ---- Assemble round assignment ----------------------------------------------
selected <- rbind(
  data.frame(round_number = seq_len(n_training_rounds),
             result$train[, c("seed", "last_imb", "last_ret", "corr_pred")],
             role = "training"),
  data.frame(round_number = n_training_rounds + seq_len(n_paid_rounds),
             result$paid[, c("seed", "last_imb", "last_ret", "corr_pred")],
             role = "paid")
)
selected <- selected[, c("round_number", "seed", "role",
                         "last_imb", "last_ret", "corr_pred")]
names(selected)[names(selected) == "last_imb"] <- "last_imbalance"
names(selected)[names(selected) == "last_ret"] <- "last_return"

# express the diagnostic columns in percent, like the rest of the pipeline
selected$last_imbalance <- 100 * selected$last_imbalance
selected$last_return    <- 100 * selected$last_return

out_dir <- "generated_data"
if (!dir.exists(out_dir)) dir.create(out_dir, recursive = TRUE)
out_file <- file.path(out_dir, "selected_seeds.csv")
write.csv(selected, out_file, row.names = FALSE)

cat("Saved:", out_file, "\n")
print(selected)

# Quick balance report
paid_only <- selected[selected$role == "paid", ]
cat("\nPaid-round balance:\n")
cat("  last imbalance > 0:", sum(paid_only$last_imbalance > 0),
    "| < 0:", sum(paid_only$last_imbalance < 0), "\n")
cat("  among imb>0: ret>0 =", sum(paid_only$last_imbalance > 0 & paid_only$last_return > 0),
    ", ret<0 =", sum(paid_only$last_imbalance > 0 & paid_only$last_return < 0), "\n")
cat("  among imb<0: ret>0 =", sum(paid_only$last_imbalance < 0 & paid_only$last_return > 0),
    ", ret<0 =", sum(paid_only$last_imbalance < 0 & paid_only$last_return < 0), "\n")
