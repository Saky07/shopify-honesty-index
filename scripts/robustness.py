#!/usr/bin/env python3
"""Check that the headline does not hinge on any one threshold or a few stores.

Reruns the scoring across every setting a reader might reasonably question, then
bootstraps whole stores to put confidence intervals on the headline and on the
gap between creator and established DTC brands. Resampling stores rather than
variants matters: variants inside one store share a pricing policy, so treating
them as independent would make the intervals look far tighter than they are.

    python scripts/robustness.py --sale-date 2026-11-27
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd

from analyze import classify, load_prices


def phantom_rate(df: pd.DataFrame) -> float:
    adv = df[df["advertised"]]
    return 100.0 * (adv["verdict"] == "phantom").mean() if len(adv) else float("nan")


def segment_rates(df: pd.DataFrame) -> dict[str, float]:
    return {seg: phantom_rate(g) for seg, g in df.groupby("segment", observed=True)}


def store_bootstrap(df: pd.DataFrame, n: int, seed: int) -> dict:
    adv = df[df["advertised"]].copy()
    adv["is_phantom"] = adv["verdict"] == "phantom"
    per_store = (
        adv.groupby(["domain", "segment"], observed=True)["is_phantom"]
        .agg(phantom="sum", advertised="size")
        .reset_index()
    )
    rng = np.random.default_rng(seed)
    out = {"overall": [], "creator": [], "established_dtc": [], "gap": []}
    groups = {s: g.reset_index(drop=True) for s, g in per_store.groupby("segment")}
    for _ in range(n):
        totals = {}
        for seg, g in groups.items():
            pick = g.iloc[rng.integers(0, len(g), len(g))]
            totals[seg] = (pick["phantom"].sum(), pick["advertised"].sum())
        p = sum(t[0] for t in totals.values())
        a = sum(t[1] for t in totals.values())
        out["overall"].append(100 * p / a)
        for seg in ("creator", "established_dtc"):
            out[seg].append(100 * totals[seg][0] / totals[seg][1])
        out["gap"].append(out["established_dtc"][-1] - out["creator"][-1])

    def ci(xs):
        lo, hi = np.percentile(xs, [2.5, 97.5])
        return [round(float(lo), 2), round(float(hi), 2)]

    return {k: ci(v) for k, v in out.items()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/snapshots")
    ap.add_argument("--sale-date", required=True)
    ap.add_argument("--brands", default="brands.csv")
    ap.add_argument("--out", default="results")
    ap.add_argument("--bootstrap", type=int, default=2000)
    args = ap.parse_args()

    sale_date = pd.Timestamp(args.sale_date)
    prices = load_prices(Path(args.data), until=sale_date)

    cats = {}
    with open(args.brands, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            cats[r["domain"]] = r.get("category", "")

    def run(blackout=14, min_days=10, tol=0.005):
        df = classify(prices, sale_date, blackout, min_days, tol)
        cat = df["domain"].astype(str).map(cats).fillna("")
        df["segment"] = np.where(cat == "creator", "creator", "established_dtc")
        return df

    rows = []
    grid = (
        [("phantom tolerance", dict(tol=t)) for t in (0.0, 0.005, 0.01, 0.02)]
        + [("blackout days", dict(blackout=b)) for b in (7, 14, 21)]
        + [("min baseline days", dict(min_days=m)) for m in (5, 10, 20)]
    )
    base_df = None
    for name, kw in grid:
        df = run(**kw)
        if kw in (dict(tol=0.005), dict(blackout=14), dict(min_days=10)) and base_df is None:
            base_df = df
        seg = segment_rates(df)
        rows.append(
            {
                "setting": name,
                "value": list(kw.values())[0],
                "variants_advertising": int(df["advertised"].sum()),
                "phantom_rate_pct": round(phantom_rate(df), 2),
                "creator_pct": round(seg.get("creator", float("nan")), 2),
                "established_dtc_pct": round(seg.get("established_dtc", float("nan")), 2),
            }
        )
        print(rows[-1])
        del df

    sens = pd.DataFrame(rows)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    sens.to_csv(out / "sensitivity.csv", index=False)

    adv = base_df[base_df["advertised"]]
    store_rates = adv.groupby("domain", observed=True)["verdict"].apply(
        lambda s: (s == "phantom").mean() * 100
    )
    top5 = adv["domain"].value_counts().head(5).index
    without_top5 = base_df[~base_df["domain"].isin(top5)]

    report = {
        "sale_date": args.sale_date,
        "headline_phantom_rate_pct": round(phantom_rate(base_df), 2),
        "median_store_phantom_rate_pct": round(float(store_rates.median()), 2),
        "phantom_rate_without_5_largest_stores_pct": round(phantom_rate(without_top5), 2),
        "five_largest_stores": [str(d) for d in top5],
        "bootstrap_resamples": args.bootstrap,
        "bootstrap_95ci_by_store": store_bootstrap(base_df, args.bootstrap, seed=27),
        "sensitivity_range_pct": [
            float(sens["phantom_rate_pct"].min()),
            float(sens["phantom_rate_pct"].max()),
        ],
    }
    (out / "robustness.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
