# Decision Memo: Checkout Conversion A/B Test

**Date:** 2026-12-04  
**Owner:** Data / Product Analytics  
**Decision:** **DO NOT SHIP** the new checkout flow

## Context

The experiment tested whether the new checkout flow improved conversion without reducing revenue per visitor (RPV). The test was pre-registered with a 12.0% baseline conversion, a +1.0 percentage point minimum detectable effect (MDE), 80% power, alpha = 0.05, and 18,000 visitors per variant.

## Data quality and validity

- **SRM:** Pass (18,000 control / 18,000 treatment; chi-square = 0.00, p = 1.00).
- **Data quality:** Pass (no duplicate user IDs, no missing IDs, no negative revenue rows, no payment-failure rows marked converted).
- **Peeking:** Daily movement was reviewed for monitoring only; the decision is based on the planned full sample and the pre-registered stable window.
- **Novelty effect:** Early days 1-7 showed a larger apparent lift (+1.21 pp, p = 0.081) than the stable window days 8-28 (+0.63 pp, p = 0.109), so early optimism fades.

## Results

| Metric | Control | Treatment | Effect | 95% CI | p-value | Readout |
|---|---:|---:|---:|---:|---:|---|
| Conversion, stable window | 11.65% | 12.28% | +0.63 pp (+5.44%) | -0.14 pp to +1.41 pp | 0.109 | Not significant; below MDE |
| Conversion, full sample | 11.67% | 12.45% | +0.78 pp (+6.66%) | +0.10 pp to +1.45 pp | 0.023 | Significant, but contaminated by early-window lift |
| RPV, stable window | ₦1,807.88 | ₦1,791.35 | -0.91% | -₦143.99 to +₦110.91 | 0.799 | No significant regression, but CI crosses non-inferiority floor |
| RPV, full sample | ₦1,791.09 | ₦1,827.23 | +2.02% | -₦81.51 to +₦153.78 | 0.547 | Inconclusive |
| AOV, stable window | ₦15,523.61 | ₦14,588.38 | -6.02% | -₦1,228.89 to -₦641.57 | <0.001 | Material drop among converters |

## Guardrails and diagnostics

- **RPV guardrail:** The stable-window RPV lower CI bound (-₦143.99) is below the pre-registered -2% non-inferiority floor (-₦36.16). The RPV guardrail does not pass.
- **Payment failure:** 1.78% control vs 2.18% treatment (+0.39 pp, p = 0.007). Regression.
- **Checkout error:** 0.99% control vs 1.12% treatment (+0.12 pp, p = 0.261). Not significant.
- **Refund rate among converters:** 3.47% control vs 3.84% treatment (+0.36 pp, p = 0.528). Not significant.
- **Segments (BH-adjusted, stable window):** Mobile conversion lift is positive (+1.56 pp, BH p = 0.025), while desktop is negative (-0.69 pp, BH p = 0.356). Paid channel lift is -1.01 pp (BH p = 0.150). These are diagnostic signals, not standalone ship criteria.

## Interpretation

The full sample appears positive on conversion, but the pre-registered stable window does not meet the MDE or statistical significance, and the early window is stronger than the stable window. The treatment also shows a meaningful AOV decline and higher payment-failure rate, which puts the RPV guardrail at risk. The pattern suggests the new flow may help mobile conversion but creates reliability or basket-value tradeoffs that erase business value.

## Recommendation

**Do not ship broadly.** 

1. **Investigate mobile-only gains vs desktop/payment regressions.** Instrument the payment step and compare basket composition by device.
2. **Fix payment failure and AOV regression before retesting.** Prioritise checkout error/payment provider telemetry and promotion/pricing display parity.
3. **Rerun as a targeted follow-up test** if the mobile hypothesis remains strong: mobile-only rollout candidate, pre-registered segment, same guardrails, and at least the original MDE/power.

## Limitations

- This is a deterministic simulated dataset for portfolio analysis; it demonstrates decision discipline, not production causality.
- Segment tests are underpowered relative to the primary test and should be treated as diagnostic.
- External validity is limited: no seasonality, marketing mix shifts, or live payment-provider incidents are modeled beyond the simulated fields.
