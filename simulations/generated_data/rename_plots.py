import os
import pandas as pd
import shutil
from pathlib import Path

roundnumber_seed = {
    1: 22,
    2: 33,
    3: 154,
    4: 260,
    5: 49,
    6: 58,
    7: 320,
    8: 60,
    9: 101,
    10: 334,
    11: 174,
    12: 418,
    13: 429,
    14: 190,
}

# load main file with seeds and rounds.
metadata=pd.read_csv("round_metadata.csv")

for round in range(1,15):
    seed=roundnumber_seed[round]
    print(round, seed)
    source_access = Path(f"plot_paths/sim_seed-{seed}_info-1_access.png")
    destination_access = Path(f"../../_static/paths/round_{round:02d}_access_seed_{seed}.png")
    shutil.copy(source_access, destination_access)

    source_noaccess = Path(f"plot_paths/sim_seed-{seed}_info-1_noaccess.png")
    destination_noaccess = Path(f"../../_static/paths/round_{round:02d}_noaccess_seed_{seed}.png")
    shutil.copy(source_noaccess, destination_noaccess)
