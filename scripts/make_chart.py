#!/usr/bin/env python3
"""Draw the headline chart from results/headline.json and results/robustness.json.

    python scripts/make_chart.py
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt

OUT = Path("results")
BLUE, ORANGE = "#257de0", "#f47230"
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
BIG_BOX = 36.0  # WalletHub, share of big-retail Black Friday items with no saving


def main() -> int:
    head = json.loads((OUT / "headline.json").read_text())
    rob = json.loads((OUT / "robustness.json").read_text())
    ci = rob["bootstrap_95ci_by_store"]
    seg = head["segments"]

    rows = [
        ("Established DTC", seg["established_dtc"], ci["established_dtc"], BLUE),
        ("Creator brands", seg["creator"], ci["creator"], ORANGE),
    ]

    fig, ax = plt.subplots(figsize=(8, 3.4), dpi=150)
    for i, (name, s, (lo, hi), color) in enumerate(rows):
        y = len(rows) - 1 - i
        rate = s["phantom_rate_pct"]
        ax.barh(y, rate, height=0.42, color=color, zorder=2)
        ax.plot([lo, hi], [y, y], color=TEXT, lw=1.4, zorder=3)
        ax.plot([lo, lo], [y - 0.08, y + 0.08], color=TEXT, lw=1.4, zorder=3)
        ax.plot([hi, hi], [y - 0.08, y + 0.08], color=TEXT, lw=1.4, zorder=3)
        ax.text(hi + 1.5, y, f"{rate:.0f}%", va="center", fontsize=11,
                color=TEXT, fontweight="bold")
        ax.text(0, y + 0.33, f"{name}  ({s['stores']} stores, "
                f"{s['variants_advertising_discount']:,} discounted variants)",
                va="bottom", fontsize=9, color=MUTED)

    ax.axvline(BIG_BOX, color=MUTED, ls="--", lw=1, zorder=1)
    ax.text(BIG_BOX + 0.8, -0.62, "big-box retail, published (36%)",
            fontsize=8, color=MUTED, va="center")

    ax.set_xlim(0, 75)
    ax.set_ylim(-0.8, len(rows) - 0.25)
    ax.set_yticks([])
    ax.set_xlabel("Advertised Black Friday discounts with no real saving (%)",
                  color=TEXT, fontsize=9)
    ax.xaxis.grid(True, color=GRID, zorder=0)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=8)
    ax.set_title("Phantom discounts on Black Friday 2026, by segment",
                 loc="left", fontsize=12, color=TEXT, pad=12)
    fig.text(0.01, 0.01, "Whiskers: 95% interval from resampling whole stores "
             f"({rob['bootstrap_resamples']:,} resamples).",
             fontsize=7.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(OUT / "phantom_by_segment.png")
    print(f"saved {OUT / 'phantom_by_segment.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
