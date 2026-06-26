#!/usr/bin/env bash
#
# Regenerate the experiment's seeds, charts, and data files end to end.
#
# Steps:
#   1. select_seeds.R            -> generated_data/selected_seeds.csv
#   2. run_simulations.R         -> generated_data/plot_paths/*.png + consolidated_simulation_results.csv
#   3. merge_roundnumber_seed.py -> generated_data/round_metadata.csv
#   4. rename_plots.py           -> _static/paths/round_XX_*.png (clears stale charts)
#   5. build_round_series.py     -> data/round_series.yml + data/round_outcomes.csv
#
# Usage:
#   simulations/run_pipeline.sh
#
# Requires R (Rscript) and Python with numpy/pandas/pyyaml on PATH. Override the
# interpreters with RSCRIPT=... and PYTHON=... if needed, e.g.:
#   PYTHON=python3 RSCRIPT=/opt/R/bin/Rscript simulations/run_pipeline.sh

set -euo pipefail

SIM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SIM_DIR"

RSCRIPT="${RSCRIPT:-Rscript}"
PYTHON="${PYTHON:-$(command -v python3 || command -v python)}"

command -v "$RSCRIPT" >/dev/null 2>&1 || { echo "ERROR: Rscript not found (set RSCRIPT=...)"; exit 1; }
[ -x "$PYTHON" ] || command -v "$PYTHON" >/dev/null 2>&1 || { echo "ERROR: python not found (set PYTHON=...)"; exit 1; }

echo "==> [1/5] select_seeds.R (choose a balanced seed set)"
"$RSCRIPT" code/select_seeds.R

echo "==> [2/5] run_simulations.R (render charts + consolidated results)"
"$RSCRIPT" code/run_simulations.R

echo "==> [3/5] merge_roundnumber_seed.py (build round_metadata.csv)"
"$PYTHON" code/merge_roundnumber_seed.py

echo "==> [4/5] rename_plots.py (copy charts into _static/paths)"
"$PYTHON" generated_data/rename_plots.py

echo "==> [5/5] build_round_series.py (write round_series.yml + round_outcomes.csv)"
"$PYTHON" code/build_round_series.py

echo "==> Done. Review the diff and commit the regenerated charts and data files."
