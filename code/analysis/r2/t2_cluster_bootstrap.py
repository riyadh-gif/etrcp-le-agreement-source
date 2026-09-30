#!/usr/bin/env python3
"""R1-4 / R2-4: ketidakpastian sadar-klaster untuk angka utama kampanye pertama (sebelas sesi).

Metode = metode hold-out (hasil/holdout_20260929/statistik_holdout.py): unit = sesi, resampel sesi
dengan pengembalian DI DALAM kampanye, statistik = rasio gabungan sum(M)/sum(R), 10 000 ulangan,
seed 20260929, interval persentil 95%. Untuk angka gabungan dua kampanye (136/514) resampel
berstrata: 7 sesi outdoor dari outdoor dan 4 sesi indoor dari indoor, lalu digabung.
Selisih Bob - penyerang dihitung berpasangan di dalam sesi (ronde yang sama).

Masukan (read-only):
  hasil/e35/legit_rounds.csv                          514 ronde asli: bob_ok, ok_grid_*, ok_identitas
  hasil/harvest_pra_ablasi_20260828/<S>/bob_decapsulation_results.csv   gerbang: M/R per sesi
  hasil/bagian4/harvest_mean32x/<S>_*/bob_decapsulation_results.csv      7 dari 14 (P259)
  hasil/bagian4/penyerang_outdoor.txt                  penyerang mean32x (semua 0)
Keluaran: stdout (disalin ke hasil/analisis_r2/t2_keluaran.txt) dan t2_per_sesi.csv.
Pakai: python3 hasil/analisis_r2/t2_cluster_bootstrap.py > hasil/analisis_r2/t2_keluaran.txt
"""
import csv, glob, math, os
import numpy as np
from scipy.stats import beta, norm

import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
ROOT = _AR.ROOT
OUT = f'{ROOT}/hasil/analisis_r2'
LAB = [('A1', 'AULIA_S1'), ('A2', 'AULIA_S2'), ('A3', 'AULIA_S3'), ('B1', 'MITA_S1'), ('B2', 'MITA_S2'),
       ('B3', 'MITA_S3'), ('B4', 'MITA_S4'), ('C', 'IN_LAB1'), ('D', 'IN_KORIDOR'), ('E', 'IN_NLOS1'), ('F', 'IN_NLOS2')]
OUTD = [l for l, _ in LAB[:7]]; IND = [l for l, _ in LAB[7:]]
GRID = (-16, -30, -40, -50, -60, -75)
REPS, SEED = 10000, 20260929
OK = lambda r: r == 'HASH_VERIFIED' or r.startswith('CORRECTED')


def rows(p):
    with open(p) as f:
        return list(csv.DictReader(f))


def wilson(k, n, z=norm.ppf(0.975)):
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def cp(k, n, a=0.05):
    lo = 0.0 if k == 0 else beta.ppf(a / 2, k, n - k + 1)
    hi = 1.0 if k == n else beta.ppf(1 - a / 2, k + 1, n - k)
    return lo, hi


def boot(strata, num, den, sub=None):
    """strata: list of lists of per-session dicts. Statistik (sum num - sum sub)/sum den."""
    rng = np.random.default_rng(SEED); st = []
    arrs = [(np.array([s[num] for s in g], float), np.array([s[den] for s in g], float),
             np.array([s[sub] for s in g], float) if sub else None) for g in strata]
    for _ in range(REPS):
        n = d = 0.0
        for M, N, S in arrs:
            i = rng.integers(0, len(M), len(M)); n += M[i].sum() - (S[i].sum() if S is not None else 0); d += N[i].sum()
        if d: st.append(n / d)
    pt = sum(M.sum() - (S.sum() if S is not None else 0) for M, _, S in arrs) / sum(N.sum() for _, N, _ in arrs)
    lo, hi = np.percentile(st, [2.5, 97.5])
    return pt, lo, hi


def loso(group, num, den, sub=None):
    """Rentang rasio gabungan bila satu sesi dikeluarkan (jackknife, deskriptif)."""
    v = []
    for j in range(len(group)):
        g = [s for i, s in enumerate(group) if i != j]
        v.append((sum(s[num] for s in g) - (sum(s[sub] for s in g) if sub else 0)) / sum(s[den] for s in g))
    return min(v), max(v)


def main():
    # ---------------- konfigurasi asli, per sesi
    e35 = rows(f'{ROOT}/hasil/e35/legit_rounds.csv')
    S = {}
    for lab, scen in LAB:
        er = [r for r in e35 if r['S'] == lab]
        dec = rows(f'{ROOT}/hasil/harvest_pra_ablasi_20260828/{scen}/bob_decapsulation_results.csv')
        assert len(dec) == len(er) and sum(OK(r['reason']) for r in dec) == sum(int(r['bob_ok']) for r in er), lab
        s = dict(S=lab, R=len(er), M=sum(int(r['bob_ok']) for r in er),
                 unavail=sum(r['reason'] == 'BLOCK_UNAVAILABLE' for r in dec),
                 ident=sum(int(r['ok_identitas']) for r in er),
                 k50=sum(int(r['ok_grid_-50']) for r in er),
                 k3=sum(any(int(r[f'ok_grid_{L}']) for L in (-30, -50, -75)) for r in er),
                 k6=sum(int(r['ok_grid_any']) for r in er),
                 both6=sum(int(r['ok_grid_any']) and int(r['bob_ok']) for r in er))
        S[lab] = s
    o = [S[l] for l in OUTD]; i = [S[l] for l in IND]
    tot = lambda g, k: sum(s[k] for s in g)
    assert (tot(o, 'M'), tot(o, 'R'), tot(o, 'k6'), tot(i, 'M'), tot(i, 'R'), tot(i, 'k6')) == (24, 94, 20, 112, 420, 221)

    # ---------------- mean32x (P259: 7 dari 14)
    m32 = {}
    for lab, scen in LAB[:7]:
        d = glob.glob(f'{ROOT}/hasil/bagian4/harvest_mean32x/{scen}_*')
        assert len(d) == 1, scen
        dec = rows(f'{d[0]}/bob_decapsulation_results.csv')
        m32[lab] = dict(S=lab, R=len(dec), RB=sum(r['reason'] != 'BLOCK_UNAVAILABLE' for r in dec),
                        M=sum(OK(r['reason']) for r in dec), att=0)
    mo = [m32[l] for l in OUTD]
    assert (tot(mo, 'R'), tot(mo, 'RB'), tot(mo, 'M')) == (15, 14, 7)
    att_txt = open(f'{ROOT}/hasil/bagian4/penyerang_outdoor.txt').read().splitlines()[-1]
    assert att_txt.count('M=0/15') == 8, att_txt   # 6 level + identitas + eve: semua 0/15

    P = print
    P('R1-4 / R2-4  cluster bootstrap sebelas sesi kampanye pertama')
    P(f'unit = sesi; resampel di dalam kampanye; rasio gabungan; {REPS} ulangan; seed {SEED}; persentil 95%')
    P(f'jumlah multiset sesi berbeda: outdoor k=7 -> {math.comb(13, 7)}, indoor k=4 -> {math.comb(7, 4)}\n')

    P('--- per sesi, konfigurasi asli (sumber e35/legit_rounds.csv; M/R digerbang ke harvest_pra_ablasi) ---')
    P('sesi   R   M_Bob  unavail  ident  konst-50  kisi3  kisi6  irisan(Bob&kisi6)  Bob/R   kisi6/R  (Bob-kisi6)/R')
    for s in o + i:
        P(f"{s['S']:<4}{s['R']:>5}{s['M']:>6}{s['unavail']:>8}{s['ident']:>7}{s['k50']:>9}{s['k3']:>7}{s['k6']:>7}{s['both6']:>12}"
          f"      {s['M']/s['R']:.3f}   {s['k6']/s['R']:.3f}   {(s['M']-s['k6'])/s['R']:+.3f}")
    P('\nsesi dengan kisi6 > Bob: outdoor %d/7, indoor %d/4' % (sum(s['k6'] > s['M'] for s in o), sum(s['k6'] > s['M'] for s in i)))
    P('sesi dengan Bob > kisi6: outdoor %d/7, indoor %d/4' % (sum(s['M'] > s['k6'] for s in o), sum(s['M'] > s['k6'] for s in i)))

    P('\n--- tabel utama: per ronde (naskah) lawan cluster bootstrap ---')
    def line(name, strata, num, den, sub=None, k=None, n=None, groups=None):
        pt, lo, hi = boot(strata, num, den, sub)
        w = ''
        if k is not None:
            wl, wh = wilson(k, n); w = f'Wilson [{wl:.4f}, {wh:.4f}]'
        js = ''
        if groups is not None:
            a, b = loso(groups, num, den, sub); js = f'  LOSO [{a:.3f}, {b:.3f}]'
        P(f'{name:<44} {pt:+.4f}  cluster [{lo:+.4f}, {hi:+.4f}]  {w}{js}')
    line('admission 136/514 (strata out+in)', [o, i], 'M', 'R', k=136, n=514)
    line('admission outdoor 24/94', [o], 'M', 'R', k=24, n=94, groups=o)
    line('admission indoor 112/420', [i], 'M', 'R', k=112, n=420, groups=i)
    line('penyerang kisi6 outdoor 20/94', [o], 'k6', 'R', k=20, n=94, groups=o)
    line('penyerang kisi6 indoor 221/420', [i], 'k6', 'R', k=221, n=420, groups=i)
    line('penyerang -50 dBm outdoor 13/94', [o], 'k50', 'R', k=13, n=94, groups=o)
    line('penyerang -50 dBm indoor 124/420', [i], 'k50', 'R', k=124, n=420, groups=i)
    line('identitas outdoor 1/94', [o], 'ident', 'R', k=1, n=94, groups=o)
    line('identitas indoor 2/420', [i], 'ident', 'R', k=2, n=420, groups=i)
    line('selisih Bob - kisi6 outdoor (24-20)/94', [o], 'M', 'R', sub='k6', groups=o)
    line('selisih Bob - kisi6 indoor (112-221)/420', [i], 'M', 'R', sub='k6', groups=i)
    line('selisih Bob - (-50 dBm) outdoor', [o], 'M', 'R', sub='k50', groups=o)
    line('selisih Bob - (-50 dBm) indoor', [i], 'M', 'R', sub='k50', groups=i)
    line('selisih Bob - identitas outdoor', [o], 'M', 'R', sub='ident', groups=o)
    line('selisih Bob - identitas indoor', [i], 'M', 'R', sub='ident', groups=i)
    line('penyerang kisi3 (Table 9) outdoor 17/94', [o], 'k3', 'R', k=17, n=94, groups=o)
    line('penyerang kisi3 (Table 9) indoor 200/420', [i], 'k3', 'R', k=200, n=420, groups=i)
    ev = rows(f'{ROOT}/hasil/e35/eve_rounds.csv'); EV = {}
    for lab in OUTD + IND:
        x = [r for r in ev if r['S'] == lab + 'E']; EV[lab] = dict(S=lab, R=len(x), M=sum(int(r['bob_ok']) for r in x))
    eo = [EV[l] for l in OUTD]; ei = [EV[l] for l in IND]
    assert (tot(eo, 'R'), tot(eo, 'M'), tot(ei, 'R'), tot(ei, 'M')) == (115, 4, 511, 41)
    P('Eve, trace sendiri (run eavesdropper, Table 7 bawah) per sesi R/M: ' + ' '.join(f"{e['S']}:{e['R']}/{e['M']}" for e in eo + ei))
    line('Eve trace sendiri outdoor 4/115', [eo], 'M', 'R', k=4, n=115, groups=eo)
    line('Eve trace sendiri indoor 41/511', [ei], 'M', 'R', k=41, n=511, groups=ei)
    pt, lo, hi = boot([o, i], 'M', 'R')
    P(f'  -> abort 1-136/514 = {1-pt:.4f}, cluster [{1-hi:.4f}, {1-lo:.4f}]; outdoor abort cluster dan indoor abort = 1 - baris admission')

    P('\n--- mean/bin-32, tujuh sesi outdoor (P259 "7 of 14") ---')
    P('sesi  R  RB  M_Bob  penyerang(konst6, identitas, Eve pada blok Alice)')
    for s in mo:
        P(f"{s['S']:<4}{s['R']:>3}{s['RB']:>4}{s['M']:>6}   0")
    line('Bob 7/14 (per ronde terekonstruksi)', [mo], 'M', 'RB', k=7, n=14, groups=mo)
    line('Bob 7/15 (per ronde diumumkan)', [mo], 'M', 'R', k=7, n=15, groups=mo)
    line('selisih Bob - penyerang (0) per R', [mo], 'M', 'R', sub='att', groups=mo)
    P(f"sesi dengan M_Bob > 0: {sum(s['M'] > 0 for s in mo)}/7; M_Bob per sesi maksimum {max(s['M'] for s in mo)}")
    up1 = lambda n: 1 - 0.05 ** (1 / n)   # Clopper-Pearson satu sisi 95% untuk k = 0 (konvensi P250)
    P(f'penyerang: 0 pemulihan, 0 dari 7 sesi; bootstrap degeneratif [0, 0]. Batas atas Clopper-Pearson satu sisi 95%: '
      f'per sesi (>=1 pemulihan penyerang) {up1(7):.3f}; per ronde 0/15 {up1(15):.3f} (naskah P250: 18.1%)')
    P('uji tanda tingkat sesi (deskriptif): indoor kisi6 > Bob di 4/4 sesi -> p dua sisi minimum yang dapat dicapai '
      f'dengan 4 sesi = {2*0.5**4:.3f}; outdoor Bob > kisi6 di 5/7, kisi6 > Bob di 2/7')

    with open(f'{OUT}/t2_per_sesi.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(o[0].keys()) + ['m32_R', 'm32_RB', 'm32_M'])
        w.writeheader()
        for s in o + i:
            x = dict(s); m = m32.get(s['S'], {})
            x.update(m32_R=m.get('R', ''), m32_RB=m.get('RB', ''), m32_M=m.get('M', '')); w.writerow(x)


if __name__ == '__main__':
    main()
