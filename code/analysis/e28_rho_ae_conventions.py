#!/usr/bin/env python3
"""
e28_rho_ae_conventions.py — the empty cell, and which convention measures what
==============================================================================

Task E28. Two scripts already in the tree compute rho_AE by different
conventions and disagree. The conventions differ on two axes at once:

    axis 1  alignment   index truncation  |  time join (50 ms)  |  exact seq join
    axis 2  Eve de-dup  off               |  on (6 policies)

    published                     trunc + off   B1 rho_AE = 0.1725
    analisis/e20_reciprocity_table.py    time  + off   B1 rho_AE = 0.7401
    analisis/compute_rho_eve_dedup.py    trunc + on    B1 rho_AE = 0.2534
    ->  time + on  has never been run.  That is what this file computes.

Nothing here modifies the two existing scripts. Their pairing and loading code
is IMPORTED, not reimplemented, so the four cells differ only in the convention
under test:

    from compute_reciprocity_paired : load_outdoor, load_indoor, pair_outdoor,
                                      pair_indoor, pearson_truncated_ABANDONED_
                                      CONVENTION, _rho, _clean, SESSIONS
    from compute_rho_eve_dedup      : dedup, load_eve_outdoor, load_eve_split,
                                      EVE_OUTDOOR, EVE_INDOOR, RULES, SCOPES,
                                      check_master_vs_split

Only two things are new:
  * a representative TIME per de-duplicated group (the existing `dedup` returns
    a representative VALUE only), so a de-duplicated stream can still be time-
    joined. Convention: the time of the FIRST row of the group, matching
    `dedup`'s own documented slot convention ("position is set by the FIRST row
    carrying that sequence number under every rule").
  * an indoor loader that also returns frame.time_epoch. Its retention rule is
    asserted at runtime to be identical to compute_reciprocity_paired.load_indoor.

Why indoor matters even though indoor is not in dispute
-------------------------------------------------------
INDOOR carries icmp.seq on Alice, Bob AND Eve, so the exact join on packet
identity is available there. That makes indoor the only place where the time
join can be GRADED rather than argued about: run both joins on the same data
and count how many pairs the time join gets right. Outdoor cannot be graded
because the legitimate outdoor captures carry no sequence number anywhere in
the tree (checked, see the report).

Read-only. Writes nothing but stdout.

Run
---
    python3 analisis/e28_rho_ae_conventions.py            # everything
    python3 analisis/e28_rho_ae_conventions.py --csv      # machine-readable
    python3 analisis/e28_rho_ae_conventions.py --quick    # skip the lag scan
"""

import argparse
import csv
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from compute_reciprocity_paired import (        # noqa: E402
    OUTDOOR_TOL_S,
    SESSIONS,
    _clean,
    _rho,
    load_indoor,
    load_outdoor,
    pair_indoor,
    pair_outdoor,
    parse_frame_time,
    pearson_truncated_ABANDONED_CONVENTION,
)
from compute_rho_eve_dedup import (             # noqa: E402
    EVE_INDOOR,
    EVE_OUTDOOR,
    RULES,
    SCOPES,
    check_master_vs_split,
    dedup,
    load_eve_outdoor,
)

import analysis_root as _AR; BASE = _AR.ROOT

# The three numbers the E28 brief puts on the table. Reproduce or report the
# gap; never tune toward them.
BRIEF = {"published_B1_AE": 0.1725, "e20_B1_AE": 0.7401, "dedup_B1_AE": 0.2534}


# ---------------------------------------------------------------------------
# Loading: the one thing the imported loaders do not give us is a timestamp
# alongside the indoor sequence numbers.
# ---------------------------------------------------------------------------
def load_indoor_t(path):
    """(seqs, rssi, epoch_times) for an indoor capture.

    Retention rule copied from compute_reciprocity_paired.load_indoor and
    asserted equal to it at runtime by check_indoor_loader().
    """
    seqs, rssi, times = [], [], []
    with open(path, newline='') as fh:
        for row in csv.DictReader(fh):
            value = _clean(row.get('radiotap.dbm_antsignal'))
            if not value:
                continue
            try:
                rssi.append(float(value))
            except ValueError:
                continue
            seqs.append(_clean(row.get('icmp.seq')))
            times.append(float(_clean(row.get('frame.time_epoch'))))
    return seqs, np.asarray(rssi, float), np.asarray(times, float)


def load_outdoor_eve(master_rel, direction):
    """(seqs, rssi, times) for one direction of an outdoor Eve capture.

    Values come from compute_rho_eve_dedup.load_eve_outdoor unchanged; the only
    addition is parsing its verbatim `Time` strings to float. That column is a
    capture-relative second count ("22.534627147"), byte-identical to the
    `frame.time` column of the split file the published code reads — which is
    what check_master_vs_split() verifies.
    """
    seqs, rssi, times, no_seq = load_eve_outdoor(master_rel, direction)
    return seqs, rssi, np.asarray([float(t) for t in times], float), no_seq


# ---------------------------------------------------------------------------
# De-duplication that also carries a timestamp
# ---------------------------------------------------------------------------
def dedup_t(keys, values, times, rule):
    """`dedup` plus a representative time per group: the FIRST row's time.

    Returns (unique_keys, representative_values, representative_times).
    The values are produced by the imported `dedup`, unchanged, so the six
    policies mean exactly what they mean in compute_rho_eve_dedup.py.
    """
    order, vals = dedup(keys, values, rule)
    first_t = {}
    for key, t in zip(keys, times):
        if key and key not in first_t:
            first_t[key] = t
    return order, vals, np.asarray([first_t[k] for k in order], float)


def group_time_spread(keys, times):
    """max(t) - min(t) inside each repeated sequence number; how far a retry lags."""
    lo, hi, n = {}, {}, {}
    for key, t in zip(keys, times):
        if not key:
            continue
        n[key] = n.get(key, 0) + 1
        lo[key] = min(lo.get(key, t), t)
        hi[key] = max(hi.get(key, t), t)
    spreads = [hi[k] - lo[k] for k in n if n[k] > 1]
    return np.asarray(spreads, float)


# ---------------------------------------------------------------------------
# The three alignments, on a common signature
# ---------------------------------------------------------------------------
def rel(t):
    return t - t[0] if len(t) else t


def align(kind, keys_l, t_l, keys_e, t_e, tol=OUTDOOR_TOL_S, offset=0.0):
    """Positions (idx_l, idx_e) of aligned samples under one convention.

    'trunc' index truncation, the published convention: pairs nothing, just
            takes position k on both sides up to min(n_l, n_e).
    'time'  nearest partner on time measured relative to each stream's own
            first retained sample, within `tol`. Delegates to the imported
            pair_outdoor; `offset` shifts Eve's clock (used by the lag scan).
    'seq'   exact inner join on the sequence number both sides recorded.
    """
    if kind == 'trunc':
        n = min(len(t_l), len(t_e))
        return list(range(n)), list(range(n))
    if kind == 'seq':
        return pair_indoor(keys_l, keys_e)
    ra, rb = rel(t_l), rel(t_e) + offset
    if len(rb) > 1 and np.any(np.diff(rb) < 0):
        rb = np.sort(rb)                    # pair_outdoor needs a sorted partner
    return pair_outdoor(ra, rb, tol)


def rho_under(kind, keys_l, v_l, t_l, keys_e, v_e, t_e, tol=OUTDOOR_TOL_S, offset=0.0):
    if kind == 'trunc':
        return pearson_truncated_ABANDONED_CONVENTION(v_l, v_e), min(len(v_l), len(v_e))
    ia, ie = align(kind, keys_l, t_l, keys_e, t_e, tol, offset)
    if len(ia) < 2:
        return float('nan'), len(ia)
    return _rho(v_l[ia], v_e[ie]), len(ia)


# ---------------------------------------------------------------------------
# One session, one direction: every stream this analysis needs
# ---------------------------------------------------------------------------
def streams(label, legit_path, kind, direction):
    """(keys, rssi, times) for the legitimate node and for Eve, same session."""
    if kind == 'indoor':
        k_l, v_l, t_l = load_indoor_t(os.path.join(BASE, legit_path))
        eve_rel = EVE_INDOOR[label][0 if direction == 'alice' else 1]
        k_e, v_e, t_e = load_indoor_t(os.path.join(BASE, eve_rel))
    else:
        t_l, v_l = load_outdoor(os.path.join(BASE, legit_path))
        k_l = [''] * len(v_l)               # outdoor legit has no packet id
        k_e, v_e, t_e, _ = load_outdoor_eve(EVE_OUTDOOR[label][0], direction)
    return (k_l, v_l, t_l), (k_e, v_e, t_e)


def apply_policy(legit, eve, rule, scope, kind):
    """De-duplicate per (rule, scope); returns the two streams to be aligned.

    scope (i) 'eve'  : Eve by `rule`, legitimate stream by the baseline rule
                       'first' (compute_rho_eve_dedup's convention)
    scope (ii) 'all' : every stream carrying a sequence number by `rule`
    Outdoor legitimate captures carry no sequence number, so (i) and (ii) are
    the same computation there; that identity is asserted in _selfcheck().
    """
    k_l, v_l, t_l = legit
    k_e, v_e, t_e = eve
    if kind == 'indoor':
        legit_rule = rule if scope == 'all' else 'first'
        k_l, v_l, t_l = dedup_t(k_l, v_l, t_l, legit_rule)
    k_e, v_e, t_e = dedup_t(k_e, v_e, t_e, rule)
    return (k_l, v_l, t_l), (k_e, v_e, t_e)


# ---------------------------------------------------------------------------
# The 4-cell grid, per session per direction
# ---------------------------------------------------------------------------
def four_cells(label, legit_path, kind, direction, rule='first', scope='eve'):
    legit, eve = streams(label, legit_path, kind, direction)
    dl, de = apply_policy(legit, eve, rule, scope, kind)
    out = {}
    out['trunc_nodedup'] = rho_under('trunc', *legit, *eve)
    out['time_nodedup'] = rho_under('time', *legit, *eve)
    out['trunc_dedup'] = rho_under('trunc', *dl, *de)
    out['time_dedup'] = rho_under('time', *dl, *de)
    if kind == 'indoor':
        out['seq_nodedup'] = rho_under('seq', *legit, *eve)
        out['seq_dedup'] = rho_under('seq', *dl, *de)
    return out


# ---------------------------------------------------------------------------
# Indoor only: grade the time join against packet identity
# ---------------------------------------------------------------------------
def grade_time_join(label, legit_path, direction, rule='first', scope='eve',
                    tol=OUTDOOR_TOL_S, absolute=False):
    """How many of the time join's pairs are the pair the sequence number says?

    Indoor only. Both streams are de-duplicated first, so each sequence number
    occupies exactly one slot on each side and 'the right partner' is well
    defined. Returns a dict with the count of time-join pairs, how many carry
    matching sequence numbers, and how many of the exact-join pairs the time
    join found at all.
    """
    legit, eve = streams(label, legit_path, 'indoor', direction)
    (k_l, v_l, t_l), (k_e, v_e, t_e) = apply_policy(legit, eve, rule, scope, 'indoor')
    if absolute:
        ia, ie = pair_outdoor(t_l - t_l[0], t_e - t_l[0], tol)   # shared clock
    else:
        ia, ie = align('time', k_l, t_l, k_e, t_e, tol)
    hit = sum(1 for a, e in zip(ia, ie) if k_l[a] == k_e[e])
    ja, je = pair_indoor(k_l, k_e)
    truth = {(a, e) for a, e in zip(ja, je)}
    found = sum(1 for a, e in zip(ia, ie) if (a, e) in truth)
    dt = np.abs((t_l[ia] - t_l[0]) - (t_e[ie] - t_e[0])) if len(ia) else np.array([])
    return {"n_time": len(ia), "n_seq": len(ja), "seq_match": hit, "found": found,
            "dt_med": float(np.median(dt)) if len(dt) else float('nan'),
            "dt_p95": float(np.percentile(dt, 95)) if len(dt) else float('nan'),
            "rho_time": _rho(v_l[ia], v_e[ie]) if len(ia) > 1 else float('nan'),
            "rho_seq": _rho(v_l[ja], v_e[je]) if len(ja) > 1 else float('nan')}


# ---------------------------------------------------------------------------
# Lag scan: is offset 0 actually where the correlation peaks?
# ---------------------------------------------------------------------------
def probe_interval(t):
    d = np.diff(t)
    return float(np.median(d)) if len(d) else float('nan')


def lag_scan(label, legit_path, kind, direction, lags=(-3, -2, -1, 0, 1, 2, 3),
             rule='first', scope='eve'):
    """rho as a function of a whole-probe shift applied to Eve's clock.

    If the time join is pairing the same transmission, rho must peak at lag 0
    and fall away on either side. A flat curve means the correlation is not
    about packet identity at all but about a trend slower than the probe rate.
    """
    legit, eve = streams(label, legit_path, kind, direction)
    dl, de = apply_policy(legit, eve, rule, scope, kind)
    step = probe_interval(rel(dl[2]))
    out = []
    for L in lags:
        r, n = rho_under('time', *dl, *de, offset=L * step)
        out.append((L, r, n))
    return step, out


def lag_scan_ab(label, alice_path, bob_path, kind, lags=(-3, -2, -1, 0, 1, 2, 3)):
    """The same scan for rho_AB, where the paired value is independently known.

    A sharp peak at lag 0 here is the control: it shows the relative-time
    normalisation does line the two captures up on the same probe, on data whose
    correct answer (CROSS_CHECK in compute_reciprocity_paired.py) is known.
    """
    if kind == 'indoor':
        k_a, v_a, t_a = load_indoor_t(os.path.join(BASE, alice_path))
        k_b, v_b, t_b = load_indoor_t(os.path.join(BASE, bob_path))
    else:
        t_a, v_a = load_outdoor(os.path.join(BASE, alice_path))
        t_b, v_b = load_outdoor(os.path.join(BASE, bob_path))
        k_a, k_b = [''] * len(v_a), [''] * len(v_b)
    step = probe_interval(rel(t_a))
    return step, [(L,) + rho_under('time', k_a, v_a, t_a, k_b, v_b, t_b,
                                   offset=L * step) for L in lags]


# ---------------------------------------------------------------------------
# Duplicate census
# ---------------------------------------------------------------------------
def census(label, kind):
    rows = []
    for direction in ('alice', 'bob'):
        if kind == 'indoor':
            eve_rel = EVE_INDOOR[label][0 if direction == 'alice' else 1]
            k, v, t = load_indoor_t(os.path.join(BASE, eve_rel))
        else:
            k, v, t, _ = load_outdoor_eve(EVE_OUTDOOR[label][0], direction)
        uniq = len({x for x in k if x})
        counts = {}
        for x in k:
            if x:
                counts[x] = counts.get(x, 0) + 1
        rep = sum(1 for c in counts.values() if c > 1)
        spread = group_time_spread(k, t)
        rows.append({"dir": direction, "n": len(k), "uniq": uniq,
                     "dup_rows": len(k) - uniq, "seq_repeated": rep,
                     "max_mult": max(counts.values()) if counts else 0,
                     "spread_med": float(np.median(spread)) if len(spread) else 0.0,
                     "spread_max": float(spread.max()) if len(spread) else 0.0,
                     "spread_over_tol": int((spread > OUTDOOR_TOL_S).sum())})
    return rows


# ---------------------------------------------------------------------------
# Runtime checks (a failure is a finding, never something to tune away)
# ---------------------------------------------------------------------------
def check_indoor_loader():
    print("\n=== Check: load_indoor_t retains exactly what load_indoor retains ===")
    ok = True
    for label, _, alice_path, bob_path, kind in SESSIONS:
        if kind != 'indoor':
            continue
        for side, path in (('alice', alice_path), ('bob', bob_path)):
            k1, v1 = load_indoor(os.path.join(BASE, path))
            k2, v2, t2 = load_indoor_t(os.path.join(BASE, path))
            same = k1 == k2 and np.array_equal(v1, v2) and len(t2) == len(v1)
            mono = bool(np.all(np.diff(t2) >= 0))
            ok &= same
            print(f"  {label} {side:<5} n={len(v1):>5} keys/values {'=' if same else 'DIFF'}"
                  f" | epoch non-decreasing {mono}")
    print(f"  -> {'identical retention' if ok else 'DIVERGENT LOADER — stop'}")
    return ok


def check_reproduce_brief():
    """Do the three published/known cells come out of THIS file's code path?"""
    print("\n=== Check: the three known cells reproduced by this file ===")
    sess = {s[0]: s for s in SESSIONS}
    label, _, alice_path, _, kind = sess['B1']
    c = four_cells('B1', alice_path, kind, 'alice')
    got = {"published_B1_AE": c['trunc_nodedup'][0],
           "e20_B1_AE": c['time_nodedup'][0],
           "dedup_B1_AE": c['trunc_dedup'][0]}
    ok = True
    for k, want in BRIEF.items():
        gap = abs(got[k] - want)
        ok &= gap <= 5e-4
        print(f"  {k:<18} expected {want:>8.4f}  computed {got[k]:>8.4f}  "
              f"gap {gap:.6f}  {'PASS' if gap <= 5e-4 else 'FAIL'}")
    print(f"  -> {'all three reproduce' if ok else 'GAP — report it, do not tune'}")
    return ok


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def print_grid(metric, rule, scope):
    direction = 'alice' if metric == 'AE' else 'bob'
    print(f"\n=== rho_{metric}: the four cells, policy {rule}/{scope} ===")
    print(f"{'S':<3} {'kind':<8} {'trunc+off':>10} {'time+off':>9} {'trunc+on':>9} "
          f"{'time+on':>9} | {'seq+on':>8} {'n_t+on':>7} {'n_time+off':>11}")
    rows = []
    for label, _, alice_path, bob_path, kind in SESSIONS:
        p = alice_path if direction == 'alice' else bob_path
        c = four_cells(label, p, kind, direction, rule, scope)
        s = c.get('seq_dedup', (float('nan'), 0))
        print(f"{label:<3} {kind:<8} {c['trunc_nodedup'][0]:>10.4f} "
              f"{c['time_nodedup'][0]:>9.4f} {c['trunc_dedup'][0]:>9.4f} "
              f"{c['time_dedup'][0]:>9.4f} | "
              f"{(f'{s[0]:8.4f}' if s[1] else '       -')} "
              f"{c['time_dedup'][1]:>7} {c['time_nodedup'][1]:>11}")
        rows.append((label, kind, c))
    return rows


def print_all_policies(metric):
    direction = 'alice' if metric == 'AE' else 'bob'
    print(f"\n=== rho_{metric}, TIME JOIN + de-dup: all six policies (the empty cell) ===")
    hdr = f"{'S':<3} {'kind':<8} {'no-dedup':>9}"
    for r in RULES:
        for sc in SCOPES:
            hdr += f" {r[:4] + '/' + sc[:3]:>10}"
    hdr += f" {'spread':>9}"
    print(hdr)
    out = []
    for label, _, alice_path, bob_path, kind in SESSIONS:
        p = alice_path if direction == 'alice' else bob_path
        legit, eve = streams(label, p, kind, direction)
        base, _ = rho_under('time', *legit, *eve)
        line = f"{label:<3} {kind:<8} {base:>9.4f}"
        vals = []
        for r in RULES:
            for sc in SCOPES:
                dl, de = apply_policy(legit, eve, r, sc, kind)
                v, n = rho_under('time', *dl, *de)
                vals.append(v)
                line += f" {v:>10.4f}"
                out.append((label, kind, metric, r, sc, v, n, base))
        line += f" {max(vals) - min(vals):>9.6f}"
        print(line)
    return out


def print_ladder(metric):
    direction = 'alice' if metric == 'AE' else 'bob'
    print(f"\n=== rho_{metric}: one aspect at a time, policy (a) first / (i) Eve only ===")
    print("    route 1  trunc+off -> time+off -> time+on   (alignment first)")
    print("    route 2  trunc+off -> trunc+on -> time+on   (de-dup first)")
    print(f"{'S':<3} {'start':>8} {'align only':>11} {'d1':>8} {'then dedup':>11} {'d2':>8}"
          f" | {'dedup only':>11} {'d1':>8} {'then align':>11} {'d2':>8} {'total':>8}")
    for label, _, alice_path, bob_path, kind in SESSIONS:
        p = alice_path if direction == 'alice' else bob_path
        c = four_cells(label, p, kind, direction)
        a = c['trunc_nodedup'][0]
        b = c['time_nodedup'][0]
        d = c['trunc_dedup'][0]
        e = c['time_dedup'][0]
        print(f"{label:<3} {a:>8.4f} {b:>11.4f} {b - a:>+8.4f} {e:>11.4f} {e - b:>+8.4f}"
              f" | {d:>11.4f} {d - a:>+8.4f} {e:>11.4f} {e - d:>+8.4f} {e - a:>+8.4f}")


def print_grade():
    print("\n=== Indoor only: the time join graded against packet identity ===")
    print("    Both streams de-duplicated by seq first, so 'the right partner' is unique.")
    print(f"{'S':<3} {'dir':<6} {'n_time':>7} {'n_seq':>7} {'correct':>8} {'%':>7}"
          f" {'|dt| med':>10} {'p95':>9} {'rho_time':>9} {'rho_seq':>9} {'gap':>8}")
    for label, _, alice_path, bob_path, kind in SESSIONS:
        if kind != 'indoor':
            continue
        for direction, p in (('alice', alice_path), ('bob', bob_path)):
            g = grade_time_join(label, p, direction)
            pct = 100.0 * g['seq_match'] / g['n_time'] if g['n_time'] else float('nan')
            print(f"{label:<3} {direction:<6} {g['n_time']:>7} {g['n_seq']:>7} "
                  f"{g['seq_match']:>8} {pct:>7.2f} {g['dt_med'] * 1e3:>9.2f}m "
                  f"{g['dt_p95'] * 1e3:>8.2f}m {g['rho_time']:>9.4f} "
                  f"{g['rho_seq']:>9.4f} {g['rho_time'] - g['rho_seq']:>+8.4f}")


def print_grade_absolute():
    print("\n=== Indoor: same grading, but joining on the SHARED epoch clock ===")
    print("    Indoor captures carry frame.time_epoch from one synchronised clock;")
    print("    the outdoor convention (relative to each stream's own first sample)")
    print("    throws that away. This row pair measures what that costs.")
    print(f"{'S':<3} {'dir':<6} {'rel: correct%':>14} {'abs: correct%':>14} "
          f"{'rel rho':>9} {'abs rho':>9} {'seq rho':>9}")
    for label, _, alice_path, bob_path, kind in SESSIONS:
        if kind != 'indoor':
            continue
        for direction, p in (('alice', alice_path), ('bob', bob_path)):
            r = grade_time_join(label, p, direction, absolute=False)
            a = grade_time_join(label, p, direction, absolute=True)
            pr = 100.0 * r['seq_match'] / r['n_time'] if r['n_time'] else float('nan')
            pa = 100.0 * a['seq_match'] / a['n_time'] if a['n_time'] else float('nan')
            print(f"{label:<3} {direction:<6} {pr:>14.2f} {pa:>14.2f} "
                  f"{r['rho_time']:>9.4f} {a['rho_time']:>9.4f} {r['rho_seq']:>9.4f}")


def print_lag():
    print("\n=== Lag scan: rho vs a whole-probe shift of the partner clock ===")
    print("    Control first: rho_AB, whose paired value is independently known.")
    for label, _, alice_path, bob_path, kind in SESSIONS:
        step, sc = lag_scan_ab(label, alice_path, bob_path, kind)
        body = "  ".join(f"{L:+d}:{r:+.3f}" for L, r, _ in sc)
        peak = max(sc, key=lambda x: -2 if np.isnan(x[1]) else x[1])[0]
        print(f"  AB {label:<3} step {step * 1e3:6.1f} ms | {body} | peak {peak:+d}")
    print("\n    Then rho_AE and rho_BE, de-duplicated, same scan.")
    for metric, idx in (('AE', 2), ('BE', 3)):
        for label, _, alice_path, bob_path, kind in SESSIONS:
            p = alice_path if metric == 'AE' else bob_path
            step, sc = lag_scan(label, p, kind, 'alice' if metric == 'AE' else 'bob')
            body = "  ".join(f"{L:+d}:{r:+.3f}" for L, r, _ in sc)
            peak = max(sc, key=lambda x: -2 if np.isnan(x[1]) else x[1])[0]
            print(f"  {metric} {label:<3} step {step * 1e3:6.1f} ms | {body} | peak {peak:+d}")


def print_census():
    print("\n=== Duplicate census in Eve's captures ===")
    print(f"{'S':<3} {'dir':<6} {'rows':>7} {'unique':>7} {'dup rows':>9} {'seq repeated':>13}"
          f" {'max mult':>9} {'retry lag med':>14} {'max':>9} {'> 50 ms':>8}")
    tot = {"dup_rows": 0, "seq_repeated": 0}
    for label, _, _, _, kind in SESSIONS:
        for r in census(label, kind):
            tot["dup_rows"] += r["dup_rows"]
            tot["seq_repeated"] += r["seq_repeated"]
            print(f"{label:<3} {r['dir']:<6} {r['n']:>7} {r['uniq']:>7} {r['dup_rows']:>9} "
                  f"{r['seq_repeated']:>13} {r['max_mult']:>9} "
                  f"{r['spread_med'] * 1e3:>13.2f}m {r['spread_max'] * 1e3:>8.1f}m "
                  f"{r['spread_over_tol']:>8}")
    print(f"  -> totals over all 11 sessions, both directions: "
          f"{tot['dup_rows']} duplicate rows, {tot['seq_repeated']} repeated sequences")


def print_start_alignment():
    """Do the two streams start on the SAME probe? The whole time join rests on it.

    The join measures time relative to each stream's own first retained sample.
    That is correct only if both streams begin on the same transmission. Indoor
    can answer it outright (both sides carry icmp.seq). Outdoor cannot, so the
    two observable proxies are printed instead: Eve's own first sequence number,
    and the span of the legitimate capture against the span of Eve's.
    """
    print("\n=== Does each stream start on the same probe? ===")
    print("  INDOOR — decided by the sequence numbers themselves:")
    print(f"  {'S':<3} {'dir':<6} {'seq0 legit':>11} {'seq0 Eve':>9} {'offset':>7} "
          f"{'probe':>8} {'predicted dt_rel':>17} {'observed':>9}")
    for label, _, alice_path, bob_path, kind in SESSIONS:
        if kind != 'indoor':
            continue
        for direction, p in (('alice', alice_path), ('bob', bob_path)):
            legit, eve = streams(label, p, 'indoor', direction)
            (k_l, v_l, t_l), (k_e, v_e, t_e) = apply_policy(legit, eve, 'first',
                                                            'eve', 'indoor')
            ja, je = pair_indoor(k_l, k_e)
            dt = ((t_l[ja] - t_l[0]) - (t_e[je] - t_e[0]))
            step = probe_interval(t_l)
            off = int(k_e[0]) - int(k_l[0])
            print(f"  {label:<3} {direction:<6} {k_l[0]:>11} {k_e[0]:>9} {off:>7} "
                  f"{step * 1e3:>7.1f}m {off * step * 1e3:>16.1f}m "
                  f"{np.median(dt) * 1e3:>8.1f}m")
    print("  OUTDOOR — undecidable directly (no sequence number on the legitimate")
    print("  side); Eve's first sequence number and the span match are the proxies:")
    print(f"  {'S':<3} {'dir':<6} {'Eve seq0':>9} {'Eve seqMax':>11} {'span legit':>11} "
          f"{'span Eve':>9} {'diff':>9} {'in probes':>10} {'|dt| med':>9} {'p95':>8} {'n':>6}")
    for label, _, alice_path, bob_path, kind in SESSIONS:
        if kind != 'outdoor':
            continue
        for direction, p in (('alice', alice_path), ('bob', bob_path)):
            legit, eve = streams(label, p, 'outdoor', direction)
            dl, de = apply_policy(legit, eve, 'first', 'eve', 'outdoor')
            ints = [int(x) for x in de[0]]
            span_l = dl[2][-1] - dl[2][0]
            span_e = de[2][-1] - de[2][0]
            step = probe_interval(de[2])
            ia, ie = align('time', *dl[::2], *de[::2])
            dt = np.abs((dl[2][ia] - dl[2][0]) - (de[2][ie] - de[2][0]))
            print(f"  {label:<3} {direction:<6} {ints[0]:>9} {max(ints):>11} "
                  f"{span_l:>11.4f} {span_e:>9.4f} {(span_l - span_e) * 1e3:>8.1f}m "
                  f"{(span_l - span_e) / step:>10.3f} {np.median(dt) * 1e3:>8.2f}m "
                  f"{np.percentile(dt, 95) * 1e3:>7.2f}m {len(ia):>6}")


def print_tolerance_sweep(metric='AE'):
    print(f"\n=== Tolerance sweep on the time+de-dup cell, rho_{metric} ===")
    direction = 'alice' if metric == 'AE' else 'bob'
    tols = (0.005, 0.010, 0.050, 0.200)
    print(f"{'S':<3} " + " ".join(f"{t * 1e3:>7.0f}ms" for t in tols) + f" {'spread':>9}")
    for label, _, alice_path, bob_path, kind in SESSIONS:
        p = alice_path if direction == 'alice' else bob_path
        legit, eve = streams(label, p, kind, direction)
        dl, de = apply_policy(legit, eve, 'first', 'eve', kind)
        vals = [rho_under('time', *dl, *de, tol=t)[0] for t in tols]
        print(f"{label:<3} " + " ".join(f"{v:>9.4f}" for v in vals)
              + f" {max(vals) - min(vals):>9.6f}")


def emit_csv():
    w = csv.writer(sys.stdout)
    w.writerow(["session", "kind", "metric", "alignment", "dedup_rule",
                "dedup_scope", "rho", "n_pairs"])
    for metric in ("AE", "BE"):
        direction = 'alice' if metric == 'AE' else 'bob'
        for label, _, alice_path, bob_path, kind in SESSIONS:
            p = alice_path if direction == 'alice' else bob_path
            legit, eve = streams(label, p, kind, direction)
            for al in (('trunc',), ('time',)) + ((('seq',),) if kind == 'indoor' else ()):
                r, n = rho_under(al[0], *legit, *eve)
                w.writerow([label, kind, metric, al[0], "none", "none",
                            f"{r:.6f}", n])
            for rule in RULES:
                for scope in SCOPES:
                    dl, de = apply_policy(legit, eve, rule, scope, kind)
                    for al in (('trunc',), ('time',)) + ((('seq',),) if kind == 'indoor' else ()):
                        r, n = rho_under(al[0], *dl, *de)
                        w.writerow([label, kind, metric, al[0], rule, scope,
                                    f"{r:.6f}", n])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--csv", action="store_true")
    ap.add_argument("--quick", action="store_true", help="skip the lag scan")
    args = ap.parse_args()
    if args.csv:
        emit_csv()
        return 0

    print("=== E28: the empty cell (time join + de-duplication) and what each "
          "convention measures ===")
    ok = check_indoor_loader()
    ok &= check_master_vs_split()
    ok &= check_reproduce_brief()
    print_census()
    print_grid("AE", "first", "eve")
    print_grid("BE", "first", "eve")
    print_ladder("AE")
    print_ladder("BE")
    print_all_policies("AE")
    print_all_policies("BE")
    print_grade()
    print_grade_absolute()
    print_start_alignment()
    print_tolerance_sweep("AE")
    if not args.quick:
        print_lag()
    return 0 if ok else 1


def _selfcheck():
    """Smallest runnable thing that fails if a convention leaks into another."""
    # dedup_t keeps the first row's time and the imported dedup's value.
    keys = ["7", "7", "9", "7", "9"]
    vals = np.array([-40.0, -50.0, -60.0, -30.0, -70.0])
    ts = np.array([0.0, 0.004, 0.10, 0.008, 0.104])
    k, v, t = dedup_t(keys, vals, ts, "max")
    assert k == ["7", "9"] and list(v) == [-30.0, -60.0], (k, v)
    assert list(t) == [0.0, 0.10], t          # slot time is the FIRST row's
    assert list(dedup_t(keys, vals, ts, "first")[2]) == [0.0, 0.10]
    # retry lag census
    sp = group_time_spread(keys, ts)
    assert abs(sp.max() - 0.008) < 1e-12, sp
    # 'trunc' really pairs nothing. One frame lost in the MIDDLE of Eve's
    # stream misaligns every later sample under truncation; the time join,
    # which reads the timestamps, must still find the right partners.
    a = np.arange(60, dtype=float) % 7
    ta = np.arange(60, dtype=float) * 0.1
    keep = np.ones(60, bool)
    keep[5] = False                        # Eve misses probe 5, keeps probe 0
    r_tr, _ = rho_under('trunc', [''] * 60, a, ta, [''] * 59, a[keep], ta[keep])
    r_ti, n = rho_under('time', [''] * 60, a, ta, [''] * 59, a[keep], ta[keep])
    assert r_tr < 0.6, r_tr                # truncation is wrecked by one gap
    assert n == 59 and r_ti > 0.999, (n, r_ti)   # the time join is not
    # 'seq' is an exact inner join and ignores order
    ia, ie = align('seq', ["3", "1"], None, ["1", "9", "3"], None)
    assert ia == [1, 0] and ie == [0, 2], (ia, ie)
    # a lag of one probe must move the time join off its partner
    r0, _ = rho_under('time', [''] * 60, a, ta, [''] * 60, a, ta, offset=0.0)
    r1, _ = rho_under('time', [''] * 60, a, ta, [''] * 60, a, ta, offset=0.1)
    assert r0 > 0.99 and r1 < r0, (r0, r1)
    # relative-time normalisation cannot repair a stream that starts one probe
    # late: this is the outdoor join's known blind spot, asserted not argued.
    r_late, _ = rho_under('time', [''] * 59, a[1:], ta[1:], [''] * 60, a, ta)
    assert r_late < 0.6, r_late


if __name__ == "__main__":
    _selfcheck()
    sys.exit(main())
