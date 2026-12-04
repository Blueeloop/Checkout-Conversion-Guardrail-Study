# Experiment Design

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
| Guardrail | Payment failure rate | Payment failures / all visitors | Monitor; no regression beyond practical threshold |
| Guardrail | Checkout error rate | Checkout errors / all visitors | Monitor |
| Guardrail | Refund rate | Refunds / converted visitors | Monitor |
| Diagnostic | AOV | Net revenue / converted visitors | Explains RPV movement |

## Power and sample size

- Baseline conversion: **12.0%**
- Minimum detectable effect (MDE): **+1.0 percentage point** absolute (12.0% -> 13.0%, ~8.3% relative)
- Significance level (alpha): **0.05**, two-sided for planning / one-sided primary test reported
- Power: **80%**
- Required sample: **~17,166 visitors per variant** (normal approximation)
- Planned sample: **18,000 per variant** (36,000 total), allowing minor data loss

## Data quality checks

- **Sample ratio mismatch (SRM)**: chi-square test against 50/50 allocation.
- **Missingness/duplicates**: verify unique `user_id`, required columns, and value ranges.
- **Instrumentation sanity**: conversion cannot be true when net revenue is zero due to payment failure.

## Analysis plan

1. Run SRM and data-quality checks before reading outcome lift.
2. Estimate primary conversion effect with two-proportion z-test and 95% CI.
3. Evaluate guardrails, especially RPV and payment/reliability rates.
4. Run pre-defined segment checks: device, channel, region, new vs returning user. Treat as diagnostic; avoid over-interpreting small subgroups.
5. Check novelty/ramp effects by comparing early (days 1-7) and stable (days 8-28) windows.
6. Make a ship / iterate / roll back recommendation in a decision memo.

## Risks and watch-outs

- **Peeking**: repeated significance checks inflate false positives; the memo includes a cumulative view for transparency but the decision uses the planned full sample.
- **Multiple testing**: segment and guardrail checks increase false discoveries; segment results are diagnostic unless strongly consistent.
- **Novelty effects**: early behavior may differ from steady-state behavior; evaluate early vs stable windows.
- **SRM**: allocation imbalance can invalidate causal interpretation.
- **Simulated data**: this dataset is synthetic and deterministic for reproducibility; findings demonstrate analysis workflow, not production causal impact.
