"""Analyse the checkout A/B experiment and write report artifacts."""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "checkout_ab_test.csv"
REPORTS_DIR = ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

ALPHA = 0.05
Z_ALPHA = stats.norm.ppf(1 - ALPHA / 2)
RPV_NON_INFERIORITY_MARGIN = 0.02
NOVELTY_CUTOFF_DAY = 8
MDE = 0.01
BASELINE = 0.12
CONTROL = "control"
TREATMENT = "treatment"


def two_proportion_test(successes_a: int, n_a: int, successes_b: int, n_b: int) -> dict:
    p_a = successes_a / n_a
    p_b = successes_b / n_b
    pooled = (successes_a + successes_b) / (n_a + n_b)
    se_pooled = math.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    z = (p_b - p_a) / se_pooled if se_pooled else 0.0
    p_value = 2 * stats.norm.sf(abs(z))
    se_unpooled = math.sqrt(p_a * (1 - p_a) / n_a + p_b * (1 - p_b) / n_b)
    ci = (p_b - p_a - Z_ALPHA * se_unpooled, p_b - p_a + Z_ALPHA * se_unpooled)
    relative = (p_b - p_a) / p_a if p_a else float("nan")
    return {
        "control_rate": p_a,
        "treatment_rate": p_b,
        "absolute_lift": p_b - p_a,
        "relative_lift": relative,
        "z_statistic": z,
        "p_value": p_value,
        "ci_low": ci[0],
        "ci_high": ci[1],
        "n_control": n_a,
        "n_treatment": n_b,
    }


def mean_difference_ci(a: pd.Series, b: pd.Series) -> dict:
    mean_a, mean_b = a.mean(), b.mean()
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    diff = mean_b - mean_a
    return {
        "control_mean": float(mean_a),
        "treatment_mean": float(mean_b),
        "difference": float(diff),
        "relative_diff": float(diff / mean_a) if mean_a else float("nan"),
        "ci_low": float(diff - Z_ALPHA * se),
        "ci_high": float(diff + Z_ALPHA * se),
        "p_value": float(2 * stats.norm.sf(abs(diff / se))) if se else 1.0,
    }


def srm_test(frame: pd.DataFrame) -> dict:
    counts = frame["variant"].value_counts()
    n_a, n_b = int(counts.get(CONTROL, 0)), int(counts.get(TREATMENT, 0))
    chi2, p_value = stats.chisquare([n_a, n_b], f_exp=[(n_a + n_b) / 2] * 2)
    return {
        "n_control": n_a,
        "n_treatment": n_b,
        "share_control": n_a / (n_a + n_b),
        "chi_square": float(chi2),
        "p_value": float(p_value),
        "pass": bool(p_value > 0.001),
    }


def conversion_by_group(frame: pd.DataFrame, columns: list[str]) -> list[dict]:
    rows = []
    for column in columns:
        for value, subset in frame.groupby(column, observed=True):
            counts = subset.groupby("variant")["converted"].agg(["sum", "count"])
            if CONTROL not in counts.index or TREATMENT not in counts.index:
                continue
            result = two_proportion_test(
                int(counts.loc[CONTROL, "sum"]),
                int(counts.loc[CONTROL, "count"]),
                int(counts.loc[TREATMENT, "sum"]),
                int(counts.loc[TREATMENT, "count"]),
            )
            result.update({"segment_type": column, "segment_value": str(value)})
            rows.append(result)
    return rows


def benjamini_hochberg(p_values: list[float]) -> list[float]:
    p = np.asarray(p_values, dtype=float)
    m = len(p)
    if m == 0:
        return []
    order = np.argsort(p)
    ranked = p[order] * m / (np.arange(m) + 1)
    adjusted_sorted = np.minimum.accumulate(ranked[::-1])[::-1]
    adjusted = np.empty(m, dtype=float)
    adjusted[order] = np.clip(adjusted_sorted, 0, 1)
    return adjusted.tolist()


def required_sample_size(p0: float, mde: float, alpha: float = 0.05, power: float = 0.80) -> int:
    z_alpha = stats.norm.ppf(1 - alpha / 2)
    z_beta = stats.norm.ppf(power)
    p1 = p0 + mde
    pooled = p0 * (1 - p0) + p1 * (1 - p1)
    return math.ceil((z_alpha + z_beta) ** 2 * pooled / mde**2)


def format_pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def format_currency(value: float) -> str:
    return f"₦{value:,.2f}"


def make_figures(frame: pd.DataFrame, full: dict, stable: dict) -> None:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    daily = (
        frame.groupby(["session_date", "variant"])
        .agg(conversion_rate=("converted", "mean"), rpv=("net_revenue_ngn", "mean"))
        .reset_index()
    )
    fig, ax = plt.subplots(figsize=(10, 5))
    for variant, color in [(CONTROL, "#3b82f6"), (TREATMENT, "#f97316")]:
        subset = daily[daily.variant == variant]
        ax.plot(subset.session_date, subset.conversion_rate, label=variant, color=color, linewidth=2)
    ax.axvline(frame[frame.experiment_day >= NOVELTY_CUTOFF_DAY].session_date.min(), color="gray", linestyle="--", label="stable window")
    ax.set_title("Daily conversion rate by variant")
    ax.set_ylabel("Conversion rate")
    ax.legend()
    ax.tick_params(axis="x", rotation=45)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "daily_conversion.png", dpi=150)
    plt.close(fig)

    segments = pd.DataFrame(full["segments"])
    segments = segments[segments.segment_type == "device"].copy()
    fig, ax = plt.subplots(figsize=(8, 4))
    values = segments.absolute_lift * 100
    ax.barh(segments.segment_value, values, color="#2563eb")
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_xlabel("Conversion lift (percentage points)")
    ax.set_title("Conversion lift by device (full sample)")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "segment_device_lift.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4))
    labels = ["Full sample", "Stable window"]
    controls = [full["primary"]["control_rate"], stable["primary"]["control_rate"]]
    treatments = [full["primary"]["treatment_rate"], stable["primary"]["treatment_rate"]]
    x = np.arange(len(labels))
    ax.bar(x - 0.18, controls, 0.36, label=CONTROL, color="#3b82f6")
    ax.bar(x + 0.18, treatments, 0.36, label=TREATMENT, color="#f97316")
    ax.set_xticks(x, labels)
    ax.set_ylabel("Conversion rate")
    ax.set_ylim(0, max(controls + treatments) * 1.15)
    ax.legend()
    ax.set_title("Conversion by analysis window")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "window_comparison.png", dpi=150)
    plt.close(fig)


def analyse_window(frame: pd.DataFrame, label: str) -> dict:
    totals = frame.groupby("variant").agg(
        visitors=("user_id", "size"),
        conversions=("converted", "sum"),
        rpv=("net_revenue_ngn", "mean"),
        payment_failure_rate=("payment_failure", "mean"),
        checkout_error_rate=("checkout_error", "mean"),
    )

    primary = two_proportion_test(
        int(totals.loc[CONTROL, "conversions"]),
        int(totals.loc[CONTROL, "visitors"]),
        int(totals.loc[TREATMENT, "conversions"]),
        int(totals.loc[TREATMENT, "visitors"]),
    )
    rpv = mean_difference_ci(
        frame.loc[frame.variant == CONTROL, "net_revenue_ngn"],
        frame.loc[frame.variant == TREATMENT, "net_revenue_ngn"],
    )
    aov_control = frame[(frame.variant == CONTROL) & (frame.converted == 1)]["net_revenue_ngn"]
    aov_treatment = frame[(frame.variant == TREATMENT) & (frame.converted == 1)]["net_revenue_ngn"]
    aov = mean_difference_ci(aov_control, aov_treatment)
    payment_failure = mean_difference_ci(
        frame.loc[frame.variant == CONTROL, "payment_failure"].astype(float),
        frame.loc[frame.variant == TREATMENT, "payment_failure"].astype(float),
    )
    checkout_error = mean_difference_ci(
        frame.loc[frame.variant == CONTROL, "checkout_error"].astype(float),
        frame.loc[frame.variant == TREATMENT, "checkout_error"].astype(float),
    )
    refund = mean_difference_ci(
        frame.loc[(frame.variant == CONTROL) & (frame.converted == 1), "refund"].astype(float),
        frame.loc[(frame.variant == TREATMENT) & (frame.converted == 1), "refund"].astype(float),
    )

    segments = conversion_by_group(frame, ["device", "channel", "region", "new_user"])
    adjusted_p = benjamini_hochberg([row["p_value"] for row in segments])
    for row, adjusted in zip(segments, adjusted_p):
        row["p_value_bh"] = adjusted

    return {
        "label": label,
        "totals": totals,
        "primary": primary,
        "rpv": rpv,
        "aov": aov,
        "payment_failure": payment_failure,
        "checkout_error": checkout_error,
        "refund": refund,
        "segments": segments,
    }


def main() -> int:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    frame = pd.read_csv(DATA_PATH, parse_dates=["session_timestamp"])

    quality = {
        "rows": int(len(frame)),
        "unique_users": int(frame.user_id.nunique()),
        "duplicate_user_ids": int(frame.user_id.duplicated().sum()),
        "missing_user_ids": int(frame.user_id.isna().sum()),
        "negative_revenue_rows": int((frame.net_revenue_ngn < 0).sum()),
        "payment_failed_conversions": int(((frame.payment_failure == 1) & (frame.converted == 1)).sum()),
    }
    quality["pass"] = all(
        [
            quality["duplicate_user_ids"] == 0,
            quality["missing_user_ids"] == 0,
            quality["negative_revenue_rows"] == 0,
            quality["payment_failed_conversions"] == 0,
        ]
    )

    srm = srm_test(frame)
    full = analyse_window(frame, "Full experiment")
    stable_frame = frame[frame.experiment_day >= NOVELTY_CUTOFF_DAY].copy()
    stable = analyse_window(stable_frame, f"Stable window (day {NOVELTY_CUTOFF_DAY}+)")

    novelty = {
        "early_lift": two_proportion_test(
            int(frame[(frame.variant == CONTROL) & (frame.experiment_day < NOVELTY_CUTOFF_DAY)].converted.sum()),
            int(frame[(frame.variant == CONTROL) & (frame.experiment_day < NOVELTY_CUTOFF_DAY)].shape[0]),
            int(frame[(frame.variant == TREATMENT) & (frame.experiment_day < NOVELTY_CUTOFF_DAY)].converted.sum()),
            int(frame[(frame.variant == TREATMENT) & (frame.experiment_day < NOVELTY_CUTOFF_DAY)].shape[0]),
        ),
        "stable_lift": stable["primary"],
    }

    significant_positive_segments = [
        row for row in stable["segments"] if row["p_value_bh"] < ALPHA and row["absolute_lift"] > 0
    ]
    significant_negative_segments = [
        row for row in stable["segments"] if row["p_value_bh"] < ALPHA and row["absolute_lift"] < 0
    ]

    primary_sig = bool(stable["primary"]["p_value"] < ALPHA)
    mde_met = bool(stable["primary"]["absolute_lift"] >= MDE)
    rpv_ci_low = float(stable["rpv"]["ci_low"])
    rpv_margin = float(-RPV_NON_INFERIORITY_MARGIN * stable["rpv"]["control_mean"])
    rpv_ok = bool(rpv_ci_low >= rpv_margin)
    if srm["pass"] and primary_sig and mde_met and rpv_ok and not significant_negative_segments:
        decision = "SHIP"
        rationale = "Stable conversion lift met the practical threshold and RPV did not show a material regression."
    elif not primary_sig:
        decision = "DO NOT SHIP"
        rationale = "Conversion lift was not statistically significant in the stable window."
    elif not rpv_ok:
        decision = "HOLD"
        rationale = "Conversion improved, but RPV may have regressed beyond the non-inferiority margin."
    else:
        decision = "HOLD"
        rationale = "Evidence did not satisfy all pre-registered decision criteria."

    required_n = required_sample_size(BASELINE, MDE)
    payload = {
        "design": {
            "alpha": ALPHA,
            "baseline_conversion": BASELINE,
            "mde_absolute": MDE,
            "planned_n_per_variant": 18000,
            "required_n_per_variant": required_n,
            "novelty_cutoff_day": NOVELTY_CUTOFF_DAY,
            "rpv_non_inferiority_margin": RPV_NON_INFERIORITY_MARGIN,
        },
        "quality": quality,
        "srm": srm,
        "full": {k: v for k, v in full.items() if k not in ("totals", "segments")},
        "full_totals": full["totals"].reset_index().to_dict(orient="records"),
        "stable": {k: v for k, v in stable.items() if k not in ("totals", "segments")},
        "stable_totals": stable["totals"].reset_index().to_dict(orient="records"),
        "novelty": novelty,
        "segments_full": full["segments"],
        "segments_stable": stable["segments"],
        "significant_positive_segments": significant_positive_segments,
        "significant_negative_segments": significant_negative_segments,
        "decision": decision,
        "rationale": rationale,
        "decision_inputs": {
            "stable_primary_significant": primary_sig,
            "stable_mde_met": mde_met,
            "stable_rpv_ci_low": float(rpv_ci_low),
            "rpv_non_inferiority_floor": float(rpv_margin),
            "rpv_ok": bool(rpv_ok),
        },
    }

    (REPORTS_DIR / "experiment_results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    make_figures(frame, full, stable)

    summary = [
        "# A/B Test Results",
        "",
        "Generated by `py -3 scripts/analyze_experiment.py`.",
        "",
        "## Decision inputs",
        "",
        f"- **Decision:** {decision}",
        f"- **Rationale:** {rationale}",
        f"- **Stable-window conversion lift:** {format_pct(stable['primary']['absolute_lift'])} "
        f"(95% CI {format_pct(stable['primary']['ci_low'])} to {format_pct(stable['primary']['ci_high'])}), "
        f"p = {stable['primary']['p_value']:.4f}",
        f"- **Full-sample conversion lift:** {format_pct(full['primary']['absolute_lift'])}, "
        f"p = {full['primary']['p_value']:.4f}",
        f"- **Stable-window RPV:** {format_currency(stable['rpv']['control_mean'])} control vs "
        f"{format_currency(stable['rpv']['treatment_mean'])} treatment "
        f"({stable['rpv']['relative_diff'] * 100:+.2f}%, 95% CI "
        f"{format_currency(stable['rpv']['ci_low'])} to {format_currency(stable['rpv']['ci_high'])})",
        f"- **SRM p-value:** {srm['p_value']:.4f} ({'pass' if srm['pass'] else 'fail'})",
        f"- **Data quality:** {'pass' if quality['pass'] else 'fail'}",
        "",
        "## Figures",
        "",
        "![Daily conversion](figures/daily_conversion.png)",
        "",
        "![Segment lift by device](figures/segment_device_lift.png)",
        "",
        "![Window comparison](figures/window_comparison.png)",
        "",
        "## Segment diagnostics (stable window, BH-adjusted)",
        "",
        "| Segment | Value | Lift (pp) | p-value | BH-adjusted p |",
        "|---|---|---:|---:|---:|",
    ]
    for row in stable["segments"]:
        summary.append(
            f"| {row['segment_type']} | {row['segment_value']} | "
            f"{row['absolute_lift'] * 100:+.2f} | {row['p_value']:.4f} | {row['p_value_bh']:.4f} |"
        )
    (REPORTS_DIR / "analysis_summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")

    print(f"Decision: {decision}")
    print(f"Stable conversion lift: {stable['primary']['absolute_lift'] * 100:.2f} pp, p={stable['primary']['p_value']:.4f}")
    print(f"Stable RPV diff: {stable['rpv']['relative_diff'] * 100:+.2f}%")
    print(f"Wrote {REPORTS_DIR / 'experiment_results.json'}")
    print(f"Wrote {REPORTS_DIR / 'analysis_summary.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
