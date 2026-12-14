"""Step 16 (phase 6) - Multiplexing gain of the C-RAN pools (task #6, thesis sections 3.2.4 and 3.3.6).

For every pool case of config.K_CASES (normal / few / many) it builds four assignments on the phase-2
traffic (24 h, MBph):
  delay    Minimise Delay (phase 1): nearest possible pool;
  traffic  load balancing by traffic at the peak hour (phase 2, algorithm A);
  count    load balancing by number of RRHs (phase 2, algorithm B);
  maxmg    Maximise Multiplexing Gain (new, simplified thesis 3.3.6);
and computes the multiplexing gain of each pool (eq. 3.20) and of the network (eq. 3.21), the capacity it
saves, the fronthaul distance and the load balance. Check: with one profile for every RRH the gain is 1.
Outputs in phase6/data/: assignment_<case>.csv, pools_<case>.csv, summary.json.
"""
import json

import numpy as np
import pandas as pd

import config as cfg
import p2_lib as P
import p6_lib as M

ALGOS = ["delay", "traffic", "count", "maxmg"]


def stats(a, D, T, h, m, office):
    served = a >= 0
    d = D[np.arange(len(a)), np.maximum(a, 0)][served]
    g, s, pk = M.pool_mg(a, T, m)
    G = float(s.sum() / pk.sum())
    PL = P.pool_load(a, T, m)
    cnt = P.rrh_count(a, m)
    off = np.array([office[a == j].sum() / max(s[j], 1e-12) for j in range(m)])     # office share of the peaks
    return {"network_mg": G, "mg_mean": float(np.nanmean(g)), "mg_std": float(np.nanstd(g)),
            "mg_max": float(np.nanmax(g)), "mg_min": float(np.nanmin(g)), "mg": g.round(4).tolist(),
            "sum_rrh_peaks": float(s.sum()), "sum_pool_peaks": float(pk.sum()), "saving": 1 - 1 / G,
            "pool_peak": pk.round(0).tolist(), "office_share": off.round(4).tolist(),
            "served": int(served.sum()), "mean_km": float(d.mean()), "max_km": float(d.max()),
            "mean_rtt_us": float(cfg.rtt_us(d).mean()), "load_cv_at_h": P.cv(PL[:, h - 1]),
            "rrh_count": cnt.tolist(), "count_min": int(cnt.min()), "count_max": int(cnt.max())}


def main():
    rrhs, cand, sets = P.load_scenario()
    by_id = {p["pool_id"]: p for p in cand}
    tr = pd.read_csv(cfg.P2_DATA / "rrh_traffic.csv")
    T = tr[[f"h{h:02d}" for h in cfg.HOURS]].to_numpy()
    h = json.loads((cfg.P2_DATA / "traffic.json").read_text(encoding="utf-8"))["peak_hour"]
    peak = T.max(axis=1)
    office = np.where(tr.traffic.to_numpy() == "office", peak, 0.0)
    summary = {"peak_hour": h, "d_max_km": cfg.d_max_km(), "network_peak": float(T.sum(axis=0).max()),
               "sum_rrh_peaks": float(peak.sum()), "cases": {}}

    for case, K in cfg.K_CASES.items():
        pools = [by_id[q] for q in sets[K]]
        m = len(pools)
        D, ok = P.possible_pools(rrhs, pools, cfg.d_max_km())
        w = T[:, h - 1]
        a = {"delay": P.delay_only(D, ok), "traffic": P.balance(D, ok, w, "traffic"),
             "count": P.balance(D, ok, w, "count"), "maxmg": M.maximise_mg(D, ok, T, pick="load")}
        res = {"K": K, "pools": [p["pool_id"] for p in pools]}
        for alg in ALGOS:
            res[alg] = stats(a[alg], D, T, h, m, office)
            res[alg]["moved_vs_delay"] = int((a[alg] != a["delay"]).sum())
        # one gain for the whole network if everything went to a single pool: the upper bound
        a_mg = M.maximise_mg(D, ok, T, pick="mg")
        res["maxmg_lowest_mg_rule"] = {k: v for k, v in stats(a_mg, D, T, h, m, office).items()
                                     if k in ("network_mg", "load_cv_at_h", "count_min", "count_max", "mean_km")}
        res["one_pool_mg"] = float(peak.sum() / T.sum(axis=0).max())
        # check: one profile for every RRH -> gain exactly 1 whatever the assignment
        res["check_single_profile"] = {
            prof: {alg: M.network_mg(a[alg], P.traffic_matrix(tr.peak_mbph, tr.traffic, force=prof), m) for alg in ALGOS}
            for prof in ("residential", "office")}
        summary["cases"][case] = res

        rows = [{"rrh_id": r["rrh_id"], "traffic": r["traffic"], "peak_mbph": peak[i],
                 **{f"pool_{alg}": pools[a[alg][i]]["pool_id"] if a[alg][i] >= 0 else "UNSERVED" for alg in ALGOS},
                 **{f"d_km_{alg}": round(float(D[i, a[alg][i]]), 3) for alg in ALGOS}}
                for i, r in enumerate(rrhs)]
        pd.DataFrame(rows).to_csv(cfg.P6_DATA / f"assignment_{case}.csv", index=False)
        prow = []
        for j, p in enumerate(pools):
            pr = {"pool_id": p["pool_id"]}
            for alg in ALGOS:
                pr[f"rrhs_{alg}"] = res[alg]["rrh_count"][j]
                pr[f"mg_{alg}"] = res[alg]["mg"][j]
                pr[f"peak_{alg}"] = res[alg]["pool_peak"][j]
                pr[f"office_share_{alg}"] = res[alg]["office_share"][j]
            prow.append(pr)
        pd.DataFrame(prow).to_csv(cfg.P6_DATA / f"pools_{case}.csv", index=False)

    (cfg.P6_DATA / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(f"sum of RRH peaks {summary['sum_rrh_peaks']:,.0f} MBph, network peak {summary['network_peak']:,.0f} MBph")
    for case, res in summary["cases"].items():
        print(f"{case} K={res['K']}: one-pool bound {res['one_pool_mg']:.3f}, check residential/office "
              f"{min(res['check_single_profile']['residential'].values()):.3f}/"
              f"{max(res['check_single_profile']['office'].values()):.3f}; lowest-MG rule: MG {res['maxmg_lowest_mg_rule']['network_mg']:.3f}, "
              f"CV {res['maxmg_lowest_mg_rule']['load_cv_at_h']:.2f}, RRHs/pool {res['maxmg_lowest_mg_rule']['count_min']}-"
              f"{res['maxmg_lowest_mg_rule']['count_max']}")
        for alg in ALGOS:
            s = res[alg]
            print(f"   {alg:7s} MG {s['network_mg']:.3f} (pools {s['mg_mean']:.3f} +- {s['mg_std']:.3f}, "
                  f"{s['mg_min']:.2f}-{s['mg_max']:.2f})  saving {s['saving']:.1%}  mean d {s['mean_km']:.1f} km "
                  f"RTT {s['mean_rtt_us']:.1f} us  CV@{h} {s['load_cv_at_h']:.2f}  RRHs/pool {s['count_min']}-"
                  f"{s['count_max']}  moved {s['moved_vs_delay']}")


if __name__ == "__main__":
    main()
