#!/usr/bin/env python3
"""Sejajarkan blok H-CAP Alice-Bob sebelum menghitung Pr[l_A != l_B]  (R1.3).

Kenapa perlu: Alice dan Bob menangkap cacah sampel berbeda karena packet loss
(mis. MITA_S1 1.211 vs 1.177). H-CAP memotong blok tiap BLOCK_SIZE=50 sampel
pada aliran MASING-MASING, jadi menyejajarkan lewat block_idx menumpuk drift ke
ujung dan menghasilkan Pr[l_A != l_B] yang terlalu besar.

Cara benar: petakan tiap blok kembali ke sampel penyusunnya, lalu ke kunci
bersama yang dicatat kedua sisi:
  - indoor  : icmp.seq          (persis)
  - outdoor : frame.time        (dicocokkan dalam toleransi)
Blok Alice dipasangkan ke blok Bob yang irisan kuncinya terbesar.

Keluaran: hasil/hcap_agreement_aligned.csv
"""
import csv, os, sys, json, re
from datetime import datetime

import analysis_root as _AR; BASE = _AR.ROOT
BLOCK_SIZE = 50                     # hcap_alice.py:23
TOL_S = 0.050                       # toleransi pencocokan timestamp outdoor

LEGIT = ["AULIA_S1","AULIA_S2","AULIA_S3","MITA_S1","MITA_S2","MITA_S3","MITA_S4",
         "IN_LAB1","IN_KORIDOR","IN_NLOS1","IN_NLOS2"]


def scenario_files():
    """Ambil pemetaan skenario -> (csv Alice, csv Bob) dari run_pipeline_mr.py,
    lalu petakan path Bob ke salinan lokal."""
    sys.path.insert(0, BASE)
    import run_pipeline_mr as P
    out = {}
    for s in LEGIT:
        d = P.DATASETS.get(s)
        if not d:
            continue
        a = d["alice_rssi"]
        b = d["bob_rssi"].replace(P.BOB_DATA_MAIN, P.ALICE_DATA_MAIN).replace(P.BOB_DATA_HOLDOUT, P.ALICE_DATA_HOLDOUT)
        out[s] = (a, b)
    return out


def _sig_col(fields):
    for c in fields:
        if 'signal_dbm' in c or ('dbm' in c.lower() and 'signal' in c.lower()):
            return c
    for c in fields:
        if 'dbm' in c.lower() or 'rssi' in c.lower():
            return c
    return fields[-1] if fields else None


def _parse_time(v):
    v = v.strip().strip('"')
    try:                                   # frame.time_epoch
        return float(v)
    except ValueError:
        pass
    # "Sep 18, 2025 12:24:25.513987582 WIB"
    m = re.match(r'([A-Za-z]{3}\s+\d{1,2}, \d{4} \d{2}:\d{2}:\d{2}\.\d+)', v)
    if not m:
        return None
    t = m.group(1)
    whole, frac = t.split('.')
    dt = datetime.strptime(" ".join(whole.split()), "%b %d, %Y %H:%M:%S")
    return dt.timestamp() + float("0." + frac[:9])


def sample_keys(path):
    """Kunci per sampel, urutannya PERSIS seperti prepare_hcap_input():
    baris berurutan, kolom dbm tak kosong."""
    with open(path) as f:
        rd = csv.DictReader(f)
        fields = rd.fieldnames or []
        sig = _sig_col(fields)
        seq = next((c for c in fields if c.strip().lower() == 'icmp.seq'), None)
        tcol = next((c for c in fields
                     if c.strip().lower() in ('frame.time_epoch', 'frame.time')), None)
        keys, kind = [], ('seq' if seq else 'time')
        for row in rd:
            val = (row.get(sig) or '').strip().strip('"')
            if val.lower().endswith(' dbm'):
                val = val[:-4].strip()
            if not val:
                continue
            if seq:
                k = (row.get(seq) or '').strip().strip('"')
                keys.append(k if k else None)
            elif tcol:
                keys.append(_parse_time(row.get(tcol) or ''))
            else:
                keys.append(None)
    return keys, kind


def blocks_of(keys):
    """Blok b -> himpunan kunci penyusunnya."""
    out = []
    for b in range((len(keys) + BLOCK_SIZE - 1) // BLOCK_SIZE):
        out.append([k for k in keys[b*BLOCK_SIZE:(b+1)*BLOCK_SIZE] if k is not None])
    return out


def states(path):
    with open(path) as f:
        return {int(r['block_idx']): r['state'] for r in csv.DictReader(f)}


def pair_blocks(ba, bb, kind):
    """Pasangkan blok Alice ke blok Bob beririsan kunci terbesar."""
    pairs = []
    if kind == 'seq':
        bob_sets = [set(x) for x in bb]
        for i, ka in enumerate(ba):
            sa = set(ka)
            if not sa:
                continue
            j, best = max(((j, len(sa & sb)) for j, sb in enumerate(bob_sets)),
                          key=lambda t: t[1], default=(None, 0))
            if best > 0:
                pairs.append((i, j, best, len(sa)))
    else:
        spans = [(min(x), max(x)) for x in bb if x]
        idx = [j for j, x in enumerate(bb) if x]
        for i, ka in enumerate(ba):
            if not ka:
                continue
            lo, hi = min(ka), max(ka)
            best_j, best_ov = None, 0.0
            for j, (blo, bhi) in zip(idx, spans):
                ov = min(hi, bhi) - max(lo, blo)
                if ov > best_ov:
                    best_j, best_ov = j, ov
            if best_j is not None and best_ov > 0:
                pairs.append((i, best_j, round(best_ov, 3), round(hi - lo, 3)))
    return pairs


def main():
    files = scenario_files()
    rows = []
    print(f"{'skenario':<13}{'kunci':>7}{'blok A':>8}{'blok B':>8}"
          f"{'terpasang':>11}{'beda':>7}{'Pr[lA!=lB]':>12}")
    for s in LEGIT:
        if s not in files:
            print(f"{s:<13} LEWAT: tidak ada di DATASETS"); continue
        fa, fb = files[s]
        H = f"{BASE}/hasil/harvest/{s}"
        sa_p, sb_p = f"{H}/alice_hcap_statelog.csv", f"{H}/bob_hcap_statelog.csv"
        if not all(os.path.exists(p) for p in (fa, fb, sa_p, sb_p)):
            miss = [p for p in (fa, fb, sa_p, sb_p) if not os.path.exists(p)]
            print(f"{s:<13} LEWAT: hilang {os.path.basename(miss[0])}"); continue
        ka, kind_a = sample_keys(fa)
        kb, kind_b = sample_keys(fb)
        kind = kind_a if kind_a == kind_b else 'time'
        if kind == 'time':
            # Jam kedua node tidak tersinkron pada kampanye outdoor: berkas Alice
            # bertanggal 18 Sep WIB, berkas Bob 3 Okt BST, selisih 15 hari, sisa
            # sistem tanpa NTP. Korelasi Pearson A-B 0,25-0,70 membuktikan
            # traces-nya tetap resiprokal, jadi yang salah jamnya, bukan datanya.
            # Menormalkan ke detik sejak sampel pertama menghapus offset itu.
            for kk in (ka, kb):
                base = next((x for x in kk if x is not None), None)
                if base is not None:
                    for i, x in enumerate(kk):
                        if x is not None:
                            kk[i] = x - base
        ba, bb = blocks_of(ka), blocks_of(kb)
        SA, SB = states(sa_p), states(sb_p)
        pairs = pair_blocks(ba, bb, kind)
        n = diff = 0
        for i, j, _, _ in pairs:
            if i in SA and j in SB:
                n += 1
                diff += (SA[i] != SB[j])
        p = diff / n if n else float('nan')
        print(f"{s:<13}{kind:>7}{len(ba):>8}{len(bb):>8}{n:>11}{diff:>7}{p:>12.4f}")
        rows.append(dict(scenario=s, key_kind=kind, blocks_alice=len(ba),
                         blocks_bob=len(bb), pairs=n, disagree=diff,
                         pr_disagree=round(p, 6) if n else ''))
    out = f"{BASE}/hasil/hcap_agreement_aligned.csv"
    if rows:
        with open(out, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader(); w.writerows(rows)
        tot_n = sum(r['pairs'] for r in rows); tot_d = sum(r['disagree'] for r in rows)
        print(f"\nGABUNGAN  n={tot_n}  beda={tot_d}  Pr={tot_d/tot_n:.4f}" if tot_n else "")
        print(f"Disimpan: {out}")


if __name__ == "__main__":
    main()
