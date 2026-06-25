# build_round_series.py
#
# Single source of truth for the round series consumed by the oTree app.
# Reads the simulation metadata (one row per round, with the chosen seed and
# the realized next return) and writes:
#   * data/round_series.yml   - loaded by the app (seed, next_return, informative)
#   * data/round_outcomes.csv - flat table of realized next returns per round
#     (round, seed, info, next_return), kept in sync for any prediction/analysis
#     use even though the app itself reads only round_series.yml.
#
# Run after regenerating the simulations (select_seeds.R -> run_simulations.R
# -> merge_roundnumber_seed.py). Usage:
#     python simulations/code/build_round_series.py

from pathlib import Path
import csv

REPO_ROOT = Path(__file__).resolve().parents[2]
METADATA_CSV = REPO_ROOT / "simulations" / "generated_data" / "round_metadata.csv"
ROUND_SERIES_YML = REPO_ROOT / "data" / "round_series.yml"
ROUND_OUTCOMES_CSV = REPO_ROOT / "data" / "round_outcomes.csv"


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
                # Per-round informativeness (6 informative / 6 uninformative).
                "informative": int(float(row.get("informative", 1))),
            }
        )
    parsed.sort(key=lambda r: r["round_number"])
    return parsed


def write_round_series(rows):
    lines = ["rounds:"]
    for r in rows:
        informative = "true" if r["informative"] == 1 else "false"
        lines.append(f"  - round_number: {r['round_number']}")
        lines.append(f"    seed: {r['seed']}")
        lines.append(f"    next_return: {r['next_return']}")
        lines.append(f"    imbalance_informative: {informative}")
    ROUND_SERIES_YML.write_text("\n".join(lines) + "\n")


def write_round_outcomes(rows):
    with ROUND_OUTCOMES_CSV.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["round", "seed", "info", "next_return"])
        for r in rows:
            writer.writerow(
                [r["round_number"], r["seed"], r["informative"], r["next_return"]]
            )


def main():
    rows = load_rows()
    write_round_series(rows)
    write_round_outcomes(rows)
    print(f"Wrote {len(rows)} rounds to {ROUND_SERIES_YML}")
    print(f"Wrote {len(rows)} rounds to {ROUND_OUTCOMES_CSV}")


if __name__ == "__main__":
    main()
