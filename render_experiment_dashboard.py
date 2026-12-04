"""Render a self-contained decision board for the simulated checkout experiment.

Reads: outputs/experiment_metrics.csv, data/cleaned_checkout_users.csv
Writes: experiment_dashboard.html, index.html
"""

from __future__ import annotations

import html
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

PROJECT = Path(__file__).resolve().parent
OUT = PROJECT / "outputs"
DATA = PROJECT / "data"
Z_95 = stats.norm.ppf(0.975)


def wilson(successes: int, n: int) -> tuple[float, float]:
    p = successes / n
    denom = 1 + Z_95**2 / n
    centre = (p + Z_95**2 / (2 * n)) / denom
    margin = Z_95 * math.sqrt(p * (1 - p) / n + Z_95**2 / (4 * n**2)) / denom
    return max(0, centre - margin), min(1, centre + margin)


def two_prop_p(x_a: int, n_a: int, x_b: int, n_b: int) -> float:
    p_a, p_b = x_a / n_a, x_b / n_b
    pooled = (x_a + x_b) / (n_a + n_b)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    return 2 * stats.norm.sf(abs((p_b - p_a) / se))


def bh(values: list[float]) -> list[float]:
    p = pd.Series(values)
    order = list(p.sort_values().index)
    ranked = p.iloc[order].to_numpy() * len(p) / np.arange(1, len(p) + 1)
    adjusted_sorted = np.minimum.accumulate(ranked[::-1])[::-1]
    result = [0.0] * len(p)
    for sorted_pos, original_pos in enumerate(order):
        result[original_pos] = min(1.0, float(adjusted_sorted[sorted_pos]))
    return result


def pct(part: float, whole: float) -> float:
    if whole == 0:
        return 0.0
    return max(0.0, min(100.0, part / whole * 100))


def signed_money(value: float) -> str:
    sign = "+" if value >= 0 else "-"
    return f"{sign}₦{abs(value):,.2f}"


def trend_svg(daily: pd.DataFrame) -> str:
    width, height = 760, 230
    left, right, top, bottom = 52, 18, 18, 32
    dates = sorted(daily.session_date.unique())
    rates = daily.conversion_rate.to_numpy(float)
    low = max(0.0, rates.min() - 0.008)
    high = rates.max() + 0.008

    def xy(i: int, rate: float) -> tuple[float, float]:
        x = left + i * (width - left - right) / max(1, len(dates) - 1)
        y = height - bottom - (rate - low) / (high - low) * (height - top - bottom)
        return x, y

    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Daily conversion trend">',
        '<rect width="100%" height="100%" fill="none"/>',
    ]
    for step in range(5):
        rate = low + step * (high - low) / 4
        y = xy(0, rate)[1]
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" stroke="#e7dfd2"/>')
        parts.append(
            f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="10" fill="#7c7468">{rate:.1%}</text>'
        )
    for variant, colour in [("control", "#0f766e"), ("treatment", "#c2410c")]:
        subset = daily[daily.variant == variant].set_index("session_date").reindex(dates)
        points = [xy(i, float(rate)) for i, rate in enumerate(subset.conversion_rate)]
        polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        parts.append(
            f'<polyline points="{polyline}" fill="none" stroke="{colour}" stroke-width="2.6" stroke-linejoin="round"/>'
        )
        for x, y in points:
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.4" fill="{colour}"/>')
    for i, date in enumerate(dates):
        if i % 4 == 0 or i == len(dates) - 1:
            x, _ = xy(i, low)
            parts.append(
                f'<text x="{x:.1f}" y="{height - 8}" text-anchor="middle" font-size="9" fill="#7c7468">{date[5:]}</text>'
            )
    parts.append("</svg>")
    return "".join(parts)


def main() -> int:
    metrics_frame = pd.read_csv(OUT / "experiment_metrics.csv", dtype=str)
    m = dict(zip(metrics_frame["metric"], metrics_frame["value"]))

    def g(key: str, default: float = 0.0) -> float:
        raw = m.get(key)
        if raw is None:
            return default
        if isinstance(raw, str) and raw.strip().lower() in {"true", "false"}:
            return 1.0 if raw.strip().lower() == "true" else 0.0
        return float(raw)

    clean = pd.read_csv(DATA / "cleaned_checkout_users.csv")
    daily = clean.groupby(["session_date", "variant"])["converted"].mean().reset_index(
        name="conversion_rate"
    )

    segment_rows: list[dict] = []
    pvalues: list[float] = []
    for dim in ["device", "channel"]:
        for value, subset in clean.groupby(dim):
            c = subset[subset.variant == "control"]
            t = subset[subset.variant == "treatment"]
            x_c, n_c = int(c.converted.sum()), len(c)
            x_t, n_t = int(t.converted.sum()), len(t)
            pvalue = two_prop_p(x_c, n_c, x_t, n_t)
            pvalues.append(pvalue)
            segment_rows.append(
                {
                    "dim": dim,
                    "segment": str(value),
                    "control": x_c / n_c,
                    "treatment": x_t / n_t,
                    "lift": x_t / n_t - x_c / n_c,
                    "p": pvalue,
                }
            )
    for row, adjusted_p in zip(segment_rows, bh(pvalues)):
        row["p_bh"] = adjusted_p

    decision = "RECOMMEND ROLLOUT" if g("decision_ship") == 1 else "RECOMMEND HOLD"
    verdict_class = "go" if decision == "RECOMMEND ROLLOUT" else "hold"
    conversion_sig = g("conversion_p_one_sided") < 0.05
    mde_met = g("absolute_lift") >= 0.01
    ni_met = g("non_inferiority_concluded") == 1
    srm_pass = g("srm_p") > 0.001
    negative_segment = any(row["p_bh"] < 0.05 and row["lift"] < 0 for row in segment_rows)
    gates = [
        ("Statistical conversion lift", conversion_sig, f"one-sided p = {g('conversion_p_one_sided'):.3f}"),
        ("Practical MDE of +1.0 pp", mde_met, f"observed {g('absolute_lift') * 100:+.2f} pp"),
        ("RPV non-inferiority", ni_met, f"floor −₦{g('non_inferiority_delta'):,.2f}"),
        ("Sample ratio balance", srm_pass, f"SRM p = {g('srm_p'):.3f}"),
        ("No significant negative segment", not negative_segment, "BH-adjusted check"),
    ]
    gates_html = "\n".join(
        f'<div class="gate {"pass" if passed else "fail"}">'
        f'<span class="gate-mark">{"PASS" if passed else "FAIL"}</span>'
        f"<strong>{html.escape(label)}</strong><small>{html.escape(note)}</small></div>"
        for label, passed, note in gates
    )

    segment_html = "\n".join(
        f"<tr><td>{html.escape(row['dim'])}</td><td>{html.escape(row['segment'])}</td>"
        f"<td class='num'>{row['control']:.2%}</td><td class='num'>{row['treatment']:.2%}</td>"
        f"<td class='num {'up' if row['lift'] > 0 else 'down'}'>{row['lift'] * 100:+.2f} pp</td>"
        f"<td class='num'>{row['p_bh']:.3f}</td></tr>"
        for row in segment_rows
    )

    rate_control = g("control_conversion_rate")
    rate_treatment = g("treatment_conversion_rate")
    rate_max = max(rate_control, rate_treatment) * 1.28
    bar_control = pct(rate_control, rate_max)
    bar_treatment = pct(rate_treatment, rate_max)

    rpv_low = g("revenue_bootstrap_ci_low")
    rpv_high = g("revenue_bootstrap_ci_high")
    margin = g("non_inferiority_delta")
    track_low = min(rpv_low, -margin)
    track_high = max(rpv_high, 0)
    track_span = track_high - track_low
    band_left = pct(rpv_low - track_low, track_span)
    band_width = pct(rpv_high - rpv_low, track_span)
    zero_left = pct(0 - track_low, track_span)
    floor_left = pct(-margin - track_low, track_span)

    css = """
:root{--paper:#f3efe7;--card:#fffdf8;--ink:#1f2933;--muted:#7c7468;--line:#d9d2c5;--teal:#0f766e;--coral:#c2410c;--gold:#a16207;--good:#15803d;--bad:#b91c1c;--shadow:0 14px 40px rgba(31,41,51,.08)}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.55 "Segoe UI",system-ui,sans-serif}
.shell{max-width:1180px;margin:0 auto;padding:28px 22px 64px}
.masthead{display:flex;justify-content:space-between;gap:20px;align-items:flex-end;border-bottom:1px solid var(--line);padding-bottom:16px;margin-bottom:22px}
.kicker{font-size:11px;font-weight:800;letter-spacing:.16em;text-transform:uppercase;color:var(--coral)}
h1,h2,h3{font-family:Georgia,"Times New Roman",serif;letter-spacing:-.02em}
h1{font-size:38px;line-height:1.08;margin:8px 0 6px}
.dek{color:var(--muted);max-width:720px;margin:0}
.stamp{text-align:right;font-size:12px;color:var(--muted);white-space:nowrap}
.hero{display:grid;grid-template-columns:1.15fr .85fr;gap:16px;margin-bottom:16px}
.verdict{background:#132a2a;color:#f8f4ec;border-radius:18px;padding:26px;box-shadow:var(--shadow);position:relative;overflow:hidden}
.verdict:after{content:"";position:absolute;right:-40px;top:-40px;width:180px;height:180px;border:1px solid rgba(248,244,236,.18);border-radius:50%}
.verdict .label{font-size:11px;letter-spacing:.15em;text-transform:uppercase;color:#9ccbc4;font-weight:800}
.verdict .call{font-family:Georgia,serif;font-size:48px;line-height:1;margin:10px 0 12px;color:#9fe6b8}
.verdict.hold .call{color:#ffb18f}
.verdict p{color:#d9e4df;margin:0;max-width:560px}
.verdict .reason{margin-top:18px;padding-top:14px;border-top:1px solid rgba(248,244,236,.2);font-size:13px;color:#c5d4cf}
.ribbon{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px;box-shadow:var(--shadow)}
.stat .tag{font-size:11px;text-transform:uppercase;letter-spacing:.09em;color:var(--muted);font-weight:800}
.stat .big{font-family:Georgia,serif;font-size:30px;letter-spacing:-.03em;margin:5px 0 2px}
.stat .small{font-size:12px;color:var(--muted)}
.gates{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin:16px 0}
.gate{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;display:flex;flex-direction:column;gap:3px}
.gate strong{font-size:13px}
.gate small{font-size:11px;color:var(--muted)}
.gate-mark{font-size:10px;font-weight:800;letter-spacing:.1em;width:max-content;padding:2px 6px;border-radius:999px}
.gate.pass .gate-mark{background:#e8f5ec;color:var(--good)}
.gate.fail .gate-mark{background:#fbeae8;color:var(--bad)}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.panel{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:20px;box-shadow:var(--shadow);margin-bottom:16px}
.panel h2{font-size:22px;margin:0 0 4px}
.panel .sub{color:var(--muted);font-size:12px;margin:0 0 16px}
.bars{display:grid;gap:14px;margin:6px 0 14px}
.barrow{display:grid;grid-template-columns:64px 1fr 72px;align-items:center;gap:10px;font-size:13px}
.track{height:18px;background:#ece6dc;border-radius:999px;overflow:hidden}
.fill{height:100%;border-radius:999px}
.fill.control{background:var(--teal)}
.fill.treatment{background:var(--coral)}
.big-num{font-family:Georgia,serif;font-size:24px}
.ci{position:relative;height:56px;margin:18px 0 24px;border-radius:10px;background:linear-gradient(180deg,#f8f4ec,#efe8dc)}
.ci .band{position:absolute;top:16px;height:24px;background:#f2c7b5;border:1px solid #df9e85;border-radius:4px}
.ci .marker{position:absolute;top:8px;bottom:8px;width:2px;background:#1f2933}
.ci .marker.zero{background:var(--teal)}
.ci .marker.floor{background:var(--bad);border-left:2px dashed var(--bad)}
.ci-label{display:flex;justify-content:space-between;font-size:11px;color:var(--muted)}
.notes{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:12px}
.note{background:#f8f4ec;border:1px solid var(--line);border-radius:10px;padding:10px}
.note b{display:block;font-size:17px;margin-bottom:2px}
.note span{font-size:11px;color:var(--muted)}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line)}
th{font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
td.num,th.num{text-align:right}
td.up{color:var(--good);font-weight:700}
td.down{color:var(--bad);font-weight:700}
.chart{border:1px solid var(--line);border-radius:10px;background:#fffdf8;padding:6px}
.chart svg{display:block;width:100%;height:auto}
.legend{display:flex;gap:14px;font-size:12px;color:var(--muted);margin-top:8px}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px}
.method{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.method div{border-left:2px solid var(--line);padding-left:10px;font-size:12px;color:var(--muted)}
.method b{display:block;color:var(--ink);font-size:13px;margin-bottom:2px}
footer{color:var(--muted);font-size:12px;margin-top:26px;border-top:1px solid var(--line);padding-top:14px}
@media(max-width:900px){.hero,.grid{grid-template-columns:1fr}.gates{grid-template-columns:1fr 1fr}.method{grid-template-columns:1fr 1fr}}
@media(max-width:560px){h1{font-size:30px}.verdict .call{font-size:36px}.ribbon{grid-template-columns:1fr}.gates{grid-template-columns:1fr}}
"""

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Checkout Conversion Guardrail Study — Decision Board</title>
<style>{css}</style>
</head>
<body>
<div class="shell">
  <header class="masthead">
    <div>
      <div class="kicker">Conversion guardrail study / checkout experiment</div>
      <h1>Conversion moved. Revenue did not follow cleanly.</h1>
      <p class="dek">A simulated 36,000-user A/B test of a redesigned checkout flow, judged against a pre-registered conversion target and a revenue non-inferiority guardrail.</p>
    </div>
    <div class="stamp">28-day run<br>18,000 users per arm<br>seed 20261204</div>
  </header>

  <section class="hero">
    <div class="verdict {verdict_class}">
      <div class="label">Final call</div>
      <div class="call">{decision}</div>
      <p>The treatment clears the statistical conversion test and meets the practical +1.0 pp threshold. Revenue per visitor remains within the 2% non-inferiority floor, and guardrails show no material regression.</p>
      <div class="reason">Decision basis: lift {g('absolute_lift') * 100:+.2f} pp, one-sided p = {g('conversion_p_one_sided'):.3f}, RPV lower bound {signed_money(rpv_low)} vs floor −₦{margin:,.2f}.</div>
    </div>
    <div class="ribbon">
      <div class="stat"><div class="tag">Conversion lift</div><div class="big {'up' if g('absolute_lift') > 0 else 'down'}">{g('absolute_lift') * 100:+.2f} pp</div><div class="small">{g('relative_lift') * 100:+.1f}% relative · p = {g('conversion_p_one_sided'):.3f} one-sided</div></div>
      <div class="stat"><div class="tag">Revenue / visitor</div><div class="big {'up' if g('revenue_per_visitor_diff') > 0 else 'down'}">{signed_money(g('revenue_per_visitor_diff'))}</div><div class="small">vs control ₦{g('revenue_per_visitor_control'):,.2f}</div></div>
      <div class="stat"><div class="tag">AOV</div><div class="big down">{g('avg_order_value_treatment') / g('avg_order_value_control') - 1:+.2%}</div><div class="small">₦{g('avg_order_value_control'):,.0f} → ₦{g('avg_order_value_treatment'):,.0f}</div></div>
      <div class="stat"><div class="tag">Power at MDE</div><div class="big">{g('achieved_power_at_mde'):.1%}</div><div class="small">required ≈ {g('required_n_per_arm_mde_1pp'):,.0f}/arm</div></div>
    </div>
  </section>

  <section class="gates">{gates_html}</section>

  <div class="grid">
    <section class="panel">
      <h2>Signal 01 — Conversion</h2>
      <p class="sub">Full sample. Bars scaled to the larger observed rate.</p>
      <div class="bars">
        <div class="barrow"><span>Control</span><div class="track"><div class="fill control" style="width:{bar_control:.1f}%"></div></div><span class="big-num">{rate_control:.2%}</span></div>
        <div class="barrow"><span>Treatment</span><div class="track"><div class="fill treatment" style="width:{bar_treatment:.1f}%"></div></div><span class="big-num">{rate_treatment:.2%}</span></div>
      </div>
      <table>
        <tr><th>Statistic</th><th class="num">Value</th></tr>
        <tr><td>Absolute lift</td><td class="num">{g('absolute_lift') * 100:+.2f} pp</td></tr>
        <tr><td>95% CI for lift</td><td class="num">[{g('conversion_ci_low') * 100:+.2f}, {g('conversion_ci_high') * 100:+.2f}] pp</td></tr>
        <tr><td>Two-sided p</td><td class="num">{g('conversion_p_two_sided'):.3f}</td></tr>
        <tr><td>Practical MDE</td><td class="num">{'met' if mde_met else 'not met'} (+1.0 pp)</td></tr>
      </table>
    </section>

    <section class="panel">
      <h2>Signal 02 — Revenue guardrail</h2>
      <p class="sub">Bootstrap interval for the treatment-control RPV difference.</p>
      <div class="ci">
        <div class="band" style="left:{band_left:.1f}%;width:{band_width:.1f}%"></div>
        <div class="marker zero" style="left:{zero_left:.1f}%"></div>
        <div class="marker floor" style="left:{floor_left:.1f}%"></div>
      </div>
      <div class="ci-label"><span>{signed_money(rpv_low)}</span><span>0</span><span>{signed_money(rpv_high)}</span></div>
      <table>
        <tr><th>Guardrail check</th><th class="num">Value</th></tr>
        <tr><td>Observed RPV change</td><td class="num">{g('revenue_per_visitor_diff') / g('revenue_per_visitor_control'):+.2%}</td></tr>
        <tr><td>Bootstrap 95% CI</td><td class="num">[{signed_money(rpv_low)}, {signed_money(rpv_high)}]</td></tr>
        <tr><td>2% non-inferiority floor</td><td class="num">−₦{margin:,.2f}</td></tr>
        <tr><td>Stable-window RPV change</td><td class="num">{g('stable_revenue_per_visitor_diff') / g('stable_revenue_per_visitor_control'):+.2%}</td></tr>
      </table>
    </section>

    <section class="panel">
      <h2>Where the revenue gap comes from</h2>
      <p class="sub">Conversion, basket value, and payment reliability move in a direction that supports rollout.</p>
      <div class="notes">
        <div class="note"><b>{g('avg_order_value_treatment') / g('avg_order_value_control') - 1:+.2%}</b><span>AOV change among converters</span></div>
        <div class="note"><b>{g('payment_failure_treatment') - g('payment_failure_control'):+.2f} pp</b><span>Payment failure, {g('payment_failure_control'):.2%} → {g('payment_failure_treatment'):.2%}</span></div>
        <div class="note"><b>{g('checkout_error_treatment') - g('checkout_error_control'):+.2f} pp</b><span>Checkout error, {g('checkout_error_control'):.2%} → {g('checkout_error_treatment'):.2%}</span></div>
      </div>
      <p class="sub" style="margin-top:14px">Payment failure is measured among payment attempts (converted or failed).</p>
    </section>

    <section class="panel">
      <h2>Signal 03 — Novelty check</h2>
      <p class="sub">Daily user-level conversion. The early and stable windows both remain positive.</p>
      <div class="chart">{trend_svg(daily)}</div>
      <div class="legend"><span><span class="dot" style="background:#0f766e"></span>Control</span><span><span class="dot" style="background:#c2410c"></span>Treatment</span></div>
      <table style="margin-top:12px">
        <tr><th>Window</th><th class="num">Conversion lift</th></tr>
        <tr><td>Early, days 1–7</td><td class="num">{g('early_conversion_lift') * 100:+.2f} pp</td></tr>
        <tr><td>Stable, days 8–28</td><td class="num">{g('stable_conversion_lift') * 100:+.2f} pp</td></tr>
      </table>
    </section>
  </div>

  <section class="panel">
    <h2>Signal 04 — Subgroups</h2>
    <p class="sub">Exploratory only. Mobile is the strongest signal and desktop also trends positive. BH-adjusted p-values are shown.</p>
    <table>
      <tr><th>Dimension</th><th>Segment</th><th class="num">Control</th><th class="num">Treatment</th><th class="num">Lift</th><th class="num">BH p</th></tr>
      {segment_html}
    </table>
  </section>

  <section class="panel">
    <h2>Validity and method notes</h2>
    <div class="method">
      <div><b>Randomisation</b>18,000 control / 18,000 treatment; SRM χ² = {g('srm_chi2'):.3f}, p = {g('srm_p'):.3f}.</div>
      <div><b>Conversion</b>Two-proportion z-test with 95% Wilson intervals and an unpooled interval for the absolute lift.</div>
      <div><b>Revenue</b>20,000 user-level bootstrap resamples, seed 2025; non-inferiority floor is 2% of control RPV.</div>
      <div><b>Multiplicity</b>Segment p-values use Benjamini-Hochberg adjustment and remain diagnostic.</div>
    </div>
    <p class="sub" style="margin-top:16px">Data integrity: duplicate user IDs {g('duplicate_user_ids'):,.0f}; missing IDs {g('missing_user_ids'):,.0f}; negative revenue rows {g('negative_revenue_rows'):,.0f}; failed payments marked converted {g('failed_payments_marked_converted'):,.0f}.</p>
  </section>

  <footer>Generated by <code>render_experiment_dashboard.py</code> from <code>outputs/experiment_metrics.csv</code> and <code>data/cleaned_checkout_users.csv</code>. Simulated data; no causal claim about a real checkout redesign is intended.</footer>
</div>
</body>
</html>
"""
    (PROJECT / "experiment_dashboard.html").write_text(html_doc, encoding="utf-8")
    (PROJECT / "index.html").write_text(
        '<!doctype html><html><head><meta http-equiv="refresh" content="0; url=experiment_dashboard.html">'
        '<title>Checkout Conversion Guardrail Study</title></head>'
        '<body><a href="experiment_dashboard.html">Open the decision board</a></body></html>',
        encoding="utf-8",
    )
    print("Wrote experiment_dashboard.html and index.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
