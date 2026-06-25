# build_round_series.py
#
# Single source of truth for the round series consumed by the oTree app.
# Reads the simulation metadata (one row per round, with the chosen seed and
# the realized next return) and writes data/round_series.yml, which the app
# loads to learn, for each round: the chart seed, the realized next return,
# and whether the imbalance was informative.
#
# Run after regenerating the simulations (select_seeds.R -> run_simulations.R
# -> merge_roundnumber_seed.py). Usage:
#     python simulations/code/build_round_series.py

from pathlib import Path
import csv

REPO_ROOT = Path(__file__).resolve().parents[2]
METADATA_CSV = REPO_ROOT / "simulations" / "generated_data" / "round_metadata.csv"
ROUND_SERIES_YML = REPO_ROOT / "data" / "round_series.yml"

# Every round is informative in this version of the experiment.
IMBALANCE_INFORMATIVE = True


def load_rows():
    with METADATA_CSV.open() as f:
        rows = list(csv.DictReader(f))
    parsed = []
    for row in rows:
        parsed.append(
            {
                "round_number": int(float(row["round_number"])),
                "seed": int(float(row["seed"])),
                "next_return": float(row["next_return"]),
            }
        )
    parsed.sort(key=lambda r: r["round_number"])
    return parsed


def write_round_series(rows):
    lines = ["rounds:"]
    for r in rows:
        lines.append(f"  - round_number: {r['round_number']}")
        lines.append(f"    seed: {r['seed']}")
        lines.append(f"    next_return: {r['next_return']}")
        lines.append(f"    imbalance_informative: {str(IMBALANCE_INFORMATIVE).lower()}")
    ROUND_SERIES_YML.write_text("\n".join(lines) + "\n")


def main():
    rows = load_rows()
    write_round_series(rows)
    print(f"Wrote {len(rows)} rounds to {ROUND_SERIES_YML}")


if __name__ == "__main__":
    main()
