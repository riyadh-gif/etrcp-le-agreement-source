#!/usr/bin/env python3
"""e20_reciprocity_table.py, every rho number Section VI-B1 needs, one run, read-only.

Third independent route for task E20. Two other agents computed the paired rho_AB
by their own routes; this file does not import either of their scripts and does not
read their output. It shares only `align_hcap_blocks._sig_col` / `_parse_time`,
which are field-name plumbing, not statistics.

Writes nothing. Reads:
    files/RSSI_ITS_{AULIA,MITA}_preprocessed/{Alice,Bob}/*.csv     (outdoor legit)
    files/RSSI_EVE/{AULIA,MITA}/{Alice,Bob}/*.csv                  (outdoor Eve)
    files/indoor/*/{Alice,Bob,Eve}/*.csv                           (indoor)
    hasil/harvest/<SCENARIO>/{alice,bob}_hcap_{output,statelog}.csv
    hasil/reciprocity_stats.csv, hasil/reciprocity_stats_indoor.csv (self-check only)

Three conventions, all reported side by side:

  UNPAIRED   pearson_truncated(a, b): truncate both traces to min length, correlate
             over array index. This is compute_reciprocity.py:191-197 verbatim and
             is what Table 6, Table 7, Table 21 and Figure 4 print today.

  PAIRED     join the two traces on a key both nodes record independently, exactly
             as analisis/align_hcap_blocks.py:5-14 does for the block-agreement
             analysis of Sec. III-A1:
               indoor  : icmp.seq, exact, first occurrence per side
                         (802.11 retries repeat a seq inside one capture)
               outdoor : capture time relative to each node's OWN first retained
                         sample, nearest partner, 50 ms tolerance. Absolute clocks
                         are useless: the two outdoor captures of one session are
                         stamped fifteen days and two timezones apart
                         (section4_framework.tex:262-265).

  POST-H-CAP two variants, because they answer different questions:
             PRUNE  correlate the RAW dBm of paired samples whose 50-sample block
                    is non-DROP on BOTH sides. Isolates block pruning, which is
                    what the VI-B1 paragraph claims the mechanism is.
             FILT   correlate the H-CAP OUTPUT values of the same surviving pairs.
                    Confounds pruning with the Butterworth / median / STATIC-dither
                    filtering, and the STATIC dither draws from a per-node PRNG
                    whose state depends on how many STATIC blocks preceded, so the
                    two nodes do not apply the same multipliers.

Post-H-CAP source is hasil/harvest/, written by the live pipeline 26 Aug 2026.
It is NOT the source of the published rho_AB^H-CAP column: that came from
files/output_hcap/, a GLINT-era artefact whose generating code no longer exists
(dokumen/temuan/E10_provenance_figure4.md sec. 1, R2-3_forensik_yield.md:151-166).
Nothing here reads files/output_hcap/.

Self-checks that abort the run if they fail:
  1. every UNPAIRED rho_AB reproduces hasil/reciprocity_stats*.csv to 1e-4
  2. every UNPAIRED rho_AE, rho_BE reproduces the same files to 1e-4
  3. harvest hcap_output row count == retained raw sample count, both sides
  4. every PAIRED rho_AB lands within 0.002 of the independently known value

Run:
    python3 analisis/e20_reciprocity_table.py
    python3 analisis/e20_reciprocity_table.py --sweep   # outdoor tolerance sweep
"""
import csv
import importlib.util
import os
import sys

import numpy as np
from scipy.stats import pearsonr

import analysis_root as _AR; BASE = _AR.ROOT
BS = 50                 # H-CAP block size, hcap_alice.py:22
TOL_S = 0.050           # outdoor join tolerance, align_hcap_blocks.py:22

# Independently known paired rho_AB. A gap is a finding, never something to tune away.
KNOWN_PAIRED = {"A1": 0.798, "A2": 0.9865, "A3": 0.9901, "B1": 0.9924, "B2": 0.9697,
                "B3": 0.9489, "B4": 0.9427, "C": 0.763, "D": 0.9805, "E": 0.9191,
                "F": 0.684}

SESSIONS = [
    ("A1", "AULIA_S1", "files/RSSI_EVE/AULIA/Alice/skenario1_aul_eve_alice.csv",
     "files/RSSI_EVE/AULIA/Bob/skenario1_aul_eve_bob.csv"),
    ("A2", "AULIA_S2", "files/RSSI_EVE/AULIA/Alice/skenario2_aul_eve_alice.csv",
     "files/RSSI_EVE/AULIA/Bob/skenario2_aul_eve_bob.csv"),
    ("A3", "AULIA_S3", "files/RSSI_EVE/AULIA/Alice/skenario3_aul_eve_alice.csv",
     "files/RSSI_EVE/AULIA/Bob/skenario3_aul_eve_bob.csv"),
    ("B1", "MITA_S1", "files/RSSI_EVE/MITA/Alice/skenario1_mita_eve_alice.csv",
     "files/RSSI_EVE/MITA/Bob/skenario1_mita_eve_bob.csv"),
    ("B2", "MITA_S2", "files/RSSI_EVE/MITA/Alice/skenario2_mita_eve_alice.csv",
     "files/RSSI_EVE/MITA/Bob/skenario2_mita_eve_bob.csv"),
    ("B3", "MITA_S3", "files/RSSI_EVE/MITA/Alice/skenario3_mita_eve_alice.csv",
     "files/RSSI_EVE/MITA/Bob/skenario3_mita_eve_bob.csv"),
    ("B4", "MITA_S4", "files/RSSI_EVE/MITA/Alice/skenario4_mita_eve_alice.csv",
     "files/RSSI_EVE/MITA/Bob/skenario4_mita_eve_bob.csv"),
    ("C", "IN_LAB1", "files/indoor/LOS_LAB1/Eve/LAB1_eve_alice.csv",
     "files/indoor/LOS_LAB1/Eve/LAB1_eve_bob.csv"),
    ("D", "IN_KORIDOR", "files/indoor/LOS_Koridor/Eve/Koridor_eve_alice.csv",
     "files/indoor/LOS_Koridor/Eve/Koridor_eve_bob.csv"),
    ("E", "IN_NLOS1", "files/indoor/NLOS_1Tembok/Eve/1Tembok_eve_alice.csv",
     "files/indoor/NLOS_1Tembok/Eve/1Tembok_eve_bob.csv"),
    ("F", "IN_NLOS2", "files/indoor/NLOS_2Tembok/Eve/2Tembok_eve_alice.csv",
     "files/indoor/NLOS_2Tembok/Eve/2Tembok_eve_bob.csv"),
]

_spec = importlib.util.spec_from_file_location("al", BASE + "/analisis/align_hcap_blocks.py")
al = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(al)


def rows(path):
    """(key, dBm) per retained sample, in prepare_hcap_input order: sequential rows,
    non-empty signal cell. Key is icmp.seq when the capture has one, else capture time."""
    out, seq = [], None
    with open(path) as f:
        rd = csv.DictReader(f)
        fields = rd.fieldnames or []
        sig = al._sig_col(fields)
        seq = next((c for c in fields if c.strip().lower() == 'icmp.seq'), None)
        tcol = next((c for c in fields
                     if c.strip().lower() in ('frame.time_epoch', 'frame.time')), None)
        for r in rd:
            v = (r.get(sig) or '').strip().strip('"')
            if v.lower().endswith(' dbm'):
                v = v[:-4].strip()
            if not v:
                continue
            try:
                x = float(v)
            except ValueError:
                continue
            k = (r.get(seq) or '').strip().strip('"') if seq else al._parse_time(r.get(tcol) or '')
            out.append((k, x))
    keys = [k for k, _ in out]
    vals = np.array([v for _, v in out], float)
    return keys, vals, ('seq' if seq else 'time')


def hcap_values(path):
    """H-CAP output column, one row per input sample; DROP blocks are NaN."""
    v = []
    with open(path) as f:
        for r in csv.DictReader(f):
            s = (r.get('hcap_signal_dbm') or '').strip()
            try:
                v.append(float(s))
            except ValueError:
                v.append(np.nan)
    return np.array(v, float)


def block_states(path):
    with open(path) as f:
        return {int(r['block_idx']): r['state'] for r in csv.DictReader(f)}


def pearson_truncated(a, b):
    """compute_reciprocity.py:191-197, unchanged. The published convention."""
    n = min(len(a), len(b))
    return pearsonr(a[:n], b[:n])[0] if n >= 2 else float('nan')


def pair_index(kind, ka, kb, tol=TOL_S):
    """Positions (i, j) of paired samples. Returns two int arrays."""
    if kind == 'seq':
        seen, bmap = set(), {}
        for j, k in enumerate(kb):
            if k and k not in seen:
                seen.add(k)
                bmap[k] = j
        seen_a, ia, ib = set(), [], []
        for i, k in enumerate(ka):
            if k and k not in seen_a:
                seen_a.add(k)
                if k in bmap:
                    ia.append(i)
                    ib.append(bmap[k])
        return np.array(ia, int), np.array(ib, int)
    ta = np.asarray(ka, float)
    tb = np.asarray(kb, float)
    ta = ta - ta[0]
    tb = tb - tb[0]
    order = np.argsort(tb)
    tbs = tb[order]
    ia, ib = [], []
    for i, t in enumerate(ta):
        j = np.searchsorted(tbs, t)
        cand = [c for c in (j - 1, j) if 0 <= c < len(tbs)]
        if not cand:
            continue
        c = min(cand, key=lambda c: abs(tbs[c] - t))
        if abs(tbs[c] - t) <= tol:
            ia.append(i)
            ib.append(int(order[c]))
    return np.array(ia, int), np.array(ib, int)


def rho_pair(kind, ka, va, kb, vb, tol=TOL_S):
    ia, ib = pair_index(kind, ka, kb, tol)
    if len(ia) < 2:
        return float('nan'), 0
    return pearsonr(va[ia], vb[ib])[0], len(ia)


def published():
    out = {}
    for name in ("reciprocity_stats.csv", "reciprocity_stats_indoor.csv"):
        with open(f"{BASE}/hasil/{name}") as f:
            for r in csv.DictReader(f):
                out[r['trial']] = r
    return out


def main():
    sys.path.insert(0, BASE)
    import run_pipeline_mr as P
    pub = published()
    sweep = '--sweep' in sys.argv
    fail = []

    print("rho_AB, four columns. unpair=published convention, pair=key-joined,")
    print("post-PRUNE=raw dBm of pairs surviving H-CAP on both sides, delta=post-pre.\n")
    hdr = (f"{'S':<3}{'nA':>6}{'nB':>6}{'nPair':>7}{'nKeep':>7}"
           f"{'unpair_pre':>11}{'pair_pre':>10}{'post_PRUNE':>11}{'delta':>8}"
           f"{'post_FILT':>10}{'pubHCAP':>9}")
    print(hdr)
    tab = []
    for label, key, eve_a, eve_b in SESSIONS:
        d = P.DATASETS[key]
        pa = d['alice_rssi']
        pb = d['bob_rssi'].replace(P.BOB_DATA_MAIN, P.ALICE_DATA_MAIN).replace(P.BOB_DATA_HOLDOUT, P.ALICE_DATA_HOLDOUT)
        ka, va, kind = rows(pa)
        kb, vb, _ = rows(pb)
        ha = hcap_values(f"{BASE}/hasil/harvest/{key}/alice_hcap_output.csv")
        hb = hcap_values(f"{BASE}/hasil/harvest/{key}/bob_hcap_output.csv")
        sa = block_states(f"{BASE}/hasil/harvest/{key}/alice_hcap_statelog.csv")
        sb = block_states(f"{BASE}/hasil/harvest/{key}/bob_hcap_statelog.csv")
        if len(ha) != len(va) or len(hb) != len(vb):
            fail.append(f"{label}: harvest rows {len(ha)}/{len(hb)} vs raw {len(va)}/{len(vb)}")

        u_pre = pearson_truncated(va, vb)
        if abs(u_pre - float(pub[label]['rho_AB_raw'])) > 1e-4:
            fail.append(f"{label}: unpaired rho_AB {u_pre:.4f} != published")

        ia, ib = pair_index(kind, ka, kb)
        p_pre = pearsonr(va[ia], vb[ib])[0]
        if abs(p_pre - KNOWN_PAIRED[label]) > 0.002:
            fail.append(f"{label}: paired rho_AB {p_pre:.4f} vs known {KNOWN_PAIRED[label]}")

        keep = np.array([sa.get(i // BS) != 'DROP' and sb.get(j // BS) != 'DROP'
                         for i, j in zip(ia, ib)])
        p_prune = pearsonr(va[ia][keep], vb[ib][keep])[0] if keep.sum() > 2 else float('nan')
        m = keep & ~np.isnan(ha[ia]) & ~np.isnan(hb[ib])
        p_filt = pearsonr(ha[ia][m], hb[ib][m])[0] if m.sum() > 2 else float('nan')
        ph = pub[label].get('rho_AB_hcap')

        print(f"{label:<3}{len(va):>6}{len(vb):>6}{len(ia):>7}{int(keep.sum()):>7}"
              f"{u_pre:>11.4f}{p_pre:>10.4f}{p_prune:>11.4f}{p_prune-p_pre:>8.4f}"
              f"{p_filt:>10.4f}" + (f"{float(ph):>9.4f}" if ph else f"{'-':>9}"))
        tab.append((label, u_pre, p_pre, p_prune, p_prune - p_pre))

        if sweep and kind == 'time':
            s = " | ".join(f"{t*1000:.0f}ms n={rho_pair(kind,ka,va,kb,vb,t)[1]}"
                           f" r={rho_pair(kind,ka,va,kb,vb,t)[0]:+.4f}"
                           for t in (0.005, 0.010, 0.050, 0.200))
            print("     tol sweep: " + s)

    # ---- Eve columns, same two conventions ----
    print("\nrho_AE and rho_BE, unpaired (published) vs paired (same join).")
    print(f"{'S':<3}{'AE_unpair':>10}{'AE_pair':>9}{'nAE':>7}"
          f"{'BE_unpair':>11}{'BE_pair':>9}{'nBE':>7}")
    for label, key, eve_a, eve_b in SESSIONS:
        d = P.DATASETS[key]
        ka, va, kind = rows(d['alice_rssi'])
        kb, vb, _ = rows(d['bob_rssi'].replace(P.BOB_DATA_MAIN, P.ALICE_DATA_MAIN).replace(P.BOB_DATA_HOLDOUT, P.ALICE_DATA_HOLDOUT))
        kea, vea, _ = rows(f"{BASE}/{eve_a}")
        keb, veb, _ = rows(f"{BASE}/{eve_b}")
        u_ae, u_be = pearson_truncated(va, vea), pearson_truncated(vb, veb)
        for got, col in ((u_ae, 'rho_AE'), (u_be, 'rho_BE')):
            if abs(got - float(pub[label][col])) > 1e-4:
                fail.append(f"{label}: unpaired {col} {got:.4f} != published {pub[label][col]}")
        p_ae, n_ae = rho_pair(kind, ka, va, kea, vea)
        p_be, n_be = rho_pair(kind, kb, vb, keb, veb)
        print(f"{label:<3}{u_ae:>10.4f}{p_ae:>9.4f}{n_ae:>7}"
              f"{u_be:>11.4f}{p_be:>9.4f}{n_be:>7}")

    # ---- aggregates the manuscript prints ----
    u = [t[1] for t in tab]
    p = [t[2] for t in tab]
    q = [t[3] for t in tab]
    dl = [t[4] for t in tab]
    print(f"\nmean unpaired, 7 outdoor (Table 6 Mean cell)   {np.mean(u[:7]):.4f}")
    print(f"mean unpaired, 11 sessions (Table 7 Total cell) {np.mean(u):.4f}")
    print(f"mean paired pre,  11 sessions                   {np.mean(p):.4f}")
    print(f"mean paired post, 11 sessions                   {np.mean(q):.4f}")
    print(f"range unpaired  {min(u):.2f}-{max(u):.2f}   range paired {min(p):.2f}-{max(p):.2f}")
    n_small = sum(1 for x in dl if abs(x) <= 0.026)
    big = sorted(((abs(x), t[0], t[2]) for x, t in zip(dl, tab)), reverse=True)[:3]
    print(f"|delta| <= 0.026 in {n_small} of 11; three largest movers "
          + ", ".join(f"{b[1]}({b[0]:.4f}, baseline {b[2]:.4f})" for b in big))

    # Table 6 Mean cell for the H-CAP column, from the seven printed values
    printed = [0.150, 0.874, 0.585, 0.296, 0.921, 0.651, 0.932]
    print(f"Table 6 rho_AB^H-CAP: printed Mean 0.644, mean of its own seven cells "
          f"{np.mean(printed):.4f}")

    if fail:
        print("\nSELF-CHECK FAILED:")
        for f_ in fail:
            print("  " + f_)
        sys.exit(1)
    print("\nall self-checks passed (unpaired rho_AB/AE/BE reproduced; harvest row "
          "counts aligned; paired rho_AB within 0.002 of known)")


if __name__ == "__main__":
    main()
