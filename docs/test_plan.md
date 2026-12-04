# Checkout Conversion Guardrail Study — Test Plan

## Question

Did the new checkout flow improve conversion without reducing revenue per visitor?

## Hypothesis

- **Primary hypothesis (one-sided)**: Treatment conversion rate is higher than control conversion rate.
- **Guardrail hypothesis (non-inferiority)**: Treatment revenue per visitor (RPV) is not materially lower than control.

## Unit of randomization

Visitor/session (`user_id` in the simulated dataset), randomly assigned 50/50 to `control` or `treatment`.

## Metrics

| Type | Metric | Definition | Decision rule |
|---|---|---|---|
| Primary | Conversion rate | Converted visitors / all visitors | Two-proportion z-test, alpha = 0.05, one-sided for lift; report 95% CI |
| Guardrail | Revenue per visitor (RPV) | Net revenue / all visitors | 95% CI for treatment-control difference; flag if lower bound suggests >2% relative regression |
| Guardrail | Payment failure rate | Payment failures / payment attempts (converted or failed) | Monitor; no regression beyond practical threshold |
| Guardrail | Checkout error rate | Checkout errors / all visitors | Monitor |
| Guardrail | Refund rate | Refunds / converted visitors | Monitor |
| Diagnostic | AOV | Net revenue / converted visitors | Explains RPV movement |

## Power and sample size

- Baseline conversion: **12.0%**
- Minimum detectable effect (MDE): **+1.0 percentage point** absolute (12.0% -> 13.0%, ~8.3% relative)
- Significance level (alpha): **0.05**, two-sided for planning / one-sided primary test reported
- Power: **80%**
- Required sample: **~17,166 visitors per variant** at a 12.0% planning baseline (normal approximation)
- Planned sample: **18,000 per variant** (36,000 total), allowing minor data loss
- Retrospective check: using the observed 11.67% control rate, the required sample is **~16,778 per variant**; achieved power at the +1.0 pp MDE is **82.7%**

## Data quality checks

- **Sample ratio mismatch (SRM)**: chi-square test against 50/50 allocation.
- **Missingness/duplicates**: verify unique `user_id`, required columns, and value ranges.
- **Instrumentation sanity**: conversion cannot be true when net revenue is zero due to payment failure.

## Analysis plan

1. Run SRM and data-quality checks before reading outcome lift.
2. Estimate the primary conversion effect on the full pre-planned sample with a two-proportion z-test and 95% CI.
3. Evaluate guardrails, especially RPV and payment/reliability rates.
4. Re-estimate conversion and RPV on the stable window (days 8-28) as a robustness check against novelty.
5. Run pre-defined segment checks: device, channel, region, new vs returning user. Treat as diagnostic; apply Benjamini-Hochberg adjustment.
6. Make a ship / iterate / roll back recommendation in a decision memo.

## Decision rule

Recommend rollout only if the full-sample conversion lift is statistically positive, meets the +1.0 pp
practical threshold, the RPV bootstrap interval clears the -2% non-inferiority floor, SRM passes, and no
segment shows a significant negative effect after multiplicity adjustment. Otherwise, recommend a hold pending further investigation.

## Risks and watch-outs

- **Peeking**: repeated significance checks inflate false positives; the memo includes a cumulative view for transparency but the decision uses the planned full sample.
- **Multiple testing**: segment and guardrail checks increase false discoveries; segment results are diagnostic unless strongly consistent.
- **Novelty effects**: early behavior may differ from steady-state behavior; evaluate early vs stable windows.
- **SRM**: allocation imbalance can invalidate causal interpretation.
- **Simulated data**: this dataset is synthetic and deterministic for reproducibility; findings demonstrate analysis workflow, not production causal impact.
