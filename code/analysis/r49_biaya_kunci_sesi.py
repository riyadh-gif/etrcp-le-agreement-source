#!/usr/bin/env python3
"""R49 — biaya pemulihan KUNCI SESI dari data pencacahan R33.

Temuan A2 (R48): naskah melaporkan biaya pencacahan PER RONDE lalu menulis
"No unconditional leakage figure replaces them", sehingga terbaca sebagai
tak-terkuantifikasi padahal yang terjadi adalah terbobol.

Tiap ronde diverifikasi terpisah oleh komitmennya sendiri, jadi lawan yang
memulihkan SELURUH ronde yang diumumkan sebuah sesi memegang, khususnya, PIN
ronde-ronde yang penerima pulihkan, berikut digest rank-order yang menggarami
HKDF. Bersama sigma_ss yang publik di OH_i, itu seluruh masukan pool.

Biaya = jumlah kandidat yang diuji atas seluruh ronde sesi itu.

Populasi: konfigurasi tergerbang-kanal (mean/bin-32), 78 ronde, 15 outdoor +
63 indoor. BUKAN konfigurasi asli — lihat koreksi R48.

Sumber: dokumen/temuan/R33_hasil.md (tabel per-ronde), dihasilkan parse_r33.py
dari enumerator C.

Jalankan: python3 analisis/r49_biaya_kunci_sesi.py
"""
import re, math, os, collections

import analysis_root as _AR
SRC = os.path.join(_AR.ROOT,
                   "dokumen", "temuan", "R33_hasil.md")
BUDGET_LOG2 = 26.6          # anggaran 10^8 kandidat

rows = []
for line in open(SRC):
    p = [x.strip() for x in line.split('|')]
    if len(p) > 7 and re.match(r'^[A-Z][A-Z_0-9]+$', p[1]) and p[4] in ('ya', '>=anggaran'):
        rows.append((p[1], p[4] == 'ya', float(p[6].replace('2^', ''))))

per = collections.defaultdict(list)
for sess, recovered, log2c in rows:
    per[sess].append((recovered, log2c))

print("=" * 66)
print("R49 — biaya pemulihan kunci sesi, konfigurasi tergerbang-kanal")
print("=" * 66)
print(f"\nSumber: {os.path.relpath(SRC)}  |  anggaran per ronde: 2^{BUDGET_LOG2}")
print(f"Ronde termuat: {len(rows)}  (harus 78)\n")
print(f"{'sesi':<12} {'ronde':>5} {'jatuh':>5} {'semua':>6} {'biaya kunci sesi':>18}")

full = []
for sess in sorted(per):
    v = per[sess]
    n, k = len(v), sum(1 for r, _ in v if r)
    if k == n:
        total = math.log2(sum(2 ** lg for _, lg in v))
        full.append((sess, n, total))
        print(f"  {sess:<10} {n:>5} {k:>5} {'ya':>6} {'2^' + f'{total:.1f}':>18}")
    else:
        print(f"  {sess:<10} {n:>5} {k:>5} {'tidak':>6} {'--':>18}")

out = [s for s, _, _ in full if not s.startswith("IN_")]
print(f"\nSesi yang SELURUH rondenya jatuh dalam anggaran: {len(full)} dari {len(per)}")
print(f"  outdoor: {len(out)} dari 7   indoor: {len(full)-len(out)} dari 4")
if full:
    lo = min(t for _, _, t in full); hi = max(t for _, _, t in full)
    print(f"  rentang biaya kunci sesi: 2^{lo:.1f} sampai 2^{hi:.1f}")
    print(f"\nKALIMAT UNTUK NASKAH: dalam {len(full)} dari {len(per)} sesi, setiap ronde")
    print(f"yang diumumkan jatuh dalam anggaran, jadi kunci sesi 256-bit dapat dipulihkan")
    print(f"dengan 2^{lo:.1f} sampai 2^{hi:.1f} uji kandidat.")
