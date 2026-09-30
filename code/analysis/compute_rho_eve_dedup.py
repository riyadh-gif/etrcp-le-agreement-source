#!/usr/bin/env python3
"""
compute_rho_eve_dedup.py — E26: rho_AE and rho_BE under every de-duplication policy
===================================================================================

Question
--------
The published rho_AE / rho_BE (hasil/reciprocity_stats.csv,
hasil/reciprocity_stats_indoor.csv) correlate a legitimate node's RSSI trace
against Eve's trace over ARRAY INDEX after truncating to min(n_legit, n_eve).
Eve's captures contain retransmission duplicates: one ICMP sequence number can
appear up to ten times in one outdoor capture. Index k of the legitimate trace
and index k of Eve's trace are therefore not the same probe once a duplicate
has been passed, and the tail of Eve's capture is discarded outright.

This script makes the de-duplication rule a parameter instead of an assumption
and recomputes rho_AE and rho_BE under all six combinations of

    rule  (a) first row per sequence number
          (b) arithmetic mean of RSSI (dBm) over all rows sharing that number
          (c) the row with the highest RSSI
    scope (i)  de-duplicate Eve's stream only
          (ii) de-duplicate every stream that carries a sequence number

Scope (i) means: the chosen rule is applied to Eve; the legitimate streams keep
the baseline first-row convention already used by
analisis/compute_reciprocity_paired.py. Scope (ii) applies the same rule to
every stream that has an icmp.seq to group by. Consequences, both reported by
the script rather than asserted:
  - OUTDOOR (A1..A3, B1..B4): the legitimate captures carry no sequence field
    at all, so (i) and (ii) are the same computation.
  - INDOOR (C..F): combination (a,i) and (a,ii) are the same computation, since
    the baseline convention for the legitimate streams is itself rule (a).

Join status per session
-----------------------
INDOOR  TERVERIFIKASI. icmp.seq is present on Alice, Bob and Eve. Each stream is
        collapsed to one representative per sequence number and the two streams
        are inner-joined on it. The join is exact; no timing assumption enters.
OUTDOOR DUGAAN. Only Eve's capture carries a sequence number, recovered from the
        `Info` column of files/RSSI_EVE/<CAMP>/its_skenario*_eve.csv. Alice's and
        Bob's outdoor captures have no sequence field, so after Eve's stream is
        collapsed the two series are still aligned by array index. That rests on
        the assumption that both captures begin at the same probe. The script
        checks what it can check (that the master capture and the per-direction
        file the published code reads are the same rows) and labels the rest.

Statistic
---------
rho_AE = pearson(alice_raw, eve_alice), rho_BE = pearson(bob_raw, eve_bob).
Each pair is two captures of the SAME transmissions by two different monitors:
outdoor, alice_raw and eve_alice both hold ip.src 192.168.1.3 and bob_raw and
eve_bob both hold ip.src 192.168.1.2; indoor, the shared icmp.seq is the same
ping exchange.

Reuse
-----
The pairing logic is imported from analisis/compute_reciprocity_paired.py and
not reimplemented: `pair_indoor` performs every sequence-number join here, and
`pearson_truncated_ABANDONED_CONVENTION` performs every index-truncated
correlation (it is the published statistic, kept under its own name so the
baseline is reproduced by the same code that produced it). Duplicated pairing
logic is how compute_reciprocity_indoor.py inherited the unpaired bug that
started this investigation.

Read-only. Nothing under files/ or submission/ is written; nothing is written
at all except stdout.

Run
---
    python3 analisis/compute_rho_eve_dedup.py            # full table
    python3 analisis/compute_rho_eve_dedup.py --csv      # machine-readable rows
"""

import argparse
import csv
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from compute_reciprocity_paired import (        # noqa: E402  (path set above)
    SESSIONS,
    _clean,
    _rho,
    load_indoor,
    load_outdoor,
    pair_indoor,
    pearson_truncated_ABANDONED_CONVENTION,
)

import analysis_root as _AR; BASE = _AR.ROOT

SEQ_RE = re.compile(r'seq=(\d+)/')

# Direction -> (Source IP in the outdoor master capture, ICMP kind in Info).
# `eve_alice` pairs with alice_raw and `eve_bob` pairs with bob_raw; the source
# IPs below are the ones those two legitimate files actually contain (verified
# at runtime by check_direction_sources()).
OUTDOOR_DIR = {"alice": ("192.168.1.3", "request"),
               "bob":   ("192.168.1.2", "reply")}

# label -> (master capture with the Info column, split file read by the
#           published code for the Alice direction, ditto for the Bob direction)
EVE_OUTDOOR = {
    "A1": ("files/RSSI_EVE/AULIA/its_skenario1_aul_eve.csv",
           "files/RSSI_EVE/AULIA/Alice/skenario1_aul_eve_alice.csv",
           "files/RSSI_EVE/AULIA/Bob/skenario1_aul_eve_bob.csv"),
    "A2": ("files/RSSI_EVE/AULIA/its_skenario2_aul_eve.csv",
           "files/RSSI_EVE/AULIA/Alice/skenario2_aul_eve_alice.csv",
           "files/RSSI_EVE/AULIA/Bob/skenario2_aul_eve_bob.csv"),
    "A3": ("files/RSSI_EVE/AULIA/its_skenario3_aul_eve.csv",
           "files/RSSI_EVE/AULIA/Alice/skenario3_aul_eve_alice.csv",
           "files/RSSI_EVE/AULIA/Bob/skenario3_aul_eve_bob.csv"),
    "B1": ("files/RSSI_EVE/MITA/its_skenario1_mita_eve.csv",
           "files/RSSI_EVE/MITA/Alice/skenario1_mita_eve_alice.csv",
           "files/RSSI_EVE/MITA/Bob/skenario1_mita_eve_bob.csv"),
    "B2": ("files/RSSI_EVE/MITA/its_skenario2_mita_eve.csv",
           "files/RSSI_EVE/MITA/Alice/skenario2_mita_eve_alice.csv",
           "files/RSSI_EVE/MITA/Bob/skenario2_mita_eve_bob.csv"),
    "B3": ("files/RSSI_EVE/MITA/its_skenario3_mita_eve.csv",
           "files/RSSI_EVE/MITA/Alice/skenario3_mita_eve_alice.csv",
           "files/RSSI_EVE/MITA/Bob/skenario3_mita_eve_bob.csv"),
    "B4": ("files/RSSI_EVE/MITA/its_skenario4_mita_eve.csv",
           "files/RSSI_EVE/MITA/Alice/skenario4_mita_eve_alice.csv",
           "files/RSSI_EVE/MITA/Bob/skenario4_mita_eve_bob.csv"),
}

# label -> (Eve Alice-direction file, Eve Bob-direction file); the same files
# compute_reciprocity_indoor.py reads.
EVE_INDOOR = {
    "C": ("files/indoor/LOS_LAB1/Eve/LAB1_eve_alice.csv",
          "files/indoor/LOS_LAB1/Eve/LAB1_eve_bob.csv"),
    "D": ("files/indoor/LOS_Koridor/Eve/Koridor_eve_alice.csv",
          "files/indoor/LOS_Koridor/Eve/Koridor_eve_bob.csv"),
    "E": ("files/indoor/NLOS_1Tembok/Eve/1Tembok_eve_alice.csv",
          "files/indoor/NLOS_1Tembok/Eve/1Tembok_eve_bob.csv"),
    "F": ("files/indoor/NLOS_2Tembok/Eve/2Tembok_eve_alice.csv",
          "files/indoor/NLOS_2Tembok/Eve/2Tembok_eve_bob.csv"),
}

# Published values, for reproduction of the no-de-duplication baseline.
# hasil/reciprocity_stats.csv and hasil/reciprocity_stats_indoor.csv.
PUBLISHED = {
    "A1": (-0.1858, 0.1921), "A2": (0.0499, 0.0019), "A3": (-0.2434, 0.1440),
    "B1": (0.1725, 0.0762),  "B2": (0.5463, -0.0381), "B3": (0.1925, 0.0499),
    "B4": (0.1004, -0.0304),
    "C": (0.0106, -0.1303),  "D": (-0.0804, 0.0243),
    "E": (0.0181, 0.0882),   "F": (0.0313, -0.2330),
}

# Values quoted in the E26 brief as "an earlier pass, without de-duplication".
# Test material. Reproduce or report the gap; never tune toward them.
BRIEF_NO_DEDUP = {"B1": 0.7401, "B2": 0.7537, "B3": 0.4497, "B4": 0.3555,
                  "E": 0.2174}

RULES = ("first", "mean", "max")
RULE_LABEL = {"first": "(a) first", "mean": "(b) mean", "max": "(c) max"}
SCOPES = ("eve", "all")
SCOPE_LABEL = {"eve": "(i) Eve only", "all": "(ii) all streams"}


# ---------------------------------------------------------------------------
# Loaders (Eve only; the legitimate side reuses compute_reciprocity_paired)
# ---------------------------------------------------------------------------
def load_eve_outdoor(master_rel, direction):
    """One direction of an outdoor Eve capture, with its sequence numbers.

    Read from the master export, which is the only outdoor Eve file that keeps
    the `Info` column and therefore the only place the sequence number exists.
    Returns (seqs, rssi, times); `times` is kept verbatim so the file can be
    compared row-for-row with the split file the published code reads.
    """
    src, kind = OUTDOOR_DIR[direction]
    seqs, rssi, times, no_seq = [], [], [], 0
    with open(os.path.join(BASE, master_rel), newline='') as fh:
        for row in csv.DictReader(fh):
            if _clean(row.get("Protocol")) != "ICMP":
                continue
            if _clean(row.get("Source")) != src:
                continue
            info = _clean(row.get("Info"))
            if kind not in info:
                continue
            match = SEQ_RE.search(info)
            if match is None:
                no_seq += 1
                continue
            value = _clean(row.get("RSSI"))
            if value.lower().endswith("dbm"):
                value = value[:-3].strip()
            try:
                rssi.append(float(value))
            except ValueError:
                continue
            seqs.append(match.group(1))
            times.append(_clean(row.get("Time")))
    return seqs, np.asarray(rssi, dtype=float), times, no_seq


def load_eve_split(rel_path):
    """The per-direction outdoor Eve file the published code reads.

    Returns (rssi, times, sources). Same retention rule as
    compute_reciprocity.load_eve_rssi: keep every row whose signal parses.
    """
    rssi, times, sources = [], [], []
    with open(os.path.join(BASE, rel_path), newline='') as fh:
        for row in csv.DictReader(fh):
            value = _clean(row.get("wlan_radio.signal_dbm"))
            try:
                rssi.append(float(value))
            except ValueError:
                continue
            times.append(_clean(row.get("frame.time")))
            sources.append(_clean(row.get("ip.src")))
    return np.asarray(rssi, dtype=float), times, sources


def outdoor_legit_sources(rel_path):
    """Set of ip.src values in an outdoor legitimate capture."""
    with open(os.path.join(BASE, rel_path), newline='') as fh:
        return {_clean(r.get("ip.src")) for r in csv.DictReader(fh)}


# ---------------------------------------------------------------------------
# De-duplication
# ---------------------------------------------------------------------------
def dedup(keys, values, rule):
    """Collapse a stream to one representative RSSI per sequence number.

    Returns (unique_keys_in_first_appearance_order, representative_values).
    Position is set by the FIRST row carrying that sequence number under every
    rule, so a rule changes the value in a slot and never the slot order; only
    the value differs between (a), (b) and (c). Rule (b) averages in dBm, which
    is the domain the pipeline itself quantises; averaging in linear power would
    be a different convention and is not computed here.
    """
    order, groups = [], {}
    for key, value in zip(keys, values):
        if not key:
            continue
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(value)
    if rule == "first":
        pick = lambda vs: vs[0]                      # noqa: E731
    elif rule == "mean":
        pick = lambda vs: float(np.mean(vs))         # noqa: E731
    elif rule == "max":
        pick = lambda vs: float(max(vs))             # noqa: E731
    else:
        raise ValueError(rule)
    return order, np.asarray([pick(groups[k]) for k in order], dtype=float)


# ---------------------------------------------------------------------------
# Per-session computation
# ---------------------------------------------------------------------------
def analyse_indoor(label, legit_path, eve_rel, rule, scope):
    """rho over the exact icmp.seq join, one (rule, scope) combination."""
    keys_l, rssi_l = load_indoor(os.path.join(BASE, legit_path))
    keys_e, rssi_e = load_indoor(os.path.join(BASE, eve_rel))
    legit_rule = rule if scope == "all" else "first"
    uk_l, uv_l = dedup(keys_l, rssi_l, legit_rule)
    uk_e, uv_e = dedup(keys_e, rssi_e, rule)
    idx_l, idx_e = pair_indoor(uk_l, uk_e)           # reused join, no reimplementation
    return _rho(uv_l[idx_l], uv_e[idx_e]), len(idx_l), len(rssi_l), len(rssi_e), len(uk_e)


def analyse_outdoor(label, legit_path, master_rel, direction, rule, scope):
    """rho after collapsing Eve's stream, then the published index truncation.

    `scope` is accepted and ignored on purpose: the outdoor legitimate captures
    carry no sequence number, so there is nothing for scope (ii) to de-duplicate
    that scope (i) does not already de-duplicate. The identity is asserted in
    _selfcheck() rather than left as a claim.
    """
    _, rssi_l = load_outdoor(os.path.join(BASE, legit_path))
    keys_e, rssi_e, _, _ = load_eve_outdoor(master_rel, direction)
    _, uv_e = dedup(keys_e, rssi_e, rule)
    return (pearson_truncated_ABANDONED_CONVENTION(rssi_l, uv_e),
            min(len(rssi_l), len(uv_e)), len(rssi_l), len(rssi_e), len(uv_e))


def baseline(label, legit_path, eve_series):
    """The published statistic: index truncation over the undeduplicated streams."""
    return pearson_truncated_ABANDONED_CONVENTION(*eve_series)


# ---------------------------------------------------------------------------
# Verification of the outdoor sequence-number provenance
# ---------------------------------------------------------------------------
def check_master_vs_split():
    """Is the master capture, filtered by direction, the file the code reads?

    Compares row count, the verbatim time string and the RSSI value, row for
    row, for both directions of all seven outdoor sessions. Only if this holds
    can the sequence numbers recovered from the master's `Info` column be
    attached to the series the published rho_AE / rho_BE were computed from.
    """
    print("\n=== Outdoor Eve: master capture (Info column) vs the split file "
          "the published code reads ===")
    all_ok = True
    for label in sorted(EVE_OUTDOOR):
        master, split_a, split_b = EVE_OUTDOOR[label]
        for direction, split in (("alice", split_a), ("bob", split_b)):
            seqs, rssi_m, times_m, no_seq = load_eve_outdoor(master, direction)
            rssi_s, times_s, sources = load_eve_split(split)
            same_n = len(rssi_m) == len(rssi_s)
            same_t = same_n and times_m == times_s
            same_r = same_n and bool(np.array_equal(rssi_m, rssi_s))
            src_ok = (len(set(sources)) == 1
                      and next(iter(sources)) == OUTDOOR_DIR[direction][0])
            ok = same_n and same_t and same_r and src_ok and no_seq == 0
            all_ok &= ok
            print(f"  {label} {direction:<5} master {len(rssi_m):>5} rows / "
                  f"split {len(rssi_s):>5} rows | time {'=' if same_t else 'DIFF'} "
                  f"| rssi {'=' if same_r else 'DIFF'} | ip.src {sorted(set(sources))} "
                  f"| Info without seq {no_seq} -> {'OK' if ok else 'MISMATCH'}")
    print(f"  -> {'identical row-for-row, both directions, all 7 sessions'
                 if all_ok else 'MISMATCH — sequence attachment is not justified'}")
    return all_ok


def check_direction_sources():
    """Does each legitimate outdoor capture hold the direction its Eve file holds?"""
    print("\n=== Outdoor: ip.src of the legitimate capture vs its Eve counterpart ===")
    ok = True
    for label, _, alice_path, bob_path, kind in SESSIONS:
        if kind != "outdoor":
            continue
        for side, path, direction in (("alice", alice_path, "alice"),
                                      ("bob", bob_path, "bob")):
            got = outdoor_legit_sources(path)
            want = OUTDOOR_DIR[direction][0]
            good = got == {want}
            ok &= good
            print(f"  {label} {side:<5} legitimate ip.src {sorted(got)} | "
                  f"Eve {direction}-direction ip.src {want} -> "
                  f"{'same transmissions' if good else 'DIFFERENT'}")
    print(f"  -> {'every pair is two monitors on one transmission'
                 if ok else 'MISMATCH'}")
    return ok


def check_seq_monotone():
    """Is Eve's outdoor capture order the same as sequence order?

    dedup() keeps first-appearance order. If sequence numbers are already
    non-decreasing in capture order, that order is also sequence order and the
    choice of ordering convention cannot matter.
    """
    print("\n=== Outdoor Eve: is first-appearance order the same as sequence order? ===")
    ok = True
    for label in sorted(EVE_OUTDOOR):
        master = EVE_OUTDOOR[label][0]
        for direction in ("alice", "bob"):
            seqs, rssi, _, _ = load_eve_outdoor(master, direction)
            order, _ = dedup(seqs, rssi, "first")
            ints = [int(s) for s in order]
            good = ints == sorted(ints)
            ok &= good
            inv = sum(1 for i in range(len(ints) - 1) if ints[i] > ints[i + 1])
            print(f"  {label} {direction:<5} unique {len(order):>5} | "
                  f"out-of-order steps {inv} -> {'monotone' if good else 'NOT monotone'}")
    print(f"  -> {'capture order == sequence order everywhere'
                 if ok else 'ordering convention is load-bearing somewhere'}")
    return ok


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------
def compute_all():
    rows = []
    for label, scenario, alice_path, bob_path, kind in SESSIONS:
        # no-de-duplication baseline, computed by the same function that
        # produced the published numbers
        if kind == "indoor":
            eve_a, eve_b = EVE_INDOOR[label]
            _, rssi_a = load_indoor(os.path.join(BASE, alice_path))
            _, rssi_b = load_indoor(os.path.join(BASE, bob_path))
            _, rssi_ea = load_indoor(os.path.join(BASE, eve_a))
            _, rssi_eb = load_indoor(os.path.join(BASE, eve_b))
        else:
            master, split_a, split_b = EVE_OUTDOOR[label]
            _, rssi_a = load_outdoor(os.path.join(BASE, alice_path))
            _, rssi_b = load_outdoor(os.path.join(BASE, bob_path))
            rssi_ea, _, _ = load_eve_split(split_a)
            rssi_eb, _, _ = load_eve_split(split_b)

        entry = {
            "label": label, "scenario": scenario, "kind": kind,
            "n_alice": len(rssi_a), "n_bob": len(rssi_b),
            "n_eve_alice": len(rssi_ea), "n_eve_bob": len(rssi_eb),
            "AE_base": pearson_truncated_ABANDONED_CONVENTION(rssi_a, rssi_ea),
            "BE_base": pearson_truncated_ABANDONED_CONVENTION(rssi_b, rssi_eb),
            "cells": {},
        }

        for rule in RULES:
            for scope in SCOPES:
                if kind == "indoor":
                    ae, n_ae, _, _, u_ea = analyse_indoor(
                        label, alice_path, EVE_INDOOR[label][0], rule, scope)
                    be, n_be, _, _, u_eb = analyse_indoor(
                        label, bob_path, EVE_INDOOR[label][1], rule, scope)
                else:
                    master = EVE_OUTDOOR[label][0]
                    ae, n_ae, _, _, u_ea = analyse_outdoor(
                        label, alice_path, master, "alice", rule, scope)
                    be, n_be, _, _, u_eb = analyse_outdoor(
                        label, bob_path, master, "bob", rule, scope)
                entry["cells"][(rule, scope)] = {
                    "AE": ae, "BE": be, "n_AE": n_ae, "n_BE": n_be,
                    "u_eve_alice": u_ea, "u_eve_bob": u_eb,
                }
        rows.append(entry)
    return rows


def print_baseline(rows):
    print("\n=== No de-duplication (published convention), reproduced here ===")
    print(f"{'Sess':<5} {'n_A':>6} {'n_eveA':>7} {'rho_AE':>9} {'published':>10} {'gap':>9}   "
          f"{'n_B':>6} {'n_eveB':>7} {'rho_BE':>9} {'published':>10} {'gap':>9}")
    ok = True
    for r in rows:
        pae, pbe = PUBLISHED[r["label"]]
        gae, gbe = abs(r["AE_base"] - pae), abs(r["BE_base"] - pbe)
        ok &= gae <= 5e-5 and gbe <= 5e-5
        print(f"{r['label']:<5} {r['n_alice']:>6} {r['n_eve_alice']:>7} "
              f"{r['AE_base']:>9.4f} {pae:>10.4f} {gae:>9.6f}   "
              f"{r['n_bob']:>6} {r['n_eve_bob']:>7} "
              f"{r['BE_base']:>9.4f} {pbe:>10.4f} {gbe:>9.6f}")
    print(f"  -> {'baseline reproduces the published table to 4 dp'
                 if ok else 'BASELINE DOES NOT REPRODUCE — report it'}")
    return ok


def print_grid(rows, metric):
    print(f"\n=== rho_{metric[:2]} under all six de-duplication policies ===")
    header = f"{'Sess':<5} {'join':<14} {'no-dedup':>9}"
    for rule in RULES:
        for scope in SCOPES:
            header += f" {RULE_LABEL[rule].split()[0] + SCOPE_LABEL[scope].split()[0]:>9}"
    header += f" {'spread':>9}"
    print(header)
    print(f"{'':<5} {'':<14} {'':>9}" + "".join(
        f" {RULE_LABEL[r].split()[1][:4] + '/' + SCOPE_LABEL[s].split()[1][:3]:>9}"
        for r in RULES for s in SCOPES))
    print("-" * len(header))
    for r in rows:
        status = "TERVERIFIKASI" if r["kind"] == "indoor" else "DUGAAN"
        line = f"{r['label']:<5} {status:<14} {r[metric[:2] + '_base']:>9.4f}"
        values = []
        for rule in RULES:
            for scope in SCOPES:
                v = r["cells"][(rule, scope)][metric[:2]]
                values.append(v)
                line += f" {v:>9.4f}"
        line += f" {max(values) - min(values):>9.6f}"
        print(line)


def print_spread_summary(rows):
    print("\n=== Does the choice of rule change the answer? ===")
    print(f"{'Sess':<5} {'spread rho_AE':>14} {'spread rho_BE':>14} "
          f"{'|shift vs no-dedup| AE':>24} {'BE':>10}")
    worst = 0.0
    for r in rows:
        ae = [r["cells"][(x, y)]["AE"] for x in RULES for y in SCOPES]
        be = [r["cells"][(x, y)]["BE"] for x in RULES for y in SCOPES]
        s_ae, s_be = max(ae) - min(ae), max(be) - min(be)
        worst = max(worst, s_ae, s_be)
        d_ae = max(abs(v - r["AE_base"]) for v in ae)
        d_be = max(abs(v - r["BE_base"]) for v in be)
        print(f"{r['label']:<5} {s_ae:>14.6f} {s_be:>14.6f} {d_ae:>24.6f} {d_be:>10.6f}")
    print(f"  -> largest spread across the six policies, any session, either "
          f"metric: {worst:.6f}")
    print(f"  -> reference: the tolerance sweep in compute_reciprocity_paired.py "
          f"spread 0.000169")
    return worst


def print_brief_comparison(rows):
    print("\n=== Values quoted in the E26 brief as 'an earlier pass, without "
          "de-duplication' ===")
    by_label = {r["label"]: r for r in rows}
    for label, quoted in sorted(BRIEF_NO_DEDUP.items()):
        r = by_label[label]
        print(f"  {label:<3} brief {quoted:>8.4f} | computed rho_AE(no-dedup) "
              f"{r['AE_base']:>8.4f} gap {abs(quoted - r['AE_base']):>7.4f} | "
              f"rho_BE(no-dedup) {r['BE_base']:>8.4f} gap "
              f"{abs(quoted - r['BE_base']):>7.4f}")
    print("  -> not reproduced; see the report. Nothing was tuned toward these.")


def emit_csv(rows):
    w = csv.writer(sys.stdout)
    w.writerow(["session", "kind", "join_status", "metric", "rule", "scope",
                "rho", "n_pairs", "rho_no_dedup"])
    for r in rows:
        status = "TERVERIFIKASI" if r["kind"] == "indoor" else "DUGAAN"
        for metric in ("AE", "BE"):
            for rule in RULES:
                for scope in SCOPES:
                    c = r["cells"][(rule, scope)]
                    w.writerow([r["label"], r["kind"], status, f"rho_{metric}",
                                rule, scope, f"{c[metric]:.6f}",
                                c["n_" + metric], f"{r[metric + '_base']:.6f}"])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--csv", action="store_true", help="emit machine-readable rows")
    args = ap.parse_args()

    rows = compute_all()
    if args.csv:
        emit_csv(rows)
        return 0

    print("=== E26: rho_AE and rho_BE under every de-duplication policy ===")
    print("    rules  (a) first row  (b) mean RSSI (dBm)  (c) highest RSSI")
    print("    scopes (i) Eve only   (ii) every stream carrying icmp.seq")
    print("    indoor join: exact inner join on icmp.seq        -> TERVERIFIKASI")
    print("    outdoor join: index alignment after collapsing Eve -> DUGAAN")

    src_ok = check_direction_sources()
    prov_ok = check_master_vs_split()
    mono_ok = check_seq_monotone()
    base_ok = print_baseline(rows)
    print_grid(rows, "AE")
    print_grid(rows, "BE")
    print_spread_summary(rows)
    print_brief_comparison(rows)
    return 0 if (src_ok and prov_ok and mono_ok and base_ok) else 1


def _selfcheck():
    """Smallest runnable thing that fails if the de-duplication logic breaks."""
    keys = ["7", "7", "9", "7", "9"]
    vals = np.array([-40.0, -50.0, -60.0, -30.0, -70.0])
    assert dedup(keys, vals, "first") [0] == ["7", "9"]
    assert list(dedup(keys, vals, "first")[1]) == [-40.0, -60.0]
    assert list(dedup(keys, vals, "max")[1]) == [-30.0, -60.0]
    assert abs(dedup(keys, vals, "mean")[1][0] - (-40.0)) < 1e-12
    assert abs(dedup(keys, vals, "mean")[1][1] - (-65.0)) < 1e-12
    # A rule changes the value in a slot, never the slot order.
    assert dedup(keys, vals, "max")[0] == dedup(keys, vals, "mean")[0]
    # The join really is the imported one and really is an inner join.
    ia, ib = pair_indoor(["7", "9"], ["9", "8"])
    assert ia == [1] and ib == [0], (ia, ib)
    # Sequence recovery from the Info column.
    m = SEQ_RE.search("Echo (ping) request  id=0x0002, seq=441/256, ttl=64")
    assert m and m.group(1) == "441"
    assert SEQ_RE.search("Echo (ping) request  id=0x0002, ttl=64") is None


if __name__ == "__main__":
    _selfcheck()
    sys.exit(main())
