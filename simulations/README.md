# Simulation pipeline

This folder generates the market data, charts, and per-round metadata that the
oTree experiment (the `main` app) shows to participants. The market model and
the seed selection are written in R; the wiring that turns the chosen seeds
into the files the app reads is written in Python.

The guiding principle is a **single source of truth**: the chosen seeds and
their round assignment live in `generated_data/selected_seeds.csv`, and
everything downstream (charts, `round_metadata.csv`, `round_series.yml`) is
derived from it. There is no hand-maintained list of seeds anywhere else.

---

## 1. The market model (`code/config.R`, `code/market_simulation.R`)

Each "trading day" is `N = 16` half-hour intervals (09:00–17:00). For one day:

- **Baseline (uninformative) return:** `r_t = mu + eps1_t`, with
  `eps1_t ~ N(0, sigma^2)` — i.i.d., the imbalance carries no information.
- **Predictable (informative) return:** `r_pred_t = mu + imb_t + eps2_t`,
  where `imb_t ~ N(0, sigma_imb^2)` is the order-flow imbalance.
- **Variance matching:** `eps2_t ~ N(0, sigma^2 - sigma_imb^2)` so that
  `Var(r_pred) = Var(r)`. The informative and uninformative days are
  statistically indistinguishable *except* through the imbalance→return
  correlation. (This version of the experiment uses only informative days.)
- **Realized next return** (what the chart at 16:30 is predicting):
  `next_return = mu + last_imbalance + noise` on informative days. This is the
  value used to pay participants, so it must come from the same draw shown in
  the chart.

Parameters (`config.R`): `mu = 0.15`, `sigma = 0.12`, `sigma_imb = 0.09`,
`N_plot = 16`.

`marketsim()` in `market_simulation.R` simulates one day, optionally renders the
two-panel chart (top: return line + dashed mean + prediction dot at 17:00;
bottom: green/red imbalance bars), and returns the series plus `next_return`.
It produces two chart variants per seed:

- `*_access.png` — shows the order-flow (imbalance) panel.
- `*_noaccess.png` — hides it ("You do not have access to order flow data").

`market_simulation.R` is a **pure function file** — sourcing it has no side
effects. The batch that actually renders charts lives in `run_simulations.R`.

---

## 2. Seed selection (`code/select_seeds.R`)

Scans a pool of candidate seeds and assembles a **balanced** set of rounds.
Selection criteria:

- **Predictive correlation** between `r_pred` and the lag-1 imbalance close to
  the theoretical target **~0.67** (`target_corr`), within a tolerance that
  starts at ±0.02 and widens (up to ±0.10) only if a cell cannot be filled.
- **12 paid rounds (round numbers 3–14)** balanced on the sign of the **last
  imbalance bar** (the one that predicts the next return): **6 positive and 6
  negative**. Within each of those two batches, **3 rounds have a positive last
  return and 3 a negative last return** — a balanced 2×2 design on
  (last-imbalance sign × last-return sign), 3 per cell.
- **2 training rounds (round numbers 1–2):** one positive and one negative last
  imbalance, for variety.

**Choosing among draws.** The script tries several candidate master RNG seeds
(`master_seeds`), each producing a different balanced draw from the same keeper
pool, and scores them on **symmetry**: positive vs. negative batches with
similar average |last imbalance| and |last return|, and correlations close to
target (lower score = more symmetric). It prints a comparison table and, by
default, keeps the most symmetric draw. To override, set `chosen_master_seed`
to one of the listed seeds. Other knobs: `candidate_seeds`, `target_corr`,
`tol_start`/`tol_max`.

**Output:** `generated_data/selected_seeds.csv` with columns
`round_number, seed, role, last_imbalance, last_return, corr_pred`. The script
also prints a balance report so you can confirm the 6/6 and 3/3 splits.

---

## 3. Pipeline order

**One command** (requires `Rscript` and Python with numpy/pandas/pyyaml):

```bash
simulations/run_pipeline.sh
# override interpreters if needed:
# PYTHON=python3 RSCRIPT=/opt/R/bin/Rscript simulations/run_pipeline.sh
```

This runs all five steps below in order. Every script resolves its own paths
(the R scripts work both under RStudio "Source" and headless `Rscript`; the
Python scripts are location-independent), so you can also run any step by hand:

| # | Script | Reads | Writes |
|---|--------|-------|--------|
| 1 | `code/select_seeds.R` | candidate seeds (scan) | `generated_data/selected_seeds.csv` |
| 2 | `code/run_simulations.R` | `selected_seeds.csv` | `generated_data/plot_paths/*.png`, `generated_data/consolidated_simulation_results.csv` |
| 3 | `code/merge_roundnumber_seed.py` | `selected_seeds.csv` + `consolidated_simulation_results.csv` | `generated_data/round_metadata.csv` |
| 4 | `generated_data/rename_plots.py` | `round_metadata.csv` + `plot_paths/*.png` | `_static/paths/round_XX_{access,noaccess}_seed_<seed>.png` (clears stale charts first) |
| 5 | `code/build_round_series.py` | `round_metadata.csv` | `data/round_series.yml` **and** `data/round_outcomes.csv` |

After step 5, commit the regenerated `_static/paths/*.png`, the
`generated_data/*.csv` files, and `data/round_series.yml`.

```bash
# from the repo root, after running steps 1–2 in RStudio:
python simulations/code/merge_roundnumber_seed.py
python simulations/generated_data/rename_plots.py
python simulations/code/build_round_series.py
```

---

## 4. How the app consumes it

The `main` app reads `data/round_series.yml` once per session and, for each
round, looks up:

- `seed` — used to build the chart filename
  `paths/round_<NN>_<access|noaccess>_seed_<seed>.png` (chosen per participant
  by whether they have data access that round);
- `next_return` — the realized return used for payoff and forecast accuracy;
- `imbalance_informative` — always `true` in this version.

There is no seed list in the Python app code; `round_series.yml` is the only
thing it depends on, and that file is generated by step 5.

`data/round_outcomes.csv` (`round, seed, info, next_return`) is a flat mirror
of the same realized next returns, regenerated by step 5 alongside the YAML so
it never drifts. The app does not read it; it is kept current only for external
prediction/analysis use.

> **Paid vs. free is independent of the seed.** Whether a round is a paid-data
> or free-data day is drawn live in the app (independently per participant per
> round, probability 0.5); it only controls the fee and which chart variant is
> shown. The seed/market data for a round is the same sequence for everyone.

---

## 5. File map

```
simulations/
├── README.md                     # this file
├── run_pipeline.sh               # one-command end-to-end regeneration
├── code/
│   ├── config.R                  # model parameters
│   ├── market_simulation.R       # marketsim() — pure function, no side effects
│   ├── select_seeds.R            # balanced seed selection -> selected_seeds.csv
│   ├── run_simulations.R         # render charts + consolidated results
│   ├── merge_roundnumber_seed.py # -> round_metadata.csv
│   ├── build_round_series.py     # -> data/round_series.yml
│   ├── order_imbalance_distribution.R  # diagnostics (not in main pipeline)
│   └── value_data.R              # value-of-data theory (not in main pipeline)
└── generated_data/
    ├── selected_seeds.csv        # SINGLE SOURCE OF TRUTH: round -> seed + balance diagnostics
    ├── consolidated_simulation_results.csv
    ├── round_metadata.csv        # round -> seed, in_sample_corr + realized outcomes
    ├── rename_plots.py           # copy charts into _static/paths
    └── plot_paths/               # rendered PNGs (sim_seed-<seed>_info-1_{access,noaccess}.png)
```
