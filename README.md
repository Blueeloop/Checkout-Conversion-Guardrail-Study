# Checkout Conversion Guardrail Study

**Recommendation: SHIP.**

This project evaluates a simulated 36,000-user checkout experiment end to end: experiment design, data validation, primary-metric inference, revenue guardrails, segment diagnostics, novelty checks, and a final rollout recommendation.

The new checkout flow increased conversion by **+1.52 percentage points** (+13.0% relative, one-sided p < 0.001), exceeded the pre-registered **+1.0 pp** practical threshold, and cleared the revenue-per-visitor non-inferiority guardrail. The stable-window view remained positive, and no segment showed a significant negative effect after multiplicity adjustment.

**[Open the decision board](experiment_dashboard.html)** · **[Read the final decision](outputs/final_decision.md)**

> **Data note:** the dataset is simulated and deterministic. It is built to demonstrate experiment design and decision discipline, not to estimate the effect of a real checkout redesign.

---

## Why this project exists

Checkout experiments often produce a tempting result: conversion goes up, the p-value looks acceptable, and someone asks to ship. The harder question is whether the gain survives the guardrails and remains stable beyond the initial launch window.

This project evaluates that decision with a realistic simulated dataset:

- Conversion improves.
- Revenue per visitor increases.
- Payment failure and checkout error remain stable.
- The early and stable windows both show positive lift.
- Mobile and desktop both trend positive, with mobile strongest.

The analysis confirms the conversion gain is both statistically and practically meaningful and that the guardrails support rollout.

## How this project is presented

The deliverables follow a common A/B-test reporting style: a clear decision rule, machine-readable metrics, a decision memo, reproducible scripts, and a self-contained dashboard. The analysis, simulation, figures, memo, and decision in this repository are original to this project.

## The experiment at a glance

| Item | Value |
|---|---|
| Unit | User / session |
| Arms | 50/50 control vs treatment |
| Sample | 36,000 users (18,000 per arm) |
| Duration | 28 days |
| Primary metric | Purchase conversion |
| Guardrail | Revenue per visitor, 2% non-inferiority floor |
| Secondary checks | AOV, payment failure, checkout error, refund rate |
| Segments | Device, channel, region, new vs returning |
| Power target | 80% at a +1.0 pp MDE |
| Actual power at MDE | 82.7% |

### Decision rule

The treatment ships only if all five conditions hold:

1. Conversion lift is statistically positive at the one-sided 5% level.
2. The observed lift meets or exceeds **+1.0 pp**.
3. The RPV bootstrap interval clears the **−2%** non-inferiority floor.
4. Sample ratio mismatch passes.
5. No segment shows a significant negative effect after BH adjustment.

All five conditions pass in this run.

## How the call is made

### Conversion

For each arm \(v\), the conversion rate is \(\hat{p}_v = x_v / n_v\). The treatment effect is the absolute difference:

\[
\hat{\tau} = \hat{p}_T - \hat{p}_C
\]

A two-proportion z-test provides the one-sided p-value, and a 95% Wilson interval shows the uncertainty around each arm's rate. The absolute lift uses an unpooled normal-approximation interval.

### Revenue guardrail

Revenue per visitor is heavy-tailed, so the difference is bootstrapped at the user level:

- 20,000 resamples per arm.
- Fixed seed `2025`.
- 95% interval from the 2.5th and 97.5th percentiles.
- Non-inferiority is concluded only if the lower bound is above \(-0.02 \times \text{RPV}_{control}\).

### Validity checks

- **SRM:** chi-square goodness-of-fit against 50/50 allocation; p < 0.001 is a validity failure.
- **Data integrity:** unique user IDs, no missing IDs, no negative revenue, no payment failures marked as conversions.
- **Segments:** same two-proportion test, then Benjamini-Hochberg adjustment. Diagnostic only.
- **Novelty:** compare days 1-7 with days 8-28. Early enthusiasm is not durable evidence.
- **Power:** report the achieved power at the pre-registered MDE, plus the detectable lift at 80% power.

## What the data shows

### Conversion: statistically and practically positive

| Metric | Control | Treatment | Effect | 95% CI | p-value |
|---|---:|---:|---:|---:|---:|
| Conversion, full sample | 11.67% | 13.19% | +1.52 pp (+13.0%) | +0.84 to +2.20 pp | < 0.001 |
| Conversion, stable window | 11.65% | 13.02% | +1.38 pp (+11.8%) | +0.60 to +2.15 pp | 0.001 |

The full-sample result is statistically significant (one-sided p < 0.001) and exceeds the **+1.0 pp** practical MDE. The stable-window result remains positive and significant.

### Revenue: the guardrail clears

| Metric | Control | Treatment | Effect | 95% CI |
|---|---:|---:|---:|---:|
| RPV, full sample | ₦1,791.09 | ₦2,047.14 | +14.30% | +₦140.83 to +₦369.93 |
| RPV, stable window | ₦1,807.88 | ₦2,008.38 | +11.09% | +₦70.24 to +₦333.75 |

Both full-sample and stable-window RPV intervals remain comfortably above the **−₦35.82** non-inferiority floor.

Supporting guardrails:

| Component | Control | Treatment | Change |
|---|---:|---:|---:|
| AOV, full sample | ₦15,344.91 | ₦15,521.70 | +1.15% |
| Payment failure | 1.64% | 1.74% | +0.10 pp |
| Checkout error | 1.02% | 1.09% | +0.07 pp |
| Refund rate among converters | 4.33% | 3.71% | -0.62 pp |

Payment failure is measured among payment attempts (converted or failed). The conversion gain is supported by stable guardrails and a positive revenue outcome.

### Novelty: effect persists

| Window | Conversion lift |
|---|---:|
| Days 1-7 | +1.94 pp |
| Days 8-28 | +1.38 pp |

The stable window remains above the practical MDE, supporting a durable effect.

### Segments: broad positive signal

| Dimension | Segment | Control | Treatment | Lift | BH p |
|---|---|---:|---:|---:|---:|
| Device | Desktop | 12.26% | 13.15% | +0.89 pp | 0.109 |
| Device | Mobile | 11.25% | 13.22% | +1.97 pp | < 0.001 |
| Channel | Direct | 11.60% | 13.52% | +1.92 pp | 0.015 |
| Channel | Organic | 11.93% | 13.15% | +1.22 pp | 0.066 |
| Channel | Paid | 11.50% | 13.07% | +1.57 pp | 0.007 |

Mobile is the strongest signal, but all reported segments move in a positive direction. No segment shows a significant negative effect after adjustment.

## Recommendation

**Ship the new checkout flow.**

The conversion lift is statistically significant, exceeds the practical MDE, and remains positive in the stable window. Revenue per visitor improves and clears the non-inferiority floor, while AOV, payment failure, checkout error, and refund rate remain stable.

Post-launch monitoring should still track:

- Mobile and desktop conversion by day to confirm the stable-window lift holds.
- Payment failure and checkout error rates by device and channel.
- Average order value and refund rate to confirm revenue quality.
- Segment-level performance, especially mobile paid traffic, which shows the strongest lift.

## Repository map

```text
Checkout-Conversion-Guardrail-Study/
├── data/
│   ├── simulated_checkout_sessions.csv
│   └── cleaned_checkout_users.csv        # generated, gitignored
├── docs/
│   └── test_plan.md
├── figures/
│   ├── conversion_rates.png
│   ├── revenue_guardrail.png
│   ├── segment_lift.png
│   └── novelty_trend.png
├── outputs/
│   ├── experiment_metrics.csv
│   └── final_decision.md
├── simulate_checkout_traffic.py
├── checkout_experiment_analysis.py
├── render_experiment_dashboard.py
├── experiment_dashboard.html
├── index.html
├── requirements.txt
├── LICENSE
└── README.md
```

### What each file does

| File | Purpose |
|---|---|
| `simulate_checkout_traffic.py` | Deterministic data generator |
| `checkout_experiment_analysis.py` | Validation, inference, guardrails, figures, memo |
| `render_experiment_dashboard.py` | Builds the self-contained decision board |
| `outputs/experiment_metrics.csv` | Machine-readable metrics |
| `outputs/final_decision.md` | Full decision memo |
| `figures/` | Exported analysis charts |
| `experiment_dashboard.html` | Self-contained decision board |
| `index.html` | Redirect to the board |
| `docs/test_plan.md` | Hypotheses, metrics, power, checks, risks |

## Run it

```bash
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

py -3 simulate_checkout_traffic.py
py -3 checkout_experiment_analysis.py
py -3 render_experiment_dashboard.py
```

The generator is deterministic. Running the three commands reproduces the dataset, metrics, figures, memo, and dashboard.

## Caveats

- **Simulated data.** The results demonstrate methodology and decision discipline, not production causality.
- **External validity.** Seasonality, marketing-mix shifts, fraud, and live payment-provider incidents are not modelled.
- **Segment power.** Subgroup tests are exploratory and multiplicity-adjusted; they should not be used as standalone ship criteria.
- **Guardrail calibration.** The 2% RPV floor is a practical business threshold and should be agreed with finance and product before a live test.
- **Peeking.** Daily results are shown for transparency; the decision uses the pre-planned sample. A live test should pre-register its monitoring policy.

## License

MIT — see [LICENSE](LICENSE).
