"""Simulate a deterministic checkout A/B experiment.

The simulation creates a realistic decision problem: conversion may improve
while revenue per visitor (RPV), basket value, and payment reliability move in
the opposite direction. It also includes segment structure and a novelty window.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
OUTPUT_PATH = DATA_DIR / "simulated_checkout_sessions.csv"

SEED = 20261204
N_PER_VARIANT = 18000
BASELINE_CONVERSION = 0.120

DEVICE_SHARES = {"mobile": 0.58, "desktop": 0.42}
CHANNEL_SHARES = {"paid": 0.45, "organic": 0.35, "direct": 0.20}
REGION_SHARES = {"Lagos": 0.38, "Abuja": 0.22, "Port Harcourt": 0.15, "Other": 0.25}

DEVICE_LIFT = {
    "control": {"mobile": 1.00, "desktop": 1.00},
    "treatment": {"mobile": 1.11, "desktop": 1.06},
}
CHANNEL_EFFECT = {"paid": 0.98, "organic": 1.03, "direct": 1.00}
REGION_EFFECT = {"Lagos": 1.02, "Abuja": 1.00, "Port Harcourt": 0.99, "Other": 0.97}

AOV_MEAN = {
    "control": {"mobile": 14500, "desktop": 17800},
    "treatment": {"mobile": 14550, "desktop": 17850},
}
AOV_SIGMA = 0.35
PAYMENT_FAILURE = {"control": 0.018, "treatment": 0.017}
ERROR_RATE = {"control": 0.010, "treatment": 0.010}
REFUND_RATE = {"control": 0.035, "treatment": 0.034}


def _sample(categories: dict[str, float], size: int, rng: np.random.Generator) -> np.ndarray:
    labels = list(categories.keys())
    probs = np.array(list(categories.values()), dtype=float)
    probs = probs / probs.sum()
    return rng.choice(labels, size=size, p=probs)


def _lognormal(mean: float, sigma: float, size: int, rng: np.random.Generator) -> np.ndarray:
    mu = np.log(mean) - (sigma**2) / 2
    return rng.lognormal(mean=mu, sigma=sigma, size=size)


def simulate_variant(variant: str, rng: np.random.Generator) -> pd.DataFrame:
    device = _sample(DEVICE_SHARES, N_PER_VARIANT, rng)
    channel = _sample(CHANNEL_SHARES, N_PER_VARIANT, rng)
    region = _sample(REGION_SHARES, N_PER_VARIANT, rng)
    day = rng.integers(1, 29, size=N_PER_VARIANT)
    new_user = rng.random(N_PER_VARIANT) < 0.64

    conv_prob = np.full(N_PER_VARIANT, BASELINE_CONVERSION, dtype=float)
    for label in DEVICE_SHARES:
        conv_prob *= np.where(device == label, DEVICE_LIFT[variant][label], 1.0)
    for label, effect in CHANNEL_EFFECT.items():
        conv_prob *= np.where(channel == label, effect, 1.0)
    for label, effect in REGION_EFFECT.items():
        conv_prob *= np.where(region == label, effect, 1.0)
    conv_prob *= np.where(new_user, 1.01, 0.985)

    novelty = (day >= 22) & (device == "mobile") & (variant == "treatment")
    conv_prob *= np.where(novelty, 0.992, 1.0)
    conv_prob = np.clip(conv_prob, 0.01, 0.35)

    converted = rng.random(N_PER_VARIANT) < conv_prob

    aov = np.empty(N_PER_VARIANT, dtype=float)
    for label in DEVICE_SHARES:
        mask = device == label
        aov[mask] = _lognormal(AOV_MEAN[variant][label], AOV_SIGMA, int(mask.sum()), rng)
    aov = np.round(aov / 100) * 100

    gross_revenue = np.where(converted, aov, 0.0)
    payment_failure = (rng.random(N_PER_VARIANT) < PAYMENT_FAILURE[variant]) & converted
    checkout_error = rng.random(N_PER_VARIANT) < ERROR_RATE[variant]
    refund = (rng.random(N_PER_VARIANT) < REFUND_RATE[variant]) & converted & ~payment_failure

    net_revenue = gross_revenue.copy()
    net_revenue[payment_failure] = 0.0
    net_revenue[refund] *= 0.25
    converted[payment_failure] = False

    return pd.DataFrame(
        {
            "user_id": [f"{variant[:1].upper()}{i:05d}" for i in range(1, N_PER_VARIANT + 1)],
            "variant": variant,
            "experiment_day": day,
            "device": device,
            "channel": channel,
            "region": region,
            "new_user": new_user.astype(int),
            "converted": converted.astype(int),
            "gross_revenue_ngn": gross_revenue.round(2),
            "net_revenue_ngn": net_revenue.round(2),
            "payment_failure": payment_failure.astype(int),
            "checkout_error": checkout_error.astype(int),
            "refund": refund.astype(int),
        }
    )


def assign_sessions(frame: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    frame = frame.sample(frac=1.0, random_state=SEED).reset_index(drop=True)
    start = np.datetime64("2026-09-01T08:00:00")
    offsets = np.sort(rng.integers(0, 28 * 24 * 60, size=len(frame)))
    frame["session_timestamp"] = start + offsets.astype("timedelta64[m]")
    frame["session_date"] = pd.to_datetime(frame["session_timestamp"]).dt.date.astype(str)
    return frame


def main() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    control = simulate_variant("control", rng)
    treatment = simulate_variant("treatment", rng)
    frame = pd.concat([control, treatment], ignore_index=True)
    frame = assign_sessions(frame, np.random.default_rng(SEED + 1))
    frame = frame.sort_values(["session_timestamp", "user_id"]).reset_index(drop=True)
    frame.to_csv(OUTPUT_PATH, index=False)
    print(f"Wrote {len(frame):,} rows to {OUTPUT_PATH}")
    print(frame.groupby("variant")[["converted", "net_revenue_ngn"]].mean())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
