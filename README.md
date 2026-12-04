# Checkout A/B Test

A simulated checkout experiment that tests whether a new checkout flow improves conversion without reducing revenue per visitor. The project includes pre-test power analysis, sample-ratio-mismatch checks, primary and guardrail inference, segment diagnostics, novelty-window checks, and a decision memo.

## Research question

Did the new checkout flow improve conversion without reducing revenue per visitor?

## Experiment design

| Parameter | Value |
|---|---|
| Baseline conversion | 12.0% |
| Minimum detectable effect (MDE) | +1.0 percentage point absolute |
| Alpha / Power | 0.05 / 80% |
| Required sample | ~17,166 visitors per variant |
| Planned sample | 18,000 per variant (36,000 total) |
| Primary metric | Conversion rate |
| Guardrails | RPV, payment failure, checkout error, refund rate |
| Stable window | Days 8-28 (novelty check uses days 1-7) |

Design details are documented in [`docs/experiment_design.md`](docs/experiment_design.md).

## Result

**Decision: DO NOT SHIP.**

The stable window does not clear the pre-registered decision criteria: conversion lift is +0.63 pp (95% CI -0.14 to +1.41 pp, p = 0.109), below the +1.0 pp MDE. RPV is directionally down (-0.91%) and its 95% CI crosses the -2% non-inferiority floor. Payment failure rate also regresses (+0.39 pp, p = 0.007), and AOV among converters falls by 6.02%.

The full sample looks positive on conversion (+0.78 pp, p = 0.023), but the effect weakens after the early window, which is consistent with a novelty effect. The recommended next step is to investigate mobile/payment regressions before retesting.

![Daily conversion by variant](reports/figures/daily_conversion.png)

## Key outputs

| File | Purpose |
|---|---|
| `reports/decision_memo.md` | Ship / no-ship recommendation and business interpretation |
| `reports/analysis_summary.md` | Generated statistical summary |
| `reports/experiment_results.json` | Machine-readable analysis output |
| `reports/figures/` | Daily conversion, device lift, and window comparison charts |
| `docs/experiment_design.md` | Hypotheses, MDE, SRM, guardrails, and analysis plan |
| `data/checkout_ab_test.csv` | Deterministic simulated experiment dataset |

## Reproduce

```bash
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
py -3 scripts/generate_experiment.py
py -3 scripts/analyze_experiment.py
```

## Repository structure

```text
Checkout-AB-Test/
├── data/
│   └── checkout_ab_test.csv
├── docs/
│   └── experiment_design.md
├── reports/
│   ├── figures/
│   ├── analysis_summary.md
│   ├── decision_memo.md
│   └── experiment_results.json
├── scripts/
│   ├── analyze_experiment.py
│   └── generate_experiment.py
├── .gitignore
├── README.md
└── requirements.txt
```

## Limitations

- The dataset is simulated and deterministic for reproducibility; it demonstrates experiment design and decision discipline, not production causality.
- Segment tests are diagnostic and adjusted with Benjamini-Hochberg; they are not powered as primary decisions.
- The RPV non-inferiority margin (-2%) is a practical business threshold and should be calibrated with finance/product stakeholders in a real experiment.
