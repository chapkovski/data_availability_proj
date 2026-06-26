# rename_plots.py
#
# Copy the rendered simulation charts into the app's static folder, renaming
# them to the round-based filenames the oTree app expects
# (round_XX_access_seed_<seed>.png / round_XX_noaccess_seed_<seed>.png).
#
# The round->seed mapping is read from round_metadata.csv (no hardcoded dict),
# so it always matches whatever select_seeds.R produced.
#
# Run after merge_roundnumber_seed.py, from simulations/generated_data:
#     python rename_plots.py

import shutil
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent              # simulations/generated_data
STATIC_PATHS = HERE.parent.parent / "_static" / "paths"
STATIC_PATHS.mkdir(parents=True, exist_ok=True)

metadata = pd.read_csv(HERE / "round_metadata.csv")

# Clear stale round charts (e.g. from a previous seed set) so only the current
# seeds remain referenced by the app.
for old in STATIC_PATHS.glob("round_*_*.png"):
    old.unlink()

for _, row in metadata.iterrows():
    rnd = int(row["round_number"])
    seed = int(row["seed"])
    info = int(row["informative"])
    print(rnd, seed, "informative" if info else "uninformative")
    for access in ("access", "noaccess"):
        # The chart for a round is rendered with that round's informative flag.
        source = HERE / "plot_paths" / f"sim_seed-{seed}_info-{info}_{access}.png"
        destination = STATIC_PATHS / f"round_{rnd:02d}_{access}_seed_{seed}.png"
        shutil.copy(source, destination)

print("Copied", len(metadata), "rounds to", STATIC_PATHS)
