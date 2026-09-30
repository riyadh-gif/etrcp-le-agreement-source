#!/usr/bin/env python3
"""R45 — validasi resiprositas tingkat-MAC (butir 6).

Butir 6 menuntut verifikasi bahwa Alice dan Bob mengukur PERISTIWA PAKET
RESIPROKAL YANG SAMA, bukan sekadar korelasi Pearson atas jendela waktu.

Yang tersedia berbeda tajam antar kampanye:

  OUTDOOR  files/RSSI_ITS_*/{Alice,Bob}/*.csv
           kolom: frame.number, frame.time, ip.src, ip.dst, wlan_radio.signal_dbm
           TIDAK ADA pengenal paket bersama, TIDAK ADA catatan retry, dan jam
           dinding kedua tangkapan terpisah pekan serta zona waktu berbeda.
           Pemasangan tingkat-MAC MUSTAHIL pada data ini.

  INDOOR   files/indoor/<SESI>/{Alice,Bob}/*.csv
           kolom termasuk wlan.ta, wlan.ra, wlan.fc.retry, icmp.type, icmp.seq,
           frame.time_epoch. Alice merekam RSSI HANYA untuk frame yang Bob
           pancarkan (icmp.type=0, balasan) dan Bob HANYA untuk frame Alice
           (icmp.type=8, permintaan). Satu icmp.seq karenanya menamai satu
           pertukaran ping, dan kedua arahnya terukur di simpul berlawanan.
           Itu pasangan resiprokal yang teridentifikasi, bukan tebakan waktu.

Skrip ini menjalankan validasi itu untuk indoor dan melaporkan apa yang
outdoor tidak izinkan. Read-only atas files/ (SAKRAL).

Jalankan: python3 analisis/r45_resiprositas_mac_butir6.py

SALINAN HOLD-OUT (29 Sep 2026), analisis SEKUNDER CONFIG_FROZEN §2. Perubahan terhadap
r45_resiprositas_mac_butir6.py HANYA: direktori data (data_holdout/), pemetaan DIRS dan PROBING ke sepuluh
sesi HO_* (durasi dari hasil/holdout_20260929/probing_times.txt), judul cetakan, dan keluaran CSV
(env HOLDOUT_CSV). Metode pemasangan (icmp.type, retry dibuang, kemunculan pertama per icmp.seq) tidak diubah.
Bagian akhir 'OUTDOOR' (data lama tanpa icmp.seq) dibiarkan apa adanya.
"""
import csv, os, glob, math, statistics

import analysis_root as _AR; BASE = _AR.ROOT
IN = os.path.join(BASE, "data_holdout")

# Diverifikasi lewat rentang frame.time_epoch lawan PROBING_TIMES di
# run_pipeline_mr.py, bukan lewat kemiripan nama direktori.
PROBING = {"HO_LAB1": 601.88, "HO_KORIDOR": 601.81, "HO_NLOS1": 601.89,
           "HO_A1": 601.83, "HO_A2": 601.83, "HO_A3": 601.90,
           "HO_B1": 601.82, "HO_B2": 601.85, "HO_B3": 601.85, "HO_B4": 601.83}
DIRS = {k: k for k in PROBING}


def pearson(x, y):
    n = len(x)
    if n < 2:
        return float('nan')
    mx, my = sum(x) / n, sum(y) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    return sxy / math.sqrt(sxx * syy) if sxx and syy else float('nan')


def load(path, want_type):
    """{icmp.seq: (rssi, epoch)} untuk frame ber-RSSI, retry DIBUANG.

    Kemunculan pertama per seq yang dipakai; duplikat dicatat.
    """
    keep, retries, dup, norssi = {}, 0, 0, 0
    with open(path, encoding='utf-8', errors='replace') as f:
        for r in csv.DictReader(f):
            if r.get('icmp.type') != want_type:
                continue
            rssi = r.get('radiotap.dbm_antsignal', '').strip()
            if not rssi:
                norssi += 1
                continue
            if r.get('wlan.fc.retry', '0').strip() == '1':
                retries += 1
                continue
            seq = r.get('icmp.seq', '').strip()
            if not seq:
                continue
            if seq in keep:
                dup += 1
                continue
            try:
                keep[seq] = (float(rssi.split(',')[0]), float(r['frame.time_epoch']))
            except ValueError:
                continue
    return keep, retries, dup, norssi


print("=" * 78)
print("R45 (hold-out) — validasi resiprositas tingkat-MAC, sepuluh sesi hold-out")
print("=" * 78)

rows = []
for d, label in DIRS.items():
    ap = glob.glob(os.path.join(IN, d, "Alice", "*.csv"))
    bp = glob.glob(os.path.join(IN, d, "Bob", "*.csv"))
    if not ap or not bp:
        print(f"  {label}: berkas tak lengkap, dilewati")
        continue
    # Alice mengukur pancaran BOB (balasan, type 0); Bob mengukur pancaran ALICE (type 8)
    A, a_ret, a_dup, _ = load(ap[0], '0')
    B, b_ret, b_dup, _ = load(bp[0], '8')

    span = max(e for _, e in A.values()) - min(e for _, e in A.values())
    ok = abs(span - PROBING[label]) < 5.0

    common = sorted(set(A) & set(B), key=int)
    xa = [A[s][0] for s in common]
    xb = [B[s][0] for s in common]
    dt = [abs(A[s][1] - B[s][1]) for s in common]
    r = pearson(xa, xb)
    rows.append(dict(label=label, na=len(A), nb=len(B), paired=len(common),
                     rho=r, ret=a_ret + b_ret, dup=a_dup + b_dup,
                     dt_med=statistics.median(dt) if dt else float('nan'),
                     dt_p95=sorted(dt)[int(.95 * len(dt))] if dt else float('nan'),
                     span=span, span_ok=ok))

print(f"\n{'sesi':<12} {'A rec':>6} {'B rec':>6} {'berpasangan':>11} {'rho_AB':>7} "
      f"{'retry dibuang':>13} {'dt median':>10} {'dt p95':>8}")
for r in rows:
    print(f"{r['label']:<12} {r['na']:>6} {r['nb']:>6} {r['paired']:>11} "
          f"{r['rho']:>7.4f} {r['ret']:>13} {r['dt_med']*1000:>8.1f}ms {r['dt_p95']*1000:>6.1f}ms")

print("\nVerifikasi pemetaan direktori ke label (rentang epoch lawan PROBING_TIMES):")
for r in rows:
    print(f"  {r['label']:<12} rentang {r['span']:.2f}s lawan {PROBING[r['label']]:.2f}s  "
          f"{'COCOK' if r['span_ok'] else 'TIDAK COCOK'}")

tot_p = sum(r['paired'] for r in rows)
tot_a = sum(r['na'] for r in rows)
print(f"\nTotal pasangan resiprokal teridentifikasi: {tot_p} "
      f"({100*tot_p/tot_a:.1f}% dari sampel ber-RSSI sisi Alice)")
print(f"Retry dibuang seluruhnya: {sum(r['ret'] for r in rows)}")
print(f"rho_AB berpasangan-MAC: {min(r['rho'] for r in rows):.4f} sampai "
      f"{max(r['rho'] for r in rows):.4f}")
if os.environ.get('HOLDOUT_CSV'):
    with open(os.environ['HOLDOUT_CSV'], 'w', newline='') as _f:
        _w = csv.DictWriter(_f, fieldnames=list(rows[0].keys())); _w.writeheader(); _w.writerows(rows)

print("\n" + "=" * 78)
print("OUTDOOR — kenapa validasi yang sama tidak bisa dijalankan")
print("=" * 78)
for pat, name in ((f"{BASE}/files/RSSI_ITS_AULIA_preprocessed", "AULIA"),
                  (f"{BASE}/files/RSSI_ITS_MITA_preprocessed", "MITA")):
    a = sorted(glob.glob(f"{pat}/Alice/*.csv"))[0]
    b = sorted(glob.glob(f"{pat}/Bob/*.csv"))[0]
    ha = open(a).readline().strip()
    first_a = open(a).readlines()[1].split(',')[1].strip('"')
    first_b = open(b).readlines()[1].split(',')[1].strip('"')
    print(f"\n  {name}  kolom: {ha}")
    print(f"    stempel waktu pertama Alice : {first_a}")
    print(f"    stempel waktu pertama Bob   : {first_b}")
print("\n  Tak ada icmp.seq, tak ada wlan.ta/ra, tak ada wlan.fc.retry.")
print("  frame.number bersifat lokal per tangkapan, bukan pengenal bersama.")
print("  Jam dinding kedua tangkapan tidak berbagi acuan, jadi pemasangan")
print("  hanya mungkin lewat indeks sampel relatif -- persis yang butir 6 tolak.")
