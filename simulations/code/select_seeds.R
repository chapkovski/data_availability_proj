# select_seeds.R
# -----------------------------------------------------------------------------
# Draw a fresh, balanced set of seeds for the (all-informative) experiment, by
# trying several candidate draws and keeping the most symmetric one.
#
# Selection criteria (per candidate draw):
#   * Predictive correlation between r_pred and the lag-1 imbalance close to the
#     theoretical target (~0.67), within a tolerance widened only if a cell
#     cannot be filled.
#   * The 12 PAID rounds (round numbers 3-14) are balanced on the sign of the
#     LAST imbalance bar: 6 positive and 6 negative. Within each batch, 3 rounds
#     have a positive last return and 3 a negative one (a balanced 2x2 design).
#   * 2 TRAINING rounds (round numbers 1-2): one positive and one negative last
#     imbalance, for variety.
#
# Among candidate draws we prefer the most SYMMETRIC one: positive and negative
# batches with similar average |last imbalance| and |last return|, and
# correlations close to the target. A comparison table is printed; the winner
# (or a manually forced draw) is written to selected_seeds.csv.
#
# Output: simulations/generated_data/selected_seeds.csv
#         (round_number, seed, role, last_imbalance, last_return, corr_pred)
# -----------------------------------------------------------------------------

# ---- Locate this script and set the working directory to simulations/ -------
# Works both under RStudio (Source) and headless `Rscript` (run_pipeline.sh).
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
candidate_seeds   <- 1:8000 # pool of candidate seeds to scan
target_corr       <- 0.67   # theoretical predictive correlation
tol_start         <- 0.02   # initial acceptance tolerance around the target
tol_max           <- 0.10   # widen up to here if a cell is short
tol_step          <- 0.01
n_per_cell        <- 3      # paid rounds per (imb sign x return sign) cell
n_paid_rounds     <- 12
n_training_rounds <- 2

# Candidate master RNG seeds: each yields a different balanced draw from the
# same keeper pool. We score all of them and keep the most symmetric.
master_seeds <- c(11, 23, 42, 77, 101, 256, 404, 777, 1234, 2026, 4242, 90210)
# Set to one of master_seeds to force that draw; NA = auto-pick most symmetric.
chosen_master_seed <- 77

# ---- Scan candidates once ---------------------------------------------------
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

# Draw at a given master seed: widen tolerance until satisfiable. Returns NULL
# if no balanced set exists even at tol_max.
draw_for <- function(master_seed) {
  set.seed(master_seed)
  res <- NULL
  tol <- tol_start
  while (is.null(res) && tol <= tol_max + 1e-9) {
    res <- pick_balanced(tol)
    if (is.null(res)) tol <- tol + tol_step
  }
  res
}

# Symmetry score for a draw (lower = more symmetric). Components, all on the
# raw (fraction) scale: difference in mean |last imbalance| between the + and -
# imbalance batches; difference in mean |last return| between + and - returns;
# and mean absolute deviation of the correlations from the target.
score_draw <- function(res) {
  paid <- res$paid
  imb_pos <- mean(abs(paid$last_imb[paid$last_imb > 0]))
  imb_neg <- mean(abs(paid$last_imb[paid$last_imb < 0]))
  ret_pos <- mean(abs(paid$last_ret[paid$last_ret > 0]))
  ret_neg <- mean(abs(paid$last_ret[paid$last_ret < 0]))
  imb_asym  <- abs(imb_pos - imb_neg)
  ret_asym  <- abs(ret_pos - ret_neg)
  corr_dev  <- mean(abs(paid$corr_pred - target_corr))
  list(
    imb_pos = imb_pos, imb_neg = imb_neg, imb_asym = imb_asym,
    ret_pos = ret_pos, ret_neg = ret_neg, ret_asym = ret_asym,
    corr_dev = corr_dev,
    score = imb_asym + ret_asym + corr_dev
  )
}

# ---- Evaluate all candidate draws -------------------------------------------
draws  <- list()
report <- data.frame()
for (ms in master_seeds) {
  res <- draw_for(ms)
  if (is.null(res)) {
    cat(sprintf("master_seed %6d: no balanced set up to tol +/-%.2f (skipped)\n",
                ms, tol_max))
    next
  }
  sc <- score_draw(res)
  draws[[as.character(ms)]] <- res
  report <- rbind(report, data.frame(
    master_seed = ms,
    tol         = res$tol,
    imb_pos_pct = 100 * sc$imb_pos,
    imb_neg_pct = 100 * sc$imb_neg,
    ret_pos_pct = 100 * sc$ret_pos,
    ret_neg_pct = 100 * sc$ret_neg,
    corr_dev    = sc$corr_dev,
    score       = sc$score
  ))
}
if (nrow(report) == 0) {
  stop("No candidate master seed produced a balanced set. ",
       "Increase candidate_seeds or tol_max, or change master_seeds.")
}

report <- report[order(report$score), ]
cat("\nCandidate draws (sorted by symmetry score, lower = better):\n")
print(report, row.names = FALSE, digits = 4)

# ---- Choose the winner ------------------------------------------------------
if (!is.na(chosen_master_seed)) {
  if (is.null(draws[[as.character(chosen_master_seed)]])) {
    stop("chosen_master_seed ", chosen_master_seed,
         " did not produce a balanced set; pick one from the table above.")
  }
  winner <- chosen_master_seed
  cat(sprintf("\nUsing forced master_seed = %d\n", winner))
} else {
  winner <- report$master_seed[1]
  cat(sprintf("\nAuto-selected most symmetric master_seed = %d (score %.4f)\n",
              winner, report$score[1]))
}
result <- draws[[as.character(winner)]]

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

cat("\nSaved:", out_file, "(master_seed =", winner, ")\n")
print(selected)

# Quick balance report for the chosen draw
paid_only <- selected[selected$role == "paid", ]
cat("\nPaid-round balance:\n")
cat("  last imbalance > 0:", sum(paid_only$last_imbalance > 0),
    "| < 0:", sum(paid_only$last_imbalance < 0), "\n")
cat("  among imb>0: ret>0 =", sum(paid_only$last_imbalance > 0 & paid_only$last_return > 0),
    ", ret<0 =", sum(paid_only$last_imbalance > 0 & paid_only$last_return < 0), "\n")
cat("  among imb<0: ret>0 =", sum(paid_only$last_imbalance < 0 & paid_only$last_return > 0),
    ", ret<0 =", sum(paid_only$last_imbalance < 0 & paid_only$last_return < 0), "\n")
