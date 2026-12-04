# Final Decision — Checkout Conversion Guardrail Study

**Date:** 2026-12-04
**Experiment:** New checkout flow (treatment) vs existing checkout (control)
**Data:** Deterministic simulated experiment (`36,000` users; 18,000 per variant)

## 1. Executive summary
The new checkout flow improved conversion from **11.67%** to **13.19%**
(absolute lift **+1.52 pp**, relative **+13.0%**;
one-sided p = **0.000**). The +1.0 pp practical threshold was met, and the
revenue-per-visitor guardrail cleared non-inferiority: RPV moved from **₦1,791.09** to
**₦2,047.14** (**+14.30%**), with a bootstrap 95% CI of
**[+₦140.83, +₦369.93]** versus a non-inferiority floor of
**−₦35.82**.

**Recommendation: SHIP.** The conversion lift is statistically and practically meaningful, and the
revenue guardrail remains within the pre-registered non-inferiority margin.

## 2. Primary outcome — Did conversion improve?
- Control conversion: **11.6722%** (2,101/18,000 users)
- Treatment conversion: **13.1889%** (2,374/18,000 users)
- Absolute lift: **+1.52 pp** | Relative lift: **+13.0%**
- 95% CI for absolute lift: **[+0.84 pp, +2.20 pp]**
- Two-sided p = **0.000** | One-sided p (treatment > control) = **0.000**
- Practical MDE: **+1.0 pp** — met

Conversion improved statistically at the one-sided 5% level, but the point estimate is below the
pre-registered practical effect.

## 3. Guardrail — Was revenue per visitor preserved?
- Revenue per visitor: control **₦1,791.09** vs treatment **₦2,047.14** per user
- Observed difference: **+₦256.05** (+14.30%)
- Bootstrap 95% CI (20,000 resamples, seed 2025): **[+₦140.83, +₦369.93]**
- Non-inferiority margin: **−₦35.82** (2% of control RPV)
- **Conclusion: NON-INFERIORITY MET**

Average order value moved from **₦15,344.91** to **₦15,521.70**, while payment failure moved from
**1.64%** to **1.74%**
(+0.10 pp, p = 0.794).
Checkout error moved from **1.02%** to
**1.09%** (+0.07 pp,
p = 0.536). The guardrails remain consistent with the conversion gain.

**Stable-window robustness (days 8+):** RPV moved from **₦1,807.88** to
**₦2,008.38** (**+11.09%**), with a bootstrap 95% CI of
**[+₦70.24, +₦333.75]** versus a floor of
**−₦36.16**. Non-inferiority is **MET**.

## 4. Power & precision
- Observed baseline conversion: **11.67%**; pre-registered MDE: **+1.0 pp**
- Required sample: **~16,778 users/arm** (80% power, α = 0.05)
- Actual sample: **18,000 control / 18,000 treatment**
- Achieved power at the 1 pp MDE: **82.7%**
- Detectable lift at 80% power with the observed sample: **~8.3% relative**

## 5. Segments
Benjamini-Hochberg adjusted segment results (full sample):

| Dimension | Segment | Control | Treatment | Lift | BH p |
|---|---|---:|---:|---:|---:|
| device | desktop | 12.26% | 12.68% | +0.42 pp | 0.436 |
| device | mobile | 11.25% | 13.55% | +2.30 pp | 0.000 |
| channel | direct | 11.60% | 13.45% | +1.85 pp | 0.028 |
| channel | organic | 11.93% | 13.09% | +1.16 pp | 0.061 |
| channel | paid | 11.50% | 13.15% | +1.65 pp | 0.005 |
| region | Abuja | 11.17% | 13.01% | +1.84 pp | 0.024 |
| region | Lagos | 12.39% | 13.82% | +1.43 pp | 0.024 |
| region | Other | 10.96% | 12.47% | +1.51 pp | 0.035 |
| region | Port Harcourt | 11.78% | 13.06% | +1.28 pp | 0.170 |
| new_user | 0 | 11.26% | 12.92% | +1.66 pp | 0.011 |
| new_user | 1 | 11.90% | 13.34% | +1.43 pp | 0.005 |

Mobile is the strongest positive signal and clears the BH-adjusted threshold. Desktop also moves in a
positive direction in this run. These are exploratory signals: the primary decision remains governed by
the full-sample conversion test and the RPV guardrail. No segment shows a significant negative effect
after adjustment.

## 6. Data integrity & threats
- Duplicate user IDs: **0**; missing user IDs: **0**
- Negative revenue rows: **0**; failed payments marked converted: **0**
- Sample ratio mismatch: χ² = **0.000**, p = **1.000** → **pass**
- Peeking: daily trend is monitored for transparency; the decision uses the full pre-planned sample.
- Multiple testing: segment p-values are BH-adjusted and treated as diagnostic.

## 7. Time & novelty
- Early window (days 1-7) lift: **+1.94 pp**
- Stable window (day 8+) lift: **+1.38 pp**
- The early and stable windows both show positive lift, supporting a durable improvement rather than a novelty-only effect.

## 8. Final decision
1. **Did conversion improve?** **Yes** — one-sided p = 0.000, and the +1 pp practical threshold was met.
2. **Was revenue per visitor preserved?** **Yes** — bootstrap CI clears the non-inferiority floor.
3. **Which segments benefited most?** Mobile shows the largest positive lift; segment evidence is diagnostic only.
4. **Should the business implement the new checkout?** **Yes** — SHIP.

> **Caveat:** This is a deterministic simulated dataset built to demonstrate experiment design and decision
> discipline. The result should not be read as evidence about a real checkout redesign.
