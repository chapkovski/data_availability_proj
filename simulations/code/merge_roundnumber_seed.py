# merge_roundnumber_seed.py
#
# Join the round->seed assignment (selected_seeds.csv) with the simulation
# outputs (consolidated_simulation_results.csv) to produce round_metadata.csv,
# the per-round table (round_number, seed, next_return, last_return,
# last_imbalance) consumed downstream by rename_plots.py and
# build_round_series.py.
#
# Run after run_simulations.R. Usage (from simulations/code):
#     python merge_roundnumber_seed.py

from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent      # simulations/
DATA = ROOT / "generated_data"

selected = pd.read_csv(DATA / "selected_seeds.csv")
results = pd.read_csv(DATA / "consolidated_simulation_results.csv")

# round->seed mapping is the single source of truth
round_df = selected[["round_number", "seed"]].copy()

# bring in the simulated outcomes by seed
merged = pd.merge(round_df, results, on="seed", how="left")
merged = merged.dropna(subset=["next_return"])
merged["round_number"] = merged["round_number"].astype(int)
merged["seed"] = merged["seed"].astype(int)
merged = merged.sort_values("round_number").reset_index(drop=True)

output_file = DATA / "round_metadata.csv"
merged.to_csv(output_file, index=False)

print("Saved:", output_file)
print(merged)
