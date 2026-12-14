"""Shared functions of phase 6 (multiplexing gain). Used by 16_mux_gain.py and 17_p6_figures.py."""
import numpy as np

import p2_lib as P


def pool_mg(a, T, m):
    """Multiplexing gain of every pool (thesis eq. 3.20) over the 24 h of the day.
    Returns (gain, sum of the RRH peaks, pool peak), arrays of length m. An empty pool has gain nan."""
    rrh_peak = T.max(axis=1)
    PL = P.pool_load(a, T, m)
    s = np.array([rrh_peak[a == j].sum() for j in range(m)])
    pk = PL.max(axis=1)
    g = np.divide(s, pk, out=np.full(m, np.nan), where=pk > 0)
    return g, s, pk


def network_mg(a, T, m):
    """Network multiplexing gain (thesis eq. 3.21): sum of all RRH peaks / sum of the pool peaks."""
    _, s, pk = pool_mg(a, T, m)
    return float(s.sum() / pk.sum())


def maximise_mg(D, ok, T, pick="load"):
    """Maximise Multiplexing Gain, simplified version of thesis section 3.3.6 (fig. 3.8).

    1. RRHs with a single possible pool go to it.
    2. Repeat until every RRH is assigned: among the pools that some unassigned RRH can still reach, take
       the pool with the lowest 24 h peak load (pick="load", adopted) or the lowest gain (pick="mg", the
       thesis rule; empty pool = 1); ties -> fewest RRHs. Give it the unassigned RRH that makes its gain
       highest (ties -> nearest RRH). If no RRH raises the gain, the best one is still taken, which is the
       RRH with the least impact, as in the thesis.
    pick="mg" alone sends most RRHs to one pool (the gain of the network tends to its one-pool value), so
    the adopted rule serves the least loaded pool first, which keeps the pools balanced.
    T: RRH x 24 h traffic. Returns pool index per RRH, -1 = unserved (no possible pool).
    """
    n, m = ok.shape
    a = np.full(n, -1)
    peak = T.max(axis=1)
    load = np.zeros((m, T.shape[1]))
    s = np.zeros(m)                       # sum of the RRH peaks of each pool
    cnt = np.zeros(m, int)

    def put(i, j):
        a[i] = j; load[j] += T[i]; s[j] += peak[i]; cnt[j] += 1

    n_opt = ok.sum(axis=1)
    for i in np.flatnonzero(n_opt == 1):
        put(i, int(np.flatnonzero(ok[i])[0]))
    free = (a < 0) & (n_opt > 0)
    while free.any():
        reach = ok[free].any(axis=0)                                     # pools still useful
        g = np.where(load.max(axis=1) > 0, s / np.maximum(load.max(axis=1), 1e-12), 1.0)
        pools = np.flatnonzero(reach)
        key = g if pick == "mg" else load.max(axis=1) / max(peak.max(), 1e-12)
        j = int(pools[np.lexsort((pools, cnt[pools], np.round(key[pools], 9)))[0]])
        cand = np.flatnonzero(free & ok[:, j])
        new_g = (s[j] + peak[cand]) / (load[j] + T[cand]).max(axis=1)
        i = int(cand[np.lexsort((D[cand, j], -np.round(new_g, 9)))[0]])
        put(i, j)
        free[i] = False
    return a
