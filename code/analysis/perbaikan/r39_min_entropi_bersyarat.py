#!/usr/bin/env python3
"""R39 — butir 2: bangun min-entropi bersyarat rank order, bukan sekadar menamainya.

BUTIR 2 (REJECTQ1): "...never establishes sufficient conditional min-entropy of those
rank orders given the public transcript and adversarial side information; Lemma 4
therefore does not justify the asserted commitment-hiding bound."

Menarik Lemma saja tidak menutup butir 2 — itu memindahkan lubang. Butir 2 tertutup
hanya bila besaran yang diminta benar-benar DITAKSIR dari data, dengan metode dan batas
yang dinyatakan. Itu yang skrip ini kerjakan.

BESARAN. Min-entropi rerata (Dodis-Reyzin-Smith):
    H~_inf(X | Z) = -log2( E_z [ max_x P(X=x | Z=z) ] )
Penaksir plug-in: proporsi ronde di mana TEBAKAN TUNGGAL TERBAIK penyerang benar.

TIGA PENGKONDISIAN:
  (a) tanpa syarat        H~_inf(RO1), H~_inf(RO2), H~_inf(RO1,RO2)
  (b) atas transkrip      H~_inf(RO2 | RO1)  -- korelasi yang R31 ukur
  (c) atas info Eve       H~_inf(RO1,RO2 | Z_Eve), Z_Eve = RO hasil ukur Eve sendiri

STRATEGI PENYERANG. Penyerang memilih yang terbaik, jadi diambil MAX atas:
  - tebak RO hasil ukurannya sendiri (butuh kanal berkorelasi)
  - tebak nilai RO yang paling sering muncul global (tanpa kanal sama sekali)
Mengabaikan strategi kedua akan melebihkan keamanan.

ARAH KONSERVATIF. Untuk klaim keamanan dibutuhkan BATAS BAWAH H, yaitu BATAS ATAS p.
Dipakai batas atas Clopper-Pearson 95% (binomial eksak, tanpa scipy). Bila cacah
kejadian nol, batas atas ~ 3/n ("rule of three") muncul sendiri dari rumus yang sama.

BIAS. Penaksir plug-in max-prob BIAS KE ATAS pada sampel kecil, jadi H plug-in bias ke
BAWAH (pesimistis untuk keamanan = arah aman). Batas Clopper-Pearson menyatakan
ketidakpastiannya secara eksplisit. Keduanya dilaporkan.

Nol Bob, nol files/, nol .tex. Jalankan:
  python3 analisis/perbaikan/r39_min_entropi_bersyarat.py
"""
import csv, glob, math, os
from collections import Counter

M = 8
import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
ROOT = _AR.ROOT


# ---------------------------------------------------------------- statistik
def binom_cdf(k, n, p):
    """P(X <= k) untuk X ~ Binomial(n, p)."""
    if p <= 0:
        return 1.0
    if p >= 1:
        return 0.0 if k < n else 1.0
    tot = 0.0
    for i in range(k + 1):
        tot += math.comb(n, i) * (p ** i) * ((1 - p) ** (n - i))
    return min(1.0, tot)


def cp_upper(k, n, alpha=0.05):
    """Batas ATAS Clopper-Pearson 95% untuk p. Memberi batas BAWAH pada H.
    Dipakai bila ingin MENJAMIN keamanan minimum."""
    if n == 0 or k >= n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if binom_cdf(k, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return hi


def cp_lower(k, n, alpha=0.05):
    """Batas BAWAH Clopper-Pearson 95% untuk p: p terkecil dengan P(X >= k) = alpha.
    Memberi batas ATAS pada H. INI yang dipakai untuk MENUNJUKKAN KELEMAHAN."""
    if n == 0 or k <= 0:
        return 0.0
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        # P(X >= k) = 1 - P(X <= k-1)
        if (1.0 - binom_cdf(k - 1, n, mid)) < alpha:
            lo = mid
        else:
            hi = mid
    return lo


def h_min(p):
    return float('inf') if p <= 0 else -math.log2(p)


def lapor(nama, k, n):
    """H = taksiran titik. Hhi = batas ATAS H (arah menunjukkan kelemahan).
    Hlo = batas BAWAH H (arah menjamin keamanan)."""
    p = k / n if n else 0.0
    pu, pl = cp_upper(k, n), cp_lower(k, n)
    return dict(nama=nama, k=k, n=n, p=p, H=h_min(p),
                pu=pu, Hlo=h_min(pu), pl=pl, Hhi=h_min(pl))


# ---------------------------------------------------------------- data
def muat(harvest, eve=False):
    """-> {(sesi_dasar, block_idx): (RO1_str, RO2_str)} untuk ronde M=8."""
    out = {}
    for f in sorted(glob.glob(f'{harvest}/*/alice_groundtruth_PINs.csv')):
        sess = f.split('/')[-2]
        is_eve = 'EVE' in sess
        if is_eve != eve:
            continue
        if is_eve:
            base = ('IN_' + sess[len('IN_EVE_'):]) if sess.startswith('IN_EVE_') \
                else sess.replace('_EVE', '')
        else:
            base = sess
        for r in csv.DictReader(open(f)):
            a, b = r['RO1'], r['RO2']
            if len(a.split(',')) != M or len(b.split(',')) != M:
                continue
            out[(base, int(r['block_idx']))] = (a, b)
    return out


# ---------------------------------------------------------------- analisis
def analisis(harvest, label):
    sah, eve = muat(harvest, False), muat(harvest, True)
    n = len(sah)
    if n == 0:
        return
    ro1 = [v[0] for v in sah.values()]
    ro2 = [v[1] for v in sah.values()]
    pair = list(sah.values())

    print("=" * 92)
    print(f"{label}  —  {n} ronde sah M=8, {len(eve)} ronde Eve")
    print("=" * 92)

    print("\n(a) TANPA SYARAT — seberapa timpang rank order itu sendiri")
    hdr = (f"{'besaran':<12}{'nilai unik':>11}{'tersering':>11}{'p':>9}"
           f"{'H titik':>9}{'H<= (95%)':>11}{'H>= (95%)':>11}")
    print(hdr); print('-' * len(hdr))
    for nama, seq in (('RO1', ro1), ('RO2', ro2), ('(RO1,RO2)', pair)):
        c = Counter(seq)
        b = lapor(nama, max(c.values()), n)
        print(f"{nama:<12}{len(c):>11}{b['k']:>11}{b['p']:>9.3f}"
              f"{b['H']:>9.2f}{b['Hhi']:>11.2f}{b['Hlo']:>11.2f}")
    print("  H<= : batas ATAS entropi (arah MENUNJUKKAN KELEMAHAN — ini yang dikutip)")
    print("  H>= : batas BAWAH entropi (arah menjamin keamanan)")
    print(f"  Pembanding seragam: H_inf(RO)=log2(8!)={math.log2(math.factorial(M)):.1f} bit; "
          f"pasangan={2*math.log2(math.factorial(M)):.1f} bit")

    print("\n(b) ATAS TRANSKRIP — RO2 diberikan RO1 (korelasi R31)")
    sama = sum(1 for a, b in pair if a == b)
    b_ = lapor('RO2|RO1', sama, n)
    print(f"  ronde dengan RO2 == RO1 : {sama}/{n} = {b_['p']:.3f}")
    print(f"  H~_inf(RO2|RO1) titik   : {b_['H']:.2f} bit   "
          f"(H<= {b_['Hhi']:.2f} | H>= {b_['Hlo']:.2f}, 95%)")

    print("\n(c) ATAS INFORMASI-SAMPING EVE — Z_Eve = RO hasil ukur Eve sendiri")
    both = [k for k in sah if k in eve]
    if not both:
        print("  tak ada blok beririsan; lewati.")
        return
    ne = len(both)
    s1 = (sum(1 for k in both if eve[k][0] == sah[k][0]),
          sum(1 for k in both if eve[k][1] == sah[k][1]),
          sum(1 for k in both if eve[k] == sah[k]))
    top1 = Counter(ro1).most_common(1)[0][0]
    top2 = Counter(ro2).most_common(1)[0][0]
    topp = Counter(pair).most_common(1)[0][0]
    s2 = (sum(1 for k in both if sah[k][0] == top1),
          sum(1 for k in both if sah[k][1] == top2),
          sum(1 for k in both if sah[k] == topp))

    print(f"  blok beririsan: {ne}")
    hdr2 = (f"{'target':<12}{'Eve tebak diri':>16}{'tebak global':>14}"
            f"{'MAX k':>8}{'p':>8}{'H titik':>9}{'H<= (95%)':>11}")
    print(hdr2); print('-' * len(hdr2))
    for nama, a, b in (('RO1', s1[0], s2[0]), ('RO2', s1[1], s2[1]),
                       ('(RO1,RO2)', s1[2], s2[2])):
        r = lapor(nama, max(a, b), ne)
        print(f"{nama:<12}{a:>16}{b:>14}{r['k']:>8}{r['p']:>8.3f}"
              f"{r['H']:>9.2f}{r['Hhi']:>11.2f}")
    print("  (penyerang memilih strategi terbaik, jadi dipakai MAX dari kedua kolom)")
    print("  Strategi Eve yang lebih baik akan MENAIKKAN p dan MENURUNKAN H, jadi")
    print("  angka di atas adalah BATAS ATAS entropi — bukan taksiran netral.")


def main():
    print("R39 — butir 2: min-entropi bersyarat rank order, DITAKSIR dari data (LURING)\n")
    print("Definisi: H~_inf(X|Z) = -log2( E_z[ max_x P(X=x|Z=z) ] )  (Dodis-Reyzin-Smith)")
    print("Penaksir: proporsi ronde di mana tebakan TUNGGAL terbaik penyerang benar.")
    print("Batas Clopper-Pearson 95% DUA ARAH. Yang dikutip untuk butir 2 adalah")
    print("H<= (batas ATAS entropi), karena yang ditunjukkan adalah KELEMAHAN.\n")

    for h, lab in ((os.path.join(ROOT, 'hasil', 'harvest.prev'),
                    'POPULASI UTAMA: harvest.prev (sampel besar)'),
                   (os.path.join(ROOT, 'hasil', 'harvest'),
                    'SILANG-PERIKSA: harvest (populasi R31/R33)')):
        if os.path.isdir(h):
            analisis(h, lab)
            print()

    print("=" * 92)
    print("CARA MEMBACA — dan batas yang WAJIB dinyatakan di naskah")
    print("=" * 92)
    print("""
  1. Min-entropi mengukur TEBAKAN TUNGGAL terbaik; faktor kerja R33 mengukur MEDIAN.
     Pada distribusi timpang keduanya berbeda jauh, dan keduanya benar. Jangan
     substitusi satu untuk yang lain (itu keberatan butir 8).
  2. Penaksir plug-in max-prob bias KE ATAS pada sampel kecil -> H bias ke BAWAH.
     Arah itu aman untuk klaim keamanan, tetapi tetap harus dinyatakan.
  3. Kolom 'H bawah95' yang boleh dikutip sebagai jaminan; kolom plug-in adalah
     taksiran titik.
  4. Pengkondisian (c) memakai SATU posisi/antena Eve yang terekam. Eve lain bisa
     lebih baik atau lebih buruk. Bukan batas atas universal.
  5. Ronde di sini adalah ronde Layer-1 yang Alice umumkan; kunci sesi menggabungkan
     beberapa blok, jadi entropi gabungan bukan sekadar penjumlahan angka per blok
     bila blok tak independen (belum diuji).
""")


if __name__ == '__main__':
    main()
