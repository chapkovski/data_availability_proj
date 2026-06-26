# run_simulations.R
# -----------------------------------------------------------------------------
# Render the access / no-access charts for the chosen seeds and write the
# consolidated results. Driven by selected_seeds.csv (produced by
# select_seeds.R), so the seed set lives in exactly one place.
#
# Pipeline order:
#   1. select_seeds.R              -> generated_data/selected_seeds.csv
#   2. run_simulations.R (this)    -> plot_paths/*.png + consolidated_simulation_results.csv
#   3. merge_roundnumber_seed.py   -> round_metadata.csv
#   4. rename_plots.py             -> _static/paths/round_XX_*.png
#   5. build_round_series.py       -> data/round_series.yml
# -----------------------------------------------------------------------------

# Locate this script and set the working directory to simulations/.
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
source("code/market_simulation.R")   # defines marketsim()

selected_file <- "generated_data/selected_seeds.csv"
if (!file.exists(selected_file)) {
  stop("selected_seeds.csv not found. Run select_seeds.R first.")
}
selected <- read.csv(selected_file, stringsAsFactors = FALSE)

# Each round carries its own informative flag (6 informative / 6 uninformative).
sim_specs <- data.frame(
  seed        = selected$seed,
  informative = selected$informative
)

results <- list()

for (i in seq_len(nrow(sim_specs))) {
  s   <- sim_specs$seed[i]
  inf <- sim_specs$informative[i]

  cat("Running: seed =", s, "| informative =", inf, "\n")

  results[[i]] <- list(
    noaccess = marketsim(
      N = config$N_plot,
      mu = config$mu,
      sigma = config$sigma,
      sigma_imb = config$sigma_imb,
      seed = s,
      informative = inf,
      plot = FALSE,
      save_png = TRUE,
      show_orderflow = FALSE,   # -> *_noaccess.png
      save_excel = FALSE,
      outdir = "generated_data/plot_paths"
    ),
    access = marketsim(
      N = config$N_plot,
      mu = config$mu,
      sigma = config$sigma,
      sigma_imb = config$sigma_imb,
      seed = s,
      informative = inf,
      plot = FALSE,
      save_png = TRUE,
      show_orderflow = TRUE,    # -> *_access.png
      save_excel = FALSE,
      outdir = "generated_data/plot_paths"
    )
  )
}

names(results) <- paste0("seed_", sim_specs$seed, "_info_", sim_specs$informative)

# -----------------------------------------------------------------------------
# Consolidated results. The next return is what the chart at 16:30 predicts, so
# it must come from the same draw shown to participants. Use the access version
# (identical underlying series to noaccess; only the order-flow panel differs).
# -----------------------------------------------------------------------------
which_version <- "access"

consolidated_results <- data.frame(
  seed = sim_specs$seed,
  informative = sim_specs$informative,
  next_return = numeric(nrow(sim_specs)),
  last_return = numeric(nrow(sim_specs)),
  last_imbalance = numeric(nrow(sim_specs))
)

for (i in seq_len(nrow(sim_specs))) {
  inf <- sim_specs$informative[i]
  res <- results[[i]][[which_version]]

  consolidated_results$next_return[i] <- res$next_return

  if (inf == 1) {
    consolidated_results$last_return[i] <- 100 * tail(res$data$r_pred, 1)
  } else {
    consolidated_results$last_return[i] <- 100 * tail(res$data$r, 1)
  }

  consolidated_results$last_imbalance[i] <- 100 * tail(res$data$imb, 1)
}

consolidated_file <- file.path("generated_data/consolidated_simulation_results.csv")
write.csv(consolidated_results, consolidated_file, row.names = FALSE)

cat("\nConsolidated results saved to:", consolidated_file, "\n")
print(consolidated_results)
