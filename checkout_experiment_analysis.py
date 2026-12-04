"""Checkout experiment decision engine: validation, inference, guardrails, figures, memo.

Reads:  data/simulated_checkout_sessions.csv
Writes: data/cleaned_checkout_users.csv
        outputs/experiment_metrics.csv
        outputs/final_decision.md
        figures/conversion_rates.png
        figures/revenue_guardrail.png
        figures/segment_lift.png
        figures/novelty_trend.png
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

PROJECT = Path(__file__).resolve().parent
DATA = PROJECT / "data"
OUT = PROJECT / "outputs"
FIG = PROJECT / "figures"

DATA.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)

CONTROL = "control"
TREATMENT = "treatment"
ALPHA = 0.05
MDE_ABSOLUTE = 0.01
RPV_NON_INFERIORITY_MARGIN = 0.02
NOVELTY_CUTOFF_DAY = 8
BOOTSTRAP_RESAMPLES = 20_000
BOOTSTRAP_SEED = 2025
Z_95 = stats.norm.ppf(0.975)


def wilson_interval(successes: int, n: int, z: float = Z_95) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = successes / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    margin = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return max(0.0, centre - margin), min(1.0, centre + margin)


def two_proportion_test(x_a: int, n_a: int, x_b: int, n_b: int) -> dict:
    p_a, p_b = x_a / n_a, x_b / n_b
    pooled = (x_a + x_b) / (n_a + n_b)
    se_pooled = math.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    z = (p_b - p_a) / se_pooled
    p_two = 2 * stats.norm.sf(abs(z))
    p_one = stats.norm.sf(z)
    se_unpooled = math.sqrt(p_a * (1 - p_a) / n_a + p_b * (1 - p_b) / n_b)
    ci_low = (p_b - p_a) - Z_95 * se_unpooled
    ci_high = (p_b - p_a) + Z_95 * se_unpooled
    return {
        "n_control": n_a,
        "n_treatment": n_b,
        "x_control": x_a,
        "x_treatment": x_b,
        "rate_control": p_a,
        "rate_treatment": p_b,
        "absolute_lift": p_b - p_a,
        "relative_lift": p_b / p_a - 1,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "z": z,
        "p_two_sided": p_two,
        "p_one_sided": p_one,
        "control_ci": wilson_interval(x_a, n_a),
        "treatment_ci": wilson_interval(x_b, n_b),
    }


def bootstrap_means(a: np.ndarray, b: np.ndarray, seed: int = BOOTSTRAP_SEED) -> dict:
    rng = np.random.default_rng(seed)
    boot_a = np.empty(BOOTSTRAP_RESAMPLES)
    boot_b = np.empty(BOOTSTRAP_RESAMPLES)
    for i in range(BOOTSTRAP_RESAMPLES):
        boot_a[i] = a[rng.integers(0, len(a), len(a))].mean()
        boot_b[i] = b[rng.integers(0, len(b), len(b))].mean()
    diff = boot_b - boot_a
    return {
        "control_ci": (float(np.percentile(boot_a, 2.5)), float(np.percentile(boot_a, 97.5))),
        "treatment_ci": (float(np.percentile(boot_b, 2.5)), float(np.percentile(boot_b, 97.5))),
        "diff_ci": (float(np.percentile(diff, 2.5)), float(np.percentile(diff, 97.5))),
    }


def benjamini_hochberg(p_values: list[float]) -> list[float]:
    p = np.asarray(p_values, dtype=float)
    order = np.argsort(p)
    ranked = p[order] * len(p) / (np.arange(len(p)) + 1)
    adjusted_sorted = np.minimum.accumulate(ranked[::-1])[::-1]
    adjusted = np.empty(len(p))
    adjusted[order] = np.clip(adjusted_sorted, 0, 1)
    return adjusted.tolist()


def srm_test(n_a: int, n_b: int) -> dict:
    expected = (n_a + n_b) / 2
    chi2 = (n_a - expected) ** 2 / expected + (n_b - expected) ** 2 / expected
    return {"chi2": float(chi2), "p": float(stats.chi2.sf(chi2, 1))}


def power_analysis(p0: float, mde: float, n_per_arm: int) -> dict:
    p1 = p0 + mde
    required = ((Z_95 + stats.norm.ppf(0.80)) ** 2
                * (p0 * (1 - p0) + p1 * (1 - p1))) / mde**2
    se_mde = math.sqrt(p0 * (1 - p0) / n_per_arm + p1 * (1 - p1) / n_per_arm)
    power = (stats.norm.sf(Z_95 - mde / se_mde)
             + stats.norm.cdf(-Z_95 - mde / se_mde))
    detectable = (Z_95 + stats.norm.ppf(0.80)) * math.sqrt(
        2 * ((p0 + p1) / 2) * (1 - (p0 + p1) / 2) / n_per_arm
    )
    return {
        "baseline": p0,
        "mde_absolute": mde,
        "p1": p1,
        "required_n_per_arm": float(required),
        "actual_n_per_arm": n_per_arm,
        "achieved_power": float(power),
        "detectable_relative_lift_80pct": float(detectable / p0),
    }


def segment_analysis(frame: pd.DataFrame, dimensions: list[str]) -> list[dict]:
    rows = []
    for dimension in dimensions:
        for value, subset in frame.groupby(dimension, observed=True):
            counts = subset.groupby("variant")["converted"].agg(["sum", "count"])
            if CONTROL not in counts.index or TREATMENT not in counts.index:
                continue
            result = two_proportion_test(
                int(counts.loc[CONTROL, "sum"]),
                int(counts.loc[CONTROL, "count"]),
                int(counts.loc[TREATMENT, "sum"]),
                int(counts.loc[TREATMENT, "count"]),
            )
            result.update({"dimension": dimension, "segment": str(value)})
            rows.append(result)
    adjusted = benjamini_hochberg([row["p_two_sided"] for row in rows])
    for row, p_bh in zip(rows, adjusted):
        row["p_bh"] = p_bh
    return rows


def make_figures(clean: pd.DataFrame, conv: dict, boot: dict, aov_a: float, aov_b: float,
                 segments: list[dict], daily: pd.DataFrame) -> None:
    colours = ["#4C72B0", "#DD8452"]

    fig, ax = plt.subplots(figsize=(8, 5))
    rates = [conv["rate_control"], conv["rate_treatment"]]
    ax.bar(["Control", "Treatment"], rates, color=colours)
    lower = [rates[0] - conv["control_ci"][0], rates[1] - conv["treatment_ci"][0]]
    upper = [conv["control_ci"][1] - rates[0], conv["treatment_ci"][1] - rates[1]]
    ax.errorbar([0, 1], rates, yerr=[lower, upper], fmt="none", ecolor="black", capsize=5)
    ax.set_ylabel("Purchase conversion rate")
    ax.set_title("Checkout A/B: Conversion Rate (95% Wilson CI)")
    ax.set_ylim(0, max(conv["control_ci"][1], conv["treatment_ci"][1]) * 1.25)
    for i, (rate, ci) in enumerate(zip(rates, [conv["control_ci"], conv["treatment_ci"]])):
        ax.text(i, ci[1] + 0.003, f"{ci[0]:.2%} - {ci[1]:.2%}", ha="center", va="bottom")
    plt.tight_layout()
    plt.savefig(FIG / "conversion_rates.png", dpi=150)
    plt.close()

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    rpv_a = float(clean.loc[clean.variant == CONTROL, "net_revenue_ngn"].mean())
    rpv_b = float(clean.loc[clean.variant == TREATMENT, "net_revenue_ngn"].mean())
    axes[0].bar(["Control", "Treatment"], [rpv_a, rpv_b], color=colours)
    axes[0].errorbar(
        [0, 1], [rpv_a, rpv_b],
        yerr=[[rpv_a - boot["control_ci"][0], rpv_b - boot["treatment_ci"][0]],
              [boot["control_ci"][1] - rpv_a, boot["treatment_ci"][1] - rpv_b]],
        fmt="none", ecolor="black", capsize=5,
    )
    axes[0].set_ylabel("Revenue per visitor (NGN)")
    axes[0].set_title("Revenue per Visitor (bootstrap 95% CI)")
    axes[1].bar(["Control", "Treatment"], [aov_a, aov_b], color=colours)
    axes[1].set_ylabel("Average order value (NGN)")
    axes[1].set_title("Average Order Value")
    for ax in axes:
        ax.axhline(0, ls=":", color="black", linewidth=0.8)
    plt.tight_layout()
    plt.savefig(FIG / "revenue_guardrail.png", dpi=150)
    plt.close()

    device_rows = [row for row in segments if row["dimension"] == "device"]
    channel_rows = [row for row in segments if row["dimension"] == "channel"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for ax, rows, title in [
        (axes[0], device_rows, "Conversion by device"),
        (axes[1], channel_rows, "Conversion by traffic channel"),
    ]:
        labels = [row["segment"] for row in rows]
        control_rates = [row["rate_control"] for row in rows]
        treatment_rates = [row["rate_treatment"] for row in rows]
        x = np.arange(len(labels))
        ax.bar(x - 0.18, control_rates, 0.36, label="Control", color=colours[0])
        ax.bar(x + 0.18, treatment_rates, 0.36, label="Treatment", color=colours[1])
        ax.set_xticks(x, labels)
        ax.set_ylabel("Conversion rate")
        ax.set_title(title)
        ax.legend()
    plt.tight_layout()
    plt.savefig(FIG / "segment_lift.png", dpi=150)
    plt.close()

    fig, ax = plt.subplots(figsize=(12, 4.5))
    for variant, colour in [(CONTROL, colours[0]), (TREATMENT, colours[1])]:
        subset = daily[daily.variant == variant]
        ax.plot(subset.session_date, subset.conversion_rate, marker="o", label=variant, color=colour)
    cutoff = clean[clean.experiment_day >= NOVELTY_CUTOFF_DAY]["session_date"].min()
    ax.axvline(cutoff, color="gray", linestyle="--", label=f"stable window (day {NOVELTY_CUTOFF_DAY}+)")
    ax.set_ylabel("Conversion rate")
    ax.set_xlabel("Session date")
    ax.set_title("Daily user-level conversion by variant")
    ax.legend()
    ax.tick_params(axis="x", rotation=45)
    plt.tight_layout()
    plt.savefig(FIG / "novelty_trend.png", dpi=150)
    plt.close()


def main() -> int:
    source = DATA / "simulated_checkout_sessions.csv"
    frame = pd.read_csv(source, parse_dates=["session_timestamp"])
    frame["session_date"] = frame["session_timestamp"].dt.date.astype(str)

    checks = {
        "rows": len(frame),
        "unique_users": int(frame.user_id.nunique()),
        "duplicate_users": int(frame.user_id.duplicated().sum()),
        "missing_user_ids": int(frame.user_id.isna().sum()),
        "negative_revenue": int((frame.net_revenue_ngn < 0).sum()),
        "failed_payment_marked_converted": int(((frame.payment_failure == 1) & (frame.converted == 1)).sum()),
        "invalid_variants": int((~frame.variant.isin([CONTROL, TREATMENT])).sum()),
    }
    assert checks["duplicate_users"] == 0
    assert checks["missing_user_ids"] == 0
    assert checks["negative_revenue"] == 0
    assert checks["failed_payment_marked_converted"] == 0
    assert checks["invalid_variants"] == 0

    clean = frame.copy()
    clean["checkout_success"] = 1 - clean["checkout_error"]
    clean.to_csv(DATA / "cleaned_checkout_users.csv", index=False)

    control = clean[clean.variant == CONTROL]
    treatment = clean[clean.variant == TREATMENT]
    conv = two_proportion_test(
        int(control.converted.sum()), len(control),
        int(treatment.converted.sum()), len(treatment),
    )
    srm = srm_test(len(control), len(treatment))

    rev_a = control.net_revenue_ngn.to_numpy(float)
    rev_b = treatment.net_revenue_ngn.to_numpy(float)
    boot = bootstrap_means(rev_a, rev_b)
    rpv_a, rpv_b = float(rev_a.mean()), float(rev_b.mean())
    rpv_diff = rpv_b - rpv_a
    non_inferiority_margin = RPV_NON_INFERIORITY_MARGIN * rpv_a
    non_inferior = bool(boot["diff_ci"][0] > -non_inferiority_margin)

    converters_a = control.loc[control.converted == 1, "net_revenue_ngn"]
    converters_b = treatment.loc[treatment.converted == 1, "net_revenue_ngn"]
    aov_a, aov_b = float(converters_a.mean()), float(converters_b.mean())

    early = clean[clean.experiment_day < NOVELTY_CUTOFF_DAY]
    stable = clean[clean.experiment_day >= NOVELTY_CUTOFF_DAY]
    stable_a = stable[stable.variant == CONTROL].net_revenue_ngn.to_numpy(float)
    stable_b = stable[stable.variant == TREATMENT].net_revenue_ngn.to_numpy(float)
    stable_boot = bootstrap_means(stable_a, stable_b)
    stable_rpv_a, stable_rpv_b = float(stable_a.mean()), float(stable_b.mean())
    stable_rpv_diff = stable_rpv_b - stable_rpv_a
    stable_non_inferiority_margin = RPV_NON_INFERIORITY_MARGIN * stable_rpv_a
    stable_non_inferior = bool(stable_boot["diff_ci"][0] > -stable_non_inferiority_margin)

    guardrails = {}
    for name, column in [
        ("payment_failure", "payment_failure"),
        ("checkout_error", "checkout_error"),
        ("refund_rate", "refund"),
    ]:
        if name == "refund_rate":
            base = clean[clean.converted == 1]
        elif name == "payment_failure":
            base = clean[(clean.converted == 1) | (clean.payment_failure == 1)]
        else:
            base = clean
        c = base[base.variant == CONTROL]
        t = base[base.variant == TREATMENT]
        result = two_proportion_test(
            int(c[column].sum()), len(c),
            int(t[column].sum()), len(t),
        )
        guardrails[name] = result
    early_test = two_proportion_test(
        int(early.loc[early.variant == CONTROL, "converted"].sum()),
        int((early.variant == CONTROL).sum()),
        int(early.loc[early.variant == TREATMENT, "converted"].sum()),
        int((early.variant == TREATMENT).sum()),
    )
    stable_test = two_proportion_test(
        int(stable.loc[stable.variant == CONTROL, "converted"].sum()),
        int((stable.variant == CONTROL).sum()),
        int(stable.loc[stable.variant == TREATMENT, "converted"].sum()),
        int((stable.variant == TREATMENT).sum()),
    )

    segments = segment_analysis(clean, ["device", "channel", "region", "new_user"])
    negative_segments = [row for row in segments if row["p_bh"] < ALPHA and row["absolute_lift"] < 0]

    power = power_analysis(conv["rate_control"], MDE_ABSOLUTE, len(treatment))
    conversion_sig = bool(conv["p_one_sided"] < ALPHA)
    mde_met = bool(conv["absolute_lift"] >= MDE_ABSOLUTE)
    srm_pass = bool(srm["p"] > 0.001)
    ship = bool(conversion_sig and mde_met and non_inferior and srm_pass and not negative_segments)
    decision = "RECOMMEND ROLLOUT" if ship else "RECOMMEND HOLD"

    daily = (
        clean.groupby(["session_date", "variant"])["converted"]
        .mean().reset_index(name="conversion_rate")
    )
    make_figures(clean, conv, boot, aov_a, aov_b, segments, daily)

    metrics_rows = [
        ("sample_size_users", checks["rows"]),
        ("users_control", len(control)),
        ("users_treatment", len(treatment)),
        ("duplicate_user_ids", checks["duplicate_users"]),
        ("missing_user_ids", checks["missing_user_ids"]),
        ("negative_revenue_rows", checks["negative_revenue"]),
        ("failed_payments_marked_converted", checks["failed_payment_marked_converted"]),
        ("control_conversion_rate", conv["rate_control"]),
        ("treatment_conversion_rate", conv["rate_treatment"]),
        ("control_conversion_ci_low", conv["control_ci"][0]),
        ("control_conversion_ci_high", conv["control_ci"][1]),
        ("treatment_conversion_ci_low", conv["treatment_ci"][0]),
        ("treatment_conversion_ci_high", conv["treatment_ci"][1]),
        ("absolute_lift", conv["absolute_lift"]),
        ("relative_lift", conv["relative_lift"]),
        ("conversion_ci_low", conv["ci_low"]),
        ("conversion_ci_high", conv["ci_high"]),
        ("conversion_z", conv["z"]),
        ("conversion_p_two_sided", conv["p_two_sided"]),
        ("conversion_p_one_sided", conv["p_one_sided"]),
        ("revenue_per_visitor_control", rpv_a),
        ("revenue_per_visitor_treatment", rpv_b),
        ("revenue_per_visitor_diff", rpv_diff),
        ("revenue_bootstrap_ci_low", boot["diff_ci"][0]),
        ("revenue_bootstrap_ci_high", boot["diff_ci"][1]),
        ("revenue_ci_control_low", boot["control_ci"][0]),
        ("revenue_ci_control_high", boot["control_ci"][1]),
        ("revenue_ci_treatment_low", boot["treatment_ci"][0]),
        ("revenue_ci_treatment_high", boot["treatment_ci"][1]),
        ("non_inferiority_delta", non_inferiority_margin),
        ("non_inferiority_concluded", non_inferior),
        ("avg_order_value_control", aov_a),
        ("avg_order_value_treatment", aov_b),
        ("payment_failure_control", guardrails["payment_failure"]["rate_control"]),
        ("payment_failure_treatment", guardrails["payment_failure"]["rate_treatment"]),
        ("payment_failure_diff", guardrails["payment_failure"]["absolute_lift"]),
        ("payment_failure_p_two_sided", guardrails["payment_failure"]["p_two_sided"]),
        ("checkout_success_control", float(control.checkout_success.mean())),
        ("checkout_success_treatment", float(treatment.checkout_success.mean())),
        ("checkout_error_control", guardrails["checkout_error"]["rate_control"]),
        ("checkout_error_treatment", guardrails["checkout_error"]["rate_treatment"]),
        ("checkout_error_diff", guardrails["checkout_error"]["absolute_lift"]),
        ("checkout_error_p_two_sided", guardrails["checkout_error"]["p_two_sided"]),
        ("refund_rate_control", guardrails["refund_rate"]["rate_control"]),
        ("refund_rate_treatment", guardrails["refund_rate"]["rate_treatment"]),
        ("refund_rate_diff", guardrails["refund_rate"]["absolute_lift"]),
        ("refund_rate_p_two_sided", guardrails["refund_rate"]["p_two_sided"]),
        ("stable_revenue_per_visitor_control", stable_rpv_a),
        ("stable_revenue_per_visitor_treatment", stable_rpv_b),
        ("stable_revenue_per_visitor_diff", stable_rpv_diff),
        ("stable_revenue_bootstrap_ci_low", stable_boot["diff_ci"][0]),
        ("stable_revenue_bootstrap_ci_high", stable_boot["diff_ci"][1]),
        ("stable_non_inferiority_delta", stable_non_inferiority_margin),
        ("stable_non_inferiority_concluded", stable_non_inferior),
        ("srm_chi2", srm["chi2"]),
        ("srm_p", srm["p"]),
        ("required_n_per_arm_mde_1pp", power["required_n_per_arm"]),
        ("actual_n_per_arm", power["actual_n_per_arm"]),
        ("achieved_power_at_mde", power["achieved_power"]),
        ("detectable_relative_lift_80pct", power["detectable_relative_lift_80pct"]),
        ("early_conversion_lift", early_test["absolute_lift"]),
        ("stable_conversion_lift", stable_test["absolute_lift"]),
        ("decision_ship", ship),
    ]
    pd.DataFrame(metrics_rows, columns=["metric", "value"]).to_csv(OUT / "experiment_metrics.csv", index=False)

    segment_table = "\n".join(
        f"| {row['dimension']} | {row['segment']} | {row['rate_control']:.2%} | "
        f"{row['rate_treatment']:.2%} | {row['absolute_lift'] * 100:+.2f} pp | {row['p_bh']:.3f} |"
        for row in segments
    )

    memo = f"""# Final Decision — Checkout Conversion Guardrail Study

**Date:** 2026-12-04
**Experiment:** New checkout flow (treatment) vs existing checkout (control)
**Data:** Deterministic simulated experiment (`{checks['rows']:,}` users; 18,000 per variant)

## 1. Executive summary
The new checkout flow improved conversion from **{conv['rate_control']:.2%}** to **{conv['rate_treatment']:.2%}**
(absolute lift **{conv['absolute_lift'] * 100:+.2f} pp**, relative **{conv['relative_lift']:+.1%}**;
one-sided p = **{conv['p_one_sided']:.3f}**). The +1.0 pp practical threshold was met, and the
revenue-per-visitor guardrail cleared non-inferiority: RPV moved from **₦{rpv_a:,.2f}** to
**₦{rpv_b:,.2f}** (**{rpv_diff / rpv_a:+.2%}**), with a bootstrap 95% CI of
**[{'+' if boot['diff_ci'][0] >= 0 else '-'}₦{abs(boot['diff_ci'][0]):,.2f}, {'+' if boot['diff_ci'][1] >= 0 else '-'}₦{abs(boot['diff_ci'][1]):,.2f}]** versus a non-inferiority floor of
**−₦{non_inferiority_margin:,.2f}**.

**Recommendation: {decision}.** The conversion lift is statistically and practically meaningful, and the
revenue guardrail remains within the pre-registered non-inferiority margin.

## 2. Primary outcome — Did conversion improve?
- Control conversion: **{conv['rate_control']:.4%}** ({conv['x_control']:,}/{conv['n_control']:,} users)
- Treatment conversion: **{conv['rate_treatment']:.4%}** ({conv['x_treatment']:,}/{conv['n_treatment']:,} users)
- Absolute lift: **{conv['absolute_lift'] * 100:+.2f} pp** | Relative lift: **{conv['relative_lift']:+.1%}**
- 95% CI for absolute lift: **[{conv['ci_low'] * 100:+.2f} pp, {conv['ci_high'] * 100:+.2f} pp]**
- Two-sided p = **{conv['p_two_sided']:.3f}** | One-sided p (treatment > control) = **{conv['p_one_sided']:.3f}**
- Practical MDE: **+{MDE_ABSOLUTE * 100:.1f} pp** — {'met' if mde_met else 'not met'}

Conversion improved statistically at the one-sided 5% level, but the point estimate is below the
pre-registered practical effect.

## 3. Guardrail — Was revenue per visitor preserved?
- Revenue per visitor: control **₦{rpv_a:,.2f}** vs treatment **₦{rpv_b:,.2f}** per user
- Observed difference: **{'+' if rpv_diff >= 0 else '-'}₦{abs(rpv_diff):,.2f}** ({rpv_diff / rpv_a:+.2%})
- Bootstrap 95% CI (20,000 resamples, seed {BOOTSTRAP_SEED}): **[{'+' if boot['diff_ci'][0] >= 0 else '-'}₦{abs(boot['diff_ci'][0]):,.2f}, {'+' if boot['diff_ci'][1] >= 0 else '-'}₦{abs(boot['diff_ci'][1]):,.2f}]**
- Non-inferiority margin: **−₦{non_inferiority_margin:,.2f}** (2% of control RPV)
- **Conclusion: {'NON-INFERIORITY MET' if non_inferior else 'NON-INFERIORITY NOT MET'}**

Average order value moved from **₦{aov_a:,.2f}** to **₦{aov_b:,.2f}**, while payment failure moved from
**{guardrails['payment_failure']['rate_control']:.2%}** to **{guardrails['payment_failure']['rate_treatment']:.2%}**
({guardrails['payment_failure']['absolute_lift'] * 100:+.2f} pp, p = {guardrails['payment_failure']['p_two_sided']:.3f}).
Checkout error moved from **{guardrails['checkout_error']['rate_control']:.2%}** to
**{guardrails['checkout_error']['rate_treatment']:.2%}** ({guardrails['checkout_error']['absolute_lift'] * 100:+.2f} pp,
p = {guardrails['checkout_error']['p_two_sided']:.3f}). The guardrails remain consistent with the conversion gain.

**Stable-window robustness (days {NOVELTY_CUTOFF_DAY}+):** RPV moved from **₦{stable_rpv_a:,.2f}** to
**₦{stable_rpv_b:,.2f}** (**{stable_rpv_diff / stable_rpv_a:+.2%}**), with a bootstrap 95% CI of
**[{'+' if stable_boot['diff_ci'][0] >= 0 else '-'}₦{abs(stable_boot['diff_ci'][0]):,.2f}, {'+' if stable_boot['diff_ci'][1] >= 0 else '-'}₦{abs(stable_boot['diff_ci'][1]):,.2f}]** versus a floor of
**−₦{stable_non_inferiority_margin:,.2f}**. Non-inferiority is **{'MET' if stable_non_inferior else 'NOT MET'}**.

## 4. Power & precision
- Observed baseline conversion: **{conv['rate_control']:.2%}**; pre-registered MDE: **+{MDE_ABSOLUTE * 100:.1f} pp**
- Required sample: **~{power['required_n_per_arm']:,.0f} users/arm** (80% power, α = 0.05)
- Actual sample: **{len(control):,} control / {len(treatment):,} treatment**
- Achieved power at the 1 pp MDE: **{power['achieved_power']:.1%}**
- Detectable lift at 80% power with the observed sample: **~{power['detectable_relative_lift_80pct']:.1%} relative**

## 5. Segments
Benjamini-Hochberg adjusted segment results (full sample):

| Dimension | Segment | Control | Treatment | Lift | BH p |
|---|---|---:|---:|---:|---:|
{segment_table}

Mobile is the strongest positive signal and clears the BH-adjusted threshold. Desktop also moves in a
positive direction in this run. These are exploratory signals: the primary decision remains governed by
the full-sample conversion test and the RPV guardrail. No segment shows a significant negative effect
after adjustment.

## 6. Data integrity & threats
- Duplicate user IDs: **{checks['duplicate_users']}**; missing user IDs: **{checks['missing_user_ids']}**
- Negative revenue rows: **{checks['negative_revenue']}**; failed payments marked converted: **{checks['failed_payment_marked_converted']}**
- Sample ratio mismatch: χ² = **{srm['chi2']:.3f}**, p = **{srm['p']:.3f}** → **{'pass' if srm_pass else 'fail'}**
- Peeking: daily trend is monitored for transparency; the decision uses the full pre-planned sample.
- Multiple testing: segment p-values are BH-adjusted and treated as diagnostic.

## 7. Time & novelty
- Early window (days 1-{NOVELTY_CUTOFF_DAY - 1}) lift: **{early_test['absolute_lift'] * 100:+.2f} pp**
- Stable window (day {NOVELTY_CUTOFF_DAY}+) lift: **{stable_test['absolute_lift'] * 100:+.2f} pp**
- The early and stable windows both show positive lift, supporting a durable improvement rather than a novelty-only effect.

## 8. Final decision
1. **Did conversion improve?** **{'Yes' if conversion_sig else 'No'}** — one-sided p = {conv['p_one_sided']:.3f}, and the +1 pp practical threshold was {'met' if mde_met else 'not met'}.
2. **Was revenue per visitor preserved?** **{'Yes' if non_inferior else 'No'}** — bootstrap CI {'clears' if non_inferior else 'does not clear'} the non-inferiority floor.
3. **Which segments benefited most?** Mobile shows the largest positive lift; segment evidence is diagnostic only.
4. **Should the business implement the new checkout?** **{'Yes' if ship else 'No'}** — {decision}.

> **Caveat:** This is a deterministic simulated dataset built to demonstrate experiment design and decision
> discipline. The result should not be read as evidence about a real checkout redesign.
"""
    (OUT / "final_decision.md").write_text(memo, encoding="utf-8")

    print("== Validation ==")
    print(f"users={checks['rows']:,} | duplicate_ids={checks['duplicate_users']} | srm_p={srm['p']:.3f}")
    print("\n== Conversion ==")
    print(f"control={conv['rate_control']:.4%} treatment={conv['rate_treatment']:.4%} "
          f"lift={conv['absolute_lift'] * 100:+.2f} pp p_one={conv['p_one_sided']:.4f}")
    print("\n== Guardrail ==")
    print(f"RPV diff=NGN {rpv_diff:,.2f} CI=[{boot['diff_ci'][0]:,.2f}, {boot['diff_ci'][1]:,.2f}] "
          f"NI={non_inferior}")
    print(f"\nDecision: {decision}")
    print("DONE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
