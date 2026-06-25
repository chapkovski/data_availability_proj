# merge_roundnumber_seed.py
#
# Join the round->seed assignment (selected_seeds.csv) with the simulation
# outputs (consolidated_simulation_results.csv) to produce round_metadata.csv,
# the per-round table (round_number, seed, informative, in_sample_corr,
# next_return, last_return, last_imbalance) consumed downstream by
# rename_plots.py and build_round_series.py. `informative` is 1 for rounds
# where the imbalance predicts the next return and 0 otherwise; in_sample_corr
# is corr between the shown return and the lag-1 imbalance over the 16 intervals.
#
# Run after run_simulations.R. Usage (from simulations/code):
#     python merge_roundnumber_seed.py

from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent      # simulations/
DATA = ROOT / "generated_data"

selected = pd.read_csv(DATA / "selected_seeds.csv")
results = pd.read_csv(DATA / "consolidated_simulation_results.csv")

# round->seed mapping plus the informative flag and in-sample correlation
round_df = selected[["round_number", "seed", "informative", "corr"]].copy()
round_df = round_df.rename(columns={"corr": "in_sample_corr"})

# bring in the simulated outcomes by seed (drop the duplicate informative col
# from results so the selected assignment is authoritative)
results = results.drop(columns=["informative"], errors="ignore")
merged = pd.merge(round_df, results, on="seed", how="left")
merged = merged.dropna(subset=["next_return"])
merged["round_number"] = merged["round_number"].astype(int)
merged["seed"] = merged["seed"].astype(int)
merged["informative"] = merged["informative"].astype(int)
merged = merged.sort_values("round_number").reset_index(drop=True)

output_file = DATA / "round_metadata.csv"
merged.to_csv(output_file, index=False)

print("Saved:", output_file)
print(merged)
