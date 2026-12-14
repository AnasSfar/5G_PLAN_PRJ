"""Step 17 (phase 6) - Figures of the multiplexing gain.

Reads phase6/data/* (step 16) and phase2/data/rrh_traffic.csv, writes phase6/figures/:
  fig01_mg_example       24 h load of two pools of the delay-only assignment: residential only vs mixed
  fig02_mg_per_pool      gain of every pool, four assignments, K = 19 (as thesis fig. 4.5)
  fig03_mg_vs_office     gain of every pool against the office share of its RRH peaks, K = 19
  fig04_k_comparison     normal / few / many pools: network gain, load imbalance, distance
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import config as cfg
from p2_style import INK2, TRAFFIC_COLORS, mbph_axis

ALGOS = ["delay", "traffic", "count", "maxmg"]
AC, AL = cfg.ALGO_COLORS, cfg.ALGO_LABELS
S = json.loads((cfg.P6_DATA / "summary.json").read_text(encoding="utf-8"))
H = S["peak_hour"]
REF = cfg.K_REFERENCE


def save(fig, name):
    fig.tight_layout(); fig.savefig(cfg.P6_FIG / name); plt.close(fig)


def grouped(ax, labels, series, colors, names, width=0.84):
    n = len(series); w = width / n; x = np.arange(len(labels))
    for k, (v, c, nm) in enumerate(zip(series, colors, names)):
        ax.bar(x + (k - (n - 1) / 2) * w, v, width=w * 0.9, color=c, label=nm, zorder=3)
    ax.set_xticks(x, labels, rotation=90 if len(labels) > 12 else 0, fontsize=8)
    ax.grid(axis="x", visible=False)


def fig_example():
    """Two pools of the delay-only assignment: one with residential RRHs only, one with a mix."""
    tr = pd.read_csv(cfg.P2_DATA / "rrh_traffic.csv")
    asg = pd.read_csv(cfg.P6_DATA / f"assignment_{REF}.csv")
    pools = pd.read_csv(cfg.P6_DATA / f"pools_{REF}.csv")
    big = pools[pools.rrhs_delay >= 10]
    low = big.loc[big.mg_delay.idxmin()]
    high = big.loc[big.mg_delay.idxmax()]
    cols = [f"h{h:02d}" for h in cfg.HOURS]
    fig, axs = plt.subplots(1, 2, figsize=(13, 3.9), sharey=False)
    for ax, row, tag in zip(axs, (low, high), ("(a)", "(b)")):
        sel = asg.pool_delay == row.pool_id
        stack, labels, colors = [], [], []
        for pat in ("residential", "mixed", "office"):
            m = sel & (tr.traffic == pat)
            if m.any():
                stack.append(tr.loc[m, cols].sum().to_numpy())
                labels.append(f"{pat} ({int(m.sum())} RRHs)"); colors.append(TRAFFIC_COLORS[pat])
        ax.stackplot(cfg.HOURS, *stack, labels=labels, colors=colors, alpha=0.85, zorder=3)
        total = np.sum(stack, axis=0)
        s_peaks = tr.loc[sel, "peak_mbph"].sum()
        ax.axhline(s_peaks, color=INK2, ls="--", lw=1.2, label=f"sum of the RRH peaks {s_peaks:,.0f}")
        ax.axhline(total.max(), color="#0b0b0b", ls=":", lw=1.2,
                   label=f"pool peak {total.max():,.0f} at {cfg.HOURS[int(total.argmax())]}:00")
        ax.set_xticks(cfg.HOURS[1::2]); ax.set_xlim(1, 24); ax.set_ylim(0, s_peaks * 1.25)
        ax.set_xlabel("hour of the day"); ax.set_ylabel("pool load [MBph]"); mbph_axis(ax)
        ax.legend(fontsize=7.5, loc="upper left", ncol=2)
        ax.set_title(f"{tag} Pool {row.pool_id}, {int(row.rrhs_delay)} RRHs, only distance: "
                     f"gain = {s_peaks:,.0f} / {total.max():,.0f} = {row.mg_delay:.2f}", loc="left", fontsize=10)
    save(fig, "fig01_mg_example.png")


def fig_per_pool():
    pools = pd.read_csv(cfg.P6_DATA / f"pools_{REF}.csv")
    c = S["cases"][REF]
    ser = [pools[f"mg_{a}"].to_numpy() for a in ALGOS]
    names = [f"{AL[a]} (network {c[a]['network_mg']:.2f})" for a in ALGOS]
    fig, ax = plt.subplots(figsize=(12, 4.3))
    grouped(ax, list(pools.pool_id), ser, [AC[a] for a in ALGOS], names)
    ax.axhline(1, color=INK2, lw=0.8)
    ax.set_ylim(0.9, max(np.nanmax(v) for v in ser) + 0.08)
    ax.set_xlabel("BBU pool"); ax.set_ylabel("multiplexing gain")
    ax.legend(fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.02), ncol=2)
    ax.set_title(f"Multiplexing gain per BBU pool over 24 h, K = {c['K']} (as thesis fig. 4.5)",
                 loc="left", fontsize=10, pad=40)
    save(fig, "fig02_mg_per_pool.png")


def fig_vs_office():
    pools = pd.read_csv(cfg.P6_DATA / f"pools_{REF}.csv")
    fig, ax = plt.subplots(figsize=(7.5, 4))
    for a in ALGOS:
        ax.scatter(100 * pools[f"office_share_{a}"], pools[f"mg_{a}"], s=12 + 2.2 * pools[f"rrhs_{a}"],
                   color=AC[a], alpha=0.75, label=AL[a], zorder=3, edgecolor="white", lw=0.5)
    ax.axhline(1, color=INK2, lw=0.8)
    ax.set_xlabel("office share of the RRH peaks in the pool [%]"); ax.set_ylabel("multiplexing gain of the pool")
    ax.legend(fontsize=7.5, loc="lower right")
    ax.set_title(f"Gain of each pool against its office share, K = {S['cases'][REF]['K']} "
                 "(marker size = number of RRHs)", loc="left", fontsize=10)
    save(fig, "fig03_mg_vs_office.png")


def fig_k():
    cases = list(cfg.K_CASES)
    labels = [f"{c}\nK = {S['cases'][c]['K']}" for c in cases]
    metrics = [("network_mg", "network multiplexing gain", "(a) Network gain"),
               ("load_cv_at_h", f"CV of the pool load at {H}:00", "(b) Load imbalance"),
               ("mean_km", "mean fronthaul distance [km]", "(c) Distance")]
    fig, axs = plt.subplots(1, 3, figsize=(13, 3.9))
    for ax, (key, yl, ttl) in zip(axs, metrics):
        ser = [[S["cases"][c][a][key] for c in cases] for a in ALGOS]
        grouped(ax, labels, ser, [AC[a] for a in ALGOS], [AL[a] for a in ALGOS])
        ax.set_ylabel(yl); ax.set_title(ttl, loc="left", fontsize=10)
    bound = S["cases"][REF]["one_pool_mg"]
    axs[0].axhline(bound, color=INK2, ls="--", lw=1)
    axs[0].text(-0.45, bound + 0.008, f"one pool for all RRHs: {bound:.2f}", fontsize=7.5, color=INK2)
    axs[0].set_ylim(1.0, bound + 0.05)
    axs[1].legend(fontsize=7.5, loc="upper left")
    save(fig, "fig04_k_comparison.png")


def main():
    fig_example()
    fig_per_pool()
    fig_vs_office()
    fig_k()
    print("figures written to", cfg.P6_FIG)


if __name__ == "__main__":
    main()
