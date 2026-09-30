#!/usr/bin/env python3
"""R1-8: min-entropi bersyarat rank string, per strategi, dengan ketidakpastian sadar-klaster.

Populasi dan definisi = Table 4 naskah = analisis/perbaikan/r39_min_entropi_bersyarat.py
(POPULASI UTAMA harvest.prev: 511 ronde sah beta=8, 453 beririsan dengan tangkapan Eve).
Di sini dibaca dari hasil/harvest_pra_ablasi_20260828/ (RO1/RO2 per block_idx identik dengan
harvest.prev untuk ke-22 skenario; diperiksa oleh skrip ini, lihat GERBANG).

Strategi (satu tebakan per ronde kecuali 'gabungan'):
  S1  Eve-sendiri : tebak (RO1,RO2) yang pipeline hitung dari tangkapan Eve sendiri (run eavesdropper,
                    H-CAP dan segmentasi blok Eve), dipasangkan ke ronde Alice lewat block_idx.
  S2  modus-global: tebak pasangan (RO1,RO2) paling sering di 511 ronde sah (in-sample: distribusi
                    diketahui termasuk ronde yang ditebak).
  S2' modus-LOSO  : sama, modus dihitung dari 10 sesi lain (tanpa sesi ronde itu).
  U   gabungan    : benar bila S1 ATAU S2 benar di ronde itu (dua tebakan per ronde).
  MAX total       : max(total S1, total S2) = yang dilaporkan Table 4 (r39: lapor(max(a, b), ne)).
Cluster bootstrap: unit = sesi, resampel 11 sesi berstrata (7 outdoor, 4 indoor), statistik
p = sum k / sum n, 10 000 ulangan, seed 20260929. H = -log2 p. Batas atas H satu sisi 95% =
-log2(persentil ke-5 p) (arah yang menunjukkan kelemahan, sama dengan Table 4).
Pakai: python3 hasil/analisis_r2/t4_minentropi_per_strategi.py > hasil/analisis_r2/t4_keluaran.txt
"""
import csv, math, os
from collections import Counter
import numpy as np
from scipy.stats import beta

import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
ROOT = _AR.ROOT
HV = f'{ROOT}/hasil/harvest_pra_ablasi_20260828'
HP = f'{ROOT}/hasil/harvest.prev'
LAB = {'AULIA_S1': 'A1', 'AULIA_S2': 'A2', 'AULIA_S3': 'A3', 'MITA_S1': 'B1', 'MITA_S2': 'B2', 'MITA_S3': 'B3',
       'MITA_S4': 'B4', 'IN_LAB1': 'C', 'IN_KORIDOR': 'D', 'IN_NLOS1': 'E', 'IN_NLOS2': 'F'}
EVE = {'AULIA_EVE_S1': 'AULIA_S1', 'AULIA_EVE_S2': 'AULIA_S2', 'AULIA_EVE_S3': 'AULIA_S3', 'MITA_EVE_S1': 'MITA_S1',
       'MITA_EVE_S2': 'MITA_S2', 'MITA_EVE_S3': 'MITA_S3', 'MITA_EVE_S4': 'MITA_S4', 'IN_EVE_LAB1': 'IN_LAB1',
       'IN_EVE_KORIDOR': 'IN_KORIDOR', 'IN_EVE_NLOS1': 'IN_NLOS1', 'IN_EVE_NLOS2': 'IN_NLOS2'}
REPS, SEED = 10000, 20260929


def ro(h, s):
    with open(f'{h}/{s}/alice_groundtruth_PINs.csv') as f:
        return {int(r['block_idx']): (r['RO1'], r['RO2']) for r in csv.DictReader(f)
                if len(r['RO1'].split(',')) == 8 and len(r['RO2'].split(',')) == 8}


def cp_lower1(k, n):   # satu sisi 95%, = r39.cp_lower
    return 0.0 if k == 0 else beta.ppf(0.05, k, n - k + 1)


def H(p):
    return float('inf') if p <= 0 else -math.log2(p)


def main():
    # GERBANG: populasi Table 4 (harvest.prev) = snapshot terverifikasi
    for s in list(LAB) + list(EVE):
        assert ro(HV, s) == ro(HP, s), s
    sah = {s: ro(HV, s) for s in LAB}
    eve = {EVE[e]: ro(HV, e) for e in EVE}
    n_sah = sum(len(v) for v in sah.values())
    pairs_all = [v for s in sah for v in sah[s].values()]
    mode_all, mode_cnt = Counter(pairs_all).most_common(1)[0]
    assert n_sah == 511

    rows = {}
    for s in LAB:
        both = [b for b in sah[s] if b in eve[s]]
        others = [v for t in LAB if t != s for v in sah[t].values()]
        c_o = Counter(others); top = max(c_o.values())
        mode_loso = [x for x in c_o if c_o[x] == top]          # bisa seri
        r = dict(S=LAB[s], n_all=len(sah[s]), n=len(both),
                 s1=sum(eve[s][b] == sah[s][b] for b in both),
                 s1_ro1=sum(eve[s][b][0] == sah[s][b][0] for b in both),
                 s1_ro2=sum(eve[s][b][1] == sah[s][b][1] for b in both),
                 s2=sum(sah[s][b] == mode_all for b in both),
                 s2_all=sum(v == mode_all for v in sah[s].values()),
                 s2l=sum(sah[s][b] == mode_loso[0] for b in both), loso_ties=len(mode_loso), loso_top=top,
                 u=sum(eve[s][b] == sah[s][b] or sah[s][b] == mode_all for b in both),
                 ro2eqro1=sum(v[0] == v[1] for v in sah[s].values()))
        rows[s] = r
    R = list(rows.values()); tot = lambda k: sum(r[k] for r in R)
    ne = tot('n')
    assert ne == 453 and tot('s1') == 32 and tot('s2') == 3, (ne, tot('s1'), tot('s2'))

    P = print
    P('R1-8  min-entropi bersyarat per strategi; populasi Table 4 (511 sah beta=8, 453 beririsan Eve)')
    P(f'GERBANG: RO harvest_pra_ablasi == harvest.prev untuk 22 skenario: lulus. modus global (RO1,RO2) muncul {mode_cnt}x di 511.\n')
    P('--- per sesi ---')
    P('sesi  n_sah  n_irisan  S1(pasangan)  S1(RO1)  S1(RO2)  S2(in-sample)  S2(LOSO)  gabungan U  [LOSO modus: cacah, seri]')
    for r in R:
        P(f"{r['S']:<5}{r['n_all']:>6}{r['n']:>9}{r['s1']:>13}{r['s1_ro1']:>9}{r['s1_ro2']:>9}{r['s2']:>14}{r['s2l']:>10}{r['u']:>11}   [{r['loso_top']}, {r['loso_ties']}]")
    P(f"TOTAL{n_sah:>6}{ne:>9}{tot('s1'):>13}{tot('s1_ro1'):>9}{tot('s1_ro2'):>9}{tot('s2'):>14}{tot('s2l'):>10}{tot('u'):>11}")

    strata = [[r for r in R if r['S'][0] in 'AB'], [r for r in R if r['S'][0] not in 'AB']]

    def boot(key, den='n'):
        rng = np.random.default_rng(SEED); st = []
        arr = [(np.array([r[key] for r in g], float), np.array([r[den] for r in g], float)) for g in strata]
        for _ in range(REPS):
            k = n = 0.0
            for K, N in arr:
                i = rng.integers(0, len(K), len(K)); k += K[i].sum(); n += N[i].sum()
            st.append(k / n if n else float('nan'))
        return np.array(st)

    P('\n--- per strategi: titik, Clopper-Pearson (ronde independen), cluster bootstrap (sesi) ---')
    P('strategi                          k/n        p       H titik  H<= CP1s95  H<= klaster1s95  p klaster 95% [2.5,97.5]  H klaster [97.5,2.5]')
    def show(name, key, den='n', corr=0.0):
        k, n = tot(key), tot(den); p = k / n; st = boot(key, den)
        p5, p25, p975 = np.percentile(st, [5, 2.5, 97.5])
        P(f"{name:<33}{k:>4}/{n:<5}{p:>8.4f}{H(p)+corr:>9.2f}{H(cp_lower1(k, n))+corr:>11.2f}{H(p5)+corr:>15.2f}"
          f"      [{p25:.4f}, {p975:.4f}]        [{H(p975)+corr:.2f}, {H(p25)+corr:.2f}]")
    show('S1 Eve-sendiri, pasangan', 's1')
    show('S1 Eve-sendiri, RO1 saja', 's1_ro1')
    show('S1 Eve-sendiri, RO2 saja', 's1_ro2')
    show('S2 modus in-sample (453)', 's2')
    show('S2 modus in-sample (511)', 's2_all', 'n_all')
    show("S2' modus LOSO (453)", 's2l')
    show('U gabungan per ronde (2 tebakan)', 'u')
    show('U gabungan, +1 bit (batas 1 tebakan)', 'u', corr=1.0)
    P(f"MAX total (Table 4) = max({tot('s1')}, {tot('s2')}) = {max(tot('s1'), tot('s2'))} -> strategi S1 saja; tidak ada gabungan per ronde")
    P(f"ronde di mana S2 benar dan S1 salah: {tot('u') - tot('s1')}")

    P('\n--- baris Table 4 lain, cluster bootstrap (modus dihitung ulang tiap resampel = penaksir plug-in) ---')
    k7 = tot('ro2eqro1'); st = boot('ro2eqro1', 'n_all'); p5 = np.percentile(st, 5)
    P(f"RO2 given RO1 (RO2==RO1): {k7}/{n_sah}  H {H(k7/n_sah):.2f}  H<= CP1s {H(cp_lower1(k7, n_sah)):.2f}  H<= klaster1s {H(p5):.2f}")
    sess_pairs = {LAB[s]: list(sah[s].values()) for s in LAB}
    so = [l for l in sess_pairs if l[0] in 'AB']; si = [l for l in sess_pairs if l[0] not in 'AB']
    rng = np.random.default_rng(SEED); st = []
    for _ in range(REPS):
        pick = [so[j] for j in rng.integers(0, 7, 7)] + [si[j] for j in rng.integers(0, 4, 4)]
        allp = [v for l in pick for v in sess_pairs[l]]
        st.append(Counter(allp).most_common(1)[0][1] / len(allp))
    p5 = np.percentile(st, 5)
    P(f"(RO1,RO2) tanpa syarat: {mode_cnt}/{n_sah}  H {H(mode_cnt/n_sah):.2f}  H<= CP1s {H(cp_lower1(mode_cnt, n_sah)):.2f}  H<= klaster1s {H(p5):.2f}")
    P('\n--- sebaran S1 per sesi (untuk membaca klaster) ---')
    for r in sorted(R, key=lambda r: -r['s1']):
        if r['s1']: P(f"  {r['S']}: {r['s1']}/{r['n']}")
    F = [r for r in R if r['S'] == 'F'][0]; nf = [r for r in R if r['S'] != 'F']
    kf, nF = F['s1'], F['n']; ko, no = sum(r['s1'] for r in nf), sum(r['n'] for r in nf)
    P(f"S1 sesi F saja: {kf}/{nF} = {kf/nF:.4f}, H {H(kf/nF):.2f}, H<= CP1s95 {H(cp_lower1(kf, nF)):.2f}")
    P(f"S1 sepuluh sesi lain: {ko}/{no}; H<= tak terbatas (tidak ada keberhasilan); "
      f"arah sebaliknya (H>=, CP atas satu sisi 95%, ronde independen): {H(1 - 0.05 ** (1 / no)):.2f} bit")
    P(f"peluang resampel klaster tanpa F (4 tarikan indoor): (3/4)^4 = {0.75**4:.3f} > 0.05 -> persentil ke-5 p = 0")
    with open(f'{ROOT}/hasil/analisis_r2/t4_per_sesi.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(R[0].keys())); w.writeheader(); w.writerows(R)


if __name__ == '__main__':
    main()
