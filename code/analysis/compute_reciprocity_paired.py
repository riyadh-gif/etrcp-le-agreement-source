#!/usr/bin/env python3
"""
compute_reciprocity_paired.py — rho_AB over *paired* samples (E18)
==================================================================

Why this script exists
----------------------
The published rho_AB numbers (Table 6, Table 21, Figure 4) come from
`pearson_truncated()` in `analisis/compute_reciprocity.py` and
`analisis/compute_reciprocity_indoor.py`. That function truncates both traces
to `min(len(a), len(b))` and correlates over **array index**. Array index is
not a physical pairing: sample k of Alice's capture and sample k of Bob's
capture are the same probe exchange only while neither side has lost a frame.
One loss shifts every later sample by one and the correlation collapses.

Section III-A1 of the manuscript argues that index alignment is wrong and then
quotes the unpaired range while calling it "over the paired traces". This
script makes the two conventions reproducible side by side instead of asserted:
the abandoned index convention is kept below under an unmistakable name, and
the paired convention is implemented next to it.

Pairing convention
------------------
INDOOR (C, D, E, F): exact inner join on `icmp.seq`. Each ping exchange carries
    one sequence number; Alice's capture holds the echo *reply* it received
    (icmp.type 0) and Bob's capture holds the echo *request* it received
    (icmp.type 8), so a shared `icmp.seq` is the same round-trip exchange.
    A sequence number can repeat within one capture (802.11 retries reaching
    the sniffer twice). The convention is FIRST occurrence per side; the
    alternative is last occurrence; `--sweep` recomputes both so the size of
    that choice is measured rather than asserted.

OUTDOOR (A1..A3, B1..B4): join on capture time measured **relative to each
    node's own first retained sample**, nearest partner, tolerance 50 ms.
    Absolute timestamps are unusable: Alice's outdoor capture is stamped
    "Sep 18, 2025 ... WIB" and Bob's "Oct  3, 2025 ... BST" — the two captures
    of one 120 s session carry wall clocks two weeks and two time zones apart,
    so only elapsed time within each capture is meaningful. The probe interval
    is ~103 ms, so a 50 ms window is half the spacing and cannot reach the
    neighbouring probe. `--sweep` shows the tolerance is not load-bearing.

H-CAP selection
---------------
A sample at position `i` in a node's retained stream belongs to block `i // 50`
(H-CAP block size 50). Block verdicts are read from
`hasil/harvest/<scenario>/{alice,bob}_hcap_statelog.csv`
(`block_idx,state`, state in STATIC / DYNAMIC / BYPASS / DROP).
A paired sample survives post-H-CAP only when NEITHER side's block is DROP.

The position-to-block mapping assumes the retained stream here is the same
stream the pipeline fed H-CAP. That is checked at runtime, not assumed: for
every session the count of retained samples is compared with the row count of
`<scenario>/{alice,bob}_hcap_output.csv` and a mismatch is reported.

Data read (read-only; `files/` is irreplaceable field data)
-----------------------------------------------------------
  files/RSSI_ITS_{AULIA,MITA}_preprocessed/{Alice,Bob}/*.csv
        fields: wlan_radio.signal_dbm, frame.time
  files/indoor/*/{Alice,Bob}/*_{sender,receiver}.csv
        fields: radiotap.dbm_antsignal, icmp.seq
  hasil/harvest/<scenario>/{alice,bob}_hcap_statelog.csv
  hasil/harvest/<scenario>/{alice,bob}_hcap_output.csv   (row count only)

Bob's outdoor traces are present in the local `files/` tree, so no SSH to Bob
is needed and the script runs offline.

Run
---
    python3 analisis/compute_reciprocity_paired.py           # table + cross-check
    python3 analisis/compute_reciprocity_paired.py --sweep   # + tolerance sweep

Exit status is non-zero if any session misses its independently known paired
value by more than 0.002, or if any block-mapping check fails.
"""

import argparse
import csv
import datetime
import os
import sys

import numpy as np
from scipy.stats import pearsonr

import analysis_root as _AR; BASE = _AR.ROOT  # project-shaped root, see analysis_root.py
HARVEST = os.path.join(BASE, "hasil", "harvest")

HCAP_BLOCK = 50          # samples per H-CAP block
OUTDOOR_TOL_S = 0.050    # 50 ms
CROSS_CHECK_TOL = 0.002  # allowed gap to the independently known paired values

# Paired rho values known from two earlier independent computations. The script
# must reproduce these; a gap is a finding to report, never something to tune away.
CROSS_CHECK = {
    "A1": 0.798, "A2": 0.9865, "A3": 0.9901,
    "B1": 0.9924, "B2": 0.9697, "B3": 0.9489, "B4": 0.9427,
    "C": 0.763, "D": 0.9805, "E": 0.9191, "F": 0.684,
}

# label -> (scenario key used by run_pipeline_mr.py, alice file, bob file, kind)
# Paths copied from run_pipeline_mr.py DATASETS.
SESSIONS = [
    ("A1", "AULIA_S1", "files/RSSI_ITS_AULIA_preprocessed/Alice/skenario1_aul_itsjet.csv",
     "files/RSSI_ITS_AULIA_preprocessed/Bob/skenario1_aul_its.csv", "outdoor"),
    ("A2", "AULIA_S2", "files/RSSI_ITS_AULIA_preprocessed/Alice/skenario2_aul_itsjet.csv",
     "files/RSSI_ITS_AULIA_preprocessed/Bob/skenario2_aul_its.csv", "outdoor"),
    ("A3", "AULIA_S3", "files/RSSI_ITS_AULIA_preprocessed/Alice/skenario3_aul_itsjet.csv",
     "files/RSSI_ITS_AULIA_preprocessed/Bob/skenario3_aul_its.csv", "outdoor"),
    ("B1", "MITA_S1", "files/RSSI_ITS_MITA_preprocessed/Alice/skenario1_mita_itsjet_fix.csv",
     "files/RSSI_ITS_MITA_preprocessed/Bob/skenario1_mita_its_fix.csv", "outdoor"),
    ("B2", "MITA_S2", "files/RSSI_ITS_MITA_preprocessed/Alice/skenario2_mita_itsjet_fix_2.csv",
     "files/RSSI_ITS_MITA_preprocessed/Bob/skenario2_mita_its_fix_2.csv", "outdoor"),
    ("B3", "MITA_S3", "files/RSSI_ITS_MITA_preprocessed/Alice/skenario3_mita_itsjet_fix.csv",
     "files/RSSI_ITS_MITA_preprocessed/Bob/skenario3_mita_its_fix.csv", "outdoor"),
    ("B4", "MITA_S4", "files/RSSI_ITS_MITA_preprocessed/Alice/skenario4_mita_itsjet_fix.csv",
     "files/RSSI_ITS_MITA_preprocessed/Bob/skenario4_mita_its_fix.csv", "outdoor"),
    ("C", "IN_LAB1", "files/indoor/LOS_LAB1/Alice/LAB1_alice_sender.csv",
     "files/indoor/LOS_LAB1/Bob/LAB1_bob_receiver.csv", "indoor"),
    ("D", "IN_KORIDOR", "files/indoor/LOS_Koridor/Alice/Koridor_alice_sender.csv",
     "files/indoor/LOS_Koridor/Bob/Koridor_bob_receiver.csv", "indoor"),
    ("E", "IN_NLOS1", "files/indoor/NLOS_1Tembok/Alice/1Tembok_alice_sender.csv",
     "files/indoor/NLOS_1Tembok/Bob/1Tembok_bob_receiver.csv", "indoor"),
    ("F", "IN_NLOS2", "files/indoor/NLOS_2Tembok/Alice/2Tembok_alice_sender.csv",
     "files/indoor/NLOS_2Tembok/Bob/2Tembok_bob_receiver.csv", "indoor"),
]


# ---------------------------------------------------------------------------
# The abandoned convention, kept so the difference is reproducible, not asserted
# ---------------------------------------------------------------------------
def pearson_truncated_ABANDONED_CONVENTION(a, b):
    """Pearson r over ARRAY INDEX after truncating both traces to the shorter one.

    This reproduces the published Table 6 / Table 21 / Figure 4 rho_AB values.
    It is byte-for-byte the `pearson_truncated()` of
    analisis/compute_reciprocity.py:191-197 and
    analisis/compute_reciprocity_indoor.py:147-153.

    DO NOT USE IT FOR NEW NUMBERS. It performs no sample pairing: index k on
    Alice and index k on Bob are the same probe exchange only until the first
    lost frame, after which every later sample is misaligned. It is retained
    here for one purpose only — so that the gap between the published values
    and the paired values can be recomputed by anyone running this file.
    """
    n = min(len(a), len(b))
    if n < 2:
        return float('nan')
    r, _ = pearsonr(a[:n], b[:n])
    return r


# ---------------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------------
def _clean(value):
    return (value or "").strip().strip('"')


def parse_frame_time(text):
    """'Sep 18, 2025 12:30:22.968221299 WIB' -> POSIX-ish seconds (float).

    Only differences within one capture are ever used, so the local-timezone
    interpretation of the naive part cancels out. The trailing zone token is
    deliberately ignored: Alice's captures say WIB and Bob's say BST for the
    same session, which is exactly why absolute times are unusable.
    """
    parts = _clean(text).split()
    month, day, year, clock = parts[0], parts[1].rstrip(','), parts[2], parts[3]
    whole, _, frac = clock.partition('.')
    base = datetime.datetime.strptime(f"{month} {day} {year} {whole}", "%b %d %Y %H:%M:%S")
    return base.timestamp() + (float("0." + frac) if frac else 0.0)


def load_outdoor(path):
    """Retained stream of an outdoor node capture.

    Returns (rel_time_s, rssi_dbm). A row is retained when wlan_radio.signal_dbm
    parses as a float — the same rule run_pipeline_mr.load_rssi_raw applies.
    """
    times, rssi = [], []
    with open(path, newline='') as fh:
        for row in csv.DictReader(fh):
            value = _clean(row.get('wlan_radio.signal_dbm'))
            if not value:
                continue
            try:
                rssi.append(float(value))
            except ValueError:
                continue
            times.append(parse_frame_time(row['frame.time']))
    times = np.asarray(times, dtype=float)
    if len(times):
        times = times - times[0]
    return times, np.asarray(rssi, dtype=float)


def load_indoor(path):
    """Retained stream of an indoor node capture.

    Returns (icmp_seq list, rssi_dbm). An indoor capture holds both directions;
    the frames the node transmitted carry no radiotap reading, so keeping rows
    with a reading selects exactly the received stream — the stream the pipeline
    feeds H-CAP.
    """
    seqs, rssi = [], []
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
    return seqs, np.asarray(rssi, dtype=float)


def load_block_states(scenario, side):
    """block_idx -> state, from hasil/harvest/<scenario>/<side>_hcap_statelog.csv."""
    path = os.path.join(HARVEST, scenario, f"{side}_hcap_statelog.csv")
    states = {}
    with open(path, newline='') as fh:
        for row in csv.DictReader(fh):
            states[int(_clean(row['block_idx']))] = _clean(row['state']).upper()
    return states


def hcap_output_rows(scenario, side):
    """Row count of <side>_hcap_output.csv, used to check the block mapping."""
    path = os.path.join(HARVEST, scenario, f"{side}_hcap_output.csv")
    with open(path, newline='') as fh:
        return sum(1 for _ in csv.DictReader(fh))


# ---------------------------------------------------------------------------
# Pairing
# ---------------------------------------------------------------------------
def pair_indoor(seq_a, seq_b, keep="first"):
    """Inner join on icmp.seq; `keep` picks which occurrence of a repeated seq.

    Returns (idx_a, idx_b): positions in each node's retained stream, ordered by
    sequence number. Positions are the pre-dedup positions, so `i // 50` still
    indexes the right H-CAP block. `keep="last"` exists only so --sweep can show
    how little the duplicate convention matters.
    """
    pick_a, pick_b = {}, {}
    for i, s in enumerate(seq_a):
        if s and (keep == "last" or s not in pick_a):
            pick_a[s] = i
    for i, s in enumerate(seq_b):
        if s and (keep == "last" or s not in pick_b):
            pick_b[s] = i
    common = sorted(set(pick_a) & set(pick_b), key=int)
    return ([pick_a[s] for s in common], [pick_b[s] for s in common])


def pair_outdoor(rel_a, rel_b, tol_s=OUTDOOR_TOL_S):
    """Nearest-partner join on time relative to each node's own first sample.

    For each Alice sample, take the Bob sample closest in relative time and keep
    the pair when the gap is <= tol_s. Nearest-partner (rather than a marching
    one-to-one merge) is what makes the result insensitive to tol_s: with a
    ~103 ms probe interval the nearest partner is the same frame whether the
    window is 5 ms or 200 ms, only the number of admitted pairs changes.
    """
    idx_a, idx_b = [], []
    if len(rel_a) == 0 or len(rel_b) == 0:
        return idx_a, idx_b
    insert = np.searchsorted(rel_b, rel_a)
    for i, t in enumerate(rel_a):
        best, best_gap = None, float('inf')
        for k in (insert[i] - 1, insert[i]):
            if 0 <= k < len(rel_b):
                gap = abs(rel_b[k] - t)
                if gap < best_gap:
                    best, best_gap = k, gap
        if best is not None and best_gap <= tol_s:
            idx_a.append(i)
            idx_b.append(best)
    return idx_a, idx_b


def survives_hcap(idx_a, idx_b, states_a, states_b):
    """Boolean mask: True where NEITHER side's block (position // 50) is DROP."""
    keep = []
    for ia, ib in zip(idx_a, idx_b):
        sa = states_a.get(ia // HCAP_BLOCK, "")
        sb = states_b.get(ib // HCAP_BLOCK, "")
        keep.append(sa != "DROP" and sb != "DROP")
    return np.asarray(keep, dtype=bool)


def _rho(a, b):
    if len(a) < 2:
        return float('nan')
    return pearsonr(a, b)[0]


# ---------------------------------------------------------------------------
# Per-session computation
# ---------------------------------------------------------------------------
def analyse(label, scenario, alice_path, bob_path, kind,
            tol_s=OUTDOOR_TOL_S, dup_keep="first"):
    alice_path = os.path.join(BASE, alice_path)
    bob_path = os.path.join(BASE, bob_path)

    if kind == "indoor":
        key_a, rssi_a = load_indoor(alice_path)
        key_b, rssi_b = load_indoor(bob_path)
        idx_a, idx_b = pair_indoor(key_a, key_b, keep=dup_keep)
    else:
        key_a, rssi_a = load_outdoor(alice_path)
        key_b, rssi_b = load_outdoor(bob_path)
        idx_a, idx_b = pair_outdoor(key_a, key_b, tol_s)

    # Block-mapping check: the retained stream must be the stream H-CAP saw.
    mapping = []
    for side, retained in (("alice", len(rssi_a)), ("bob", len(rssi_b))):
        expected = hcap_output_rows(scenario, side)
        mapping.append({"side": side, "retained": retained, "hcap_rows": expected,
                        "ok": retained == expected})

    states_a = load_block_states(scenario, "alice")
    states_b = load_block_states(scenario, "bob")

    paired_a = rssi_a[idx_a]
    paired_b = rssi_b[idx_b]
    keep = survives_hcap(idx_a, idx_b, states_a, states_b)

    rho_unpaired = pearson_truncated_ABANDONED_CONVENTION(rssi_a, rssi_b)
    rho_paired = _rho(paired_a, paired_b)
    rho_post = _rho(paired_a[keep], paired_b[keep])

    return {
        "label": label, "scenario": scenario, "kind": kind,
        "n_alice": len(rssi_a), "n_bob": len(rssi_b),
        "n_unpaired": min(len(rssi_a), len(rssi_b)),
        "n_paired": len(paired_a), "n_post": int(keep.sum()),
        "rho_unpaired": rho_unpaired,
        "rho_paired": rho_paired,
        "rho_post": rho_post,
        "delta": rho_paired - rho_unpaired,
        "mapping": mapping,
    }


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def print_table(rows):
    head = (f"{'Sess':<5} {'Scenario':<11} {'n_A':>6} {'n_B':>6} "
            f"{'rho_unpaired':>13} {'rho_paired':>11} {'rho_paired':>11} "
            f"{'delta':>8} {'n_pair':>7} {'n_pair':>7}")
    sub = (f"{'':<5} {'':<11} {'':>6} {'':>6} "
           f"{'pre-H-CAP':>13} {'pre-H-CAP':>11} {'post-H-CAP':>11} "
           f"{'pair-unp':>8} {'pre':>7} {'post':>7}")
    print(head)
    print(sub)
    print("-" * len(head))
    for r in rows:
        print(f"{r['label']:<5} {r['scenario']:<11} {r['n_alice']:>6} {r['n_bob']:>6} "
              f"{r['rho_unpaired']:>13.4f} {r['rho_paired']:>11.4f} {r['rho_post']:>11.4f} "
              f"{r['delta']:>+8.4f} {r['n_paired']:>7} {r['n_post']:>7}")


def print_mapping_check(rows):
    print("\n=== Block-mapping check (retained samples vs *_hcap_output.csv rows) ===")
    bad = 0
    for r in rows:
        marks = []
        for m in r["mapping"]:
            flag = "OK" if m["ok"] else "MISMATCH"
            if not m["ok"]:
                bad += 1
            marks.append(f"{m['side']} {m['retained']}/{m['hcap_rows']} {flag}")
        print(f"  {r['label']:<3} {r['scenario']:<11} " + " | ".join(marks))
    print(f"  -> {'all sessions consistent' if bad == 0 else str(bad) + ' MISMATCHES'}")
    return bad == 0


def print_cross_check(rows):
    print("\n=== Cross-check against independently known paired values "
          f"(tolerance {CROSS_CHECK_TOL}) ===")
    failures = []
    for r in rows:
        expected = CROSS_CHECK[r["label"]]
        gap = abs(r["rho_paired"] - expected)
        status = "PASS" if gap <= CROSS_CHECK_TOL else "FAIL"
        if status == "FAIL":
            failures.append((r["label"], r["rho_paired"], expected, gap))
        print(f"  {r['label']:<3} computed {r['rho_paired']:.6f}  "
              f"expected {expected:<7} gap {gap:.6f}  {status}")
    if failures:
        print("  -> DISCREPANCY. Report it; do not tune the script to match.")
    else:
        print("  -> all 11 sessions reproduce to within " f"{CROSS_CHECK_TOL}")
    return not failures


def print_sweep(label="B4", tolerances=(0.005, 0.010, 0.050, 0.200)):
    session = next(s for s in SESSIONS if s[0] == label)
    print(f"\n=== Outdoor tolerance sweep, session {label} ===")
    values = []
    for tol in tolerances:
        r = analyse(*session, tol_s=tol)
        values.append(r["rho_paired"])
        print(f"  tol {tol * 1000:6.0f} ms   n_paired {r['n_paired']:>5}   "
              f"rho_paired {r['rho_paired']:.6f}")
    spread = max(values) - min(values)
    verdict = "not load-bearing" if spread < 0.0002 else "LOAD-BEARING — investigate"
    print(f"  spread {spread:.6f}  -> tolerance is {verdict}")
    return spread


def print_dup_variant():
    """Indoor: how much does the first-vs-last duplicate convention move rho?"""
    print("\n=== Indoor duplicate-seq convention, first vs last occurrence ===")
    worst = 0.0
    for s in SESSIONS:
        if s[4] != "indoor":
            continue
        first = analyse(*s, dup_keep="first")["rho_paired"]
        last = analyse(*s, dup_keep="last")["rho_paired"]
        worst = max(worst, abs(first - last))
        print(f"  {s[0]:<3} first {first:.6f}  last {last:.6f}  "
              f"|diff| {abs(first - last):.6f}")
    print(f"  -> largest shift {worst:.6f}")
    return worst


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--sweep", action="store_true",
                    help="also run the outdoor tolerance sweep on B4")
    args = ap.parse_args()

    rows = [analyse(*s) for s in SESSIONS]
    print("=== rho_AB, abandoned index convention vs paired convention ===")
    print(f"    indoor pairing: exact join on icmp.seq")
    print(f"    outdoor pairing: relative capture time, nearest partner, "
          f"tolerance {OUTDOOR_TOL_S * 1000:.0f} ms")
    print(f"    H-CAP: sample i -> block i//{HCAP_BLOCK}; kept when neither "
          f"side's block is DROP\n")
    print_table(rows)
    mapping_ok = print_mapping_check(rows)
    check_ok = print_cross_check(rows)
    if args.sweep:
        print_sweep()
        print_dup_variant()
    return 0 if (mapping_ok and check_ok) else 1


def _selfcheck():
    """Smallest thing that fails if the pairing logic breaks."""
    # Indoor join: seq 'x' repeated on Alice must take the FIRST occurrence.
    ia, ib = pair_indoor(["1", "2", "2", "3"], ["2", "1", "3"])
    assert ia == [0, 1, 3] and ib == [1, 0, 2], (ia, ib)
    # Outdoor join: nearest partner, gap beyond tolerance dropped.
    ra = np.array([0.0, 0.10, 0.20])
    rb = np.array([0.01, 0.09, 0.90])
    ia, ib = pair_outdoor(ra, rb, tol_s=0.05)
    assert ia == [0, 1] and ib == [0, 1], (ia, ib)
    # H-CAP mask: DROP on either side removes the pair.
    keep = survives_hcap([0, 50], [0, 50], {0: "STATIC", 1: "DROP"}, {0: "BYPASS", 1: "DYNAMIC"})
    assert keep.tolist() == [True, False], keep
    # Abandoned convention really is index-based: a one-sample shift must hurt it.
    a = np.arange(200, dtype=float) % 17
    assert pearson_truncated_ABANDONED_CONVENTION(a, a) > 0.99
    assert pearson_truncated_ABANDONED_CONVENTION(a, np.roll(a, 1)) < 0.95


if __name__ == "__main__":
    _selfcheck()
    sys.exit(main())
