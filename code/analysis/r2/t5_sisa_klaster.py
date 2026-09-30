#!/usr/bin/env python3
"""R1-4 sisa: versi sadar-klaster untuk (a) false accept P182, (b) Fisher §7.7.3 indoor, (c) Table 8.
Metode sama dengan t2_cluster_bootstrap.py (unit = sesi, resampel di dalam kampanye, rasio gabungan,
10 000 ulangan, seed 20260929, persentil 95%).
Masukan: hasil/harvest_pra_ablasi_20260828/<S>/bob_decapsulation_results.csv (+ alice_groundtruth_PINs.csv),
         hasil/bagian4/harvest_mean32x/IN_*/bob_decapsulation_results.csv, hasil/bagian4/penyerang_indoor.txt,
         hasil/e41/blok.csv.
Pakai: python3 hasil/analisis_r2/t5_sisa_klaster.py > hasil/analisis_r2/t5_keluaran.txt
"""
import csv, glob, re, statistics as st
import numpy as np

import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
ROOT = _AR.ROOT
LAB = [('A1', 'AULIA_S1'), ('A2', 'AULIA_S2'), ('A3', 'AULIA_S3'), ('B1', 'MITA_S1'), ('B2', 'MITA_S2'),
       ('B3', 'MITA_S3'), ('B4', 'MITA_S4'), ('C', 'IN_LAB1'), ('D', 'IN_KORIDOR'), ('E', 'IN_NLOS1'), ('F', 'IN_NLOS2')]
OK = lambda r: r == 'HASH_VERIFIED' or r.startswith('CORRECTED')
REPS, SEED = 10000, 20260929
up1 = lambda n: 1 - 0.05 ** (1 / n)          # CP satu sisi 95%, k = 0
rows = lambda p: list(csv.DictReader(open(p)))


def boot(g, num, den, sub=None):
    rng = np.random.default_rng(SEED)
    M = np.array([s[num] for s in g], float); N = np.array([s[den] for s in g], float)
    S = np.array([s[sub] for s in g], float) if sub else np.zeros(len(g))
    v = [((M[i] - S[i]).sum() / N[i].sum()) for i in (rng.integers(0, len(g), len(g)) for _ in range(REPS))]
    return (M.sum() - S.sum()) / N.sum(), *np.percentile(v, [2.5, 97.5])


# (a) false accept: admitted rounds whose recovered PIN != Alice's
P = print
P('(a) false accept, konfigurasi asli')
fa_tot = adm_tot = 0; sess_adm = 0
for lab, scen in LAB:
    d = f'{ROOT}/hasil/harvest_pra_ablasi_20260828/{scen}'
    gt = {r['block_idx']: r['original_PIN_binary'] for r in rows(f'{d}/alice_groundtruth_PINs.csv')}
    adm = [r for r in rows(f'{d}/bob_decapsulation_results.csv') if OK(r['reason'])]
    fa = sum(r['bob_raw_PIN_binary'] != gt[r['block_idx']] for r in adm)  # kolom 'raw' = PIN terpulih (nama kolom terbalik, lihat memori KDR=0)
    P(f'  {lab}: admitted {len(adm)}, false accept {fa}'); fa_tot += fa; adm_tot += len(adm); sess_adm += len(adm) > 0
P(f'  total admitted {adm_tot}, false accept {fa_tot}, sesi dengan >=1 ronde admitted {sess_adm}/11')
P(f'  CP satu sisi: per ronde admitted {up1(adm_tot):.4f}; per ronde diumumkan {up1(514):.5f}; '
  f'per sesi (peluang sesi memuat >=1 false accept) {up1(sess_adm):.3f}; bootstrap klaster degeneratif [0, 0]')

# (b) §7.7.3 indoor mean/bin-32
P('\n(b) mean/bin-32 indoor, per sesi (R, Bob, identitas, konstanta-50, Eve)')
att = {}
for ln in open(f'{ROOT}/hasil/bagian4/penyerang_indoor.txt'):
    m = re.match(r'(IN_\w+)\s+R=(\d+)', ln)
    if m:
        g = lambda k: int(re.search(k + r': M=(\d+)', ln).group(1))
        att[m[1]] = dict(R=int(m[2]), ident=g('identitas'), k50=g('konstan-50'), eve=g('eve'))
S = []
for lab, scen in LAB[7:]:
    d = glob.glob(f'{ROOT}/hasil/bagian4/harvest_mean32x/{scen}_*')[0]
    dec = rows(f'{d}/bob_decapsulation_results.csv'); a = att[scen]
    assert len(dec) == a['R'], scen
    s = dict(S=lab, R=a['R'], M=sum(OK(r['reason']) for r in dec), ident=a['ident'], k50=a['k50'], eve=a['eve']); S.append(s)
    P(f"  {lab}: R {s['R']}, Bob {s['M']}, identitas {s['ident']}, konstan {s['k50']}, Eve {s['eve']}")
tot = lambda k: sum(s[k] for s in S)
assert (tot('R'), tot('M'), tot('ident'), tot('eve')) == (63, 1, 5, 3)
for name, sub in (('Bob - identitas', 'ident'), ('Bob - Eve', 'eve')):
    pt, lo, hi = boot(S, 'M', 'R', sub)
    P(f'  {name}: {100*pt:+.1f} poin, klaster 95% [{100*lo:+.1f}, {100*hi:+.1f}]  (k = 4 sesi, 35 multiset)')
for k in ('M', 'ident', 'eve'):
    pt, lo, hi = boot(S, k, 'R'); P(f'  {k}/R: {100*pt:.1f}%, klaster [{100*lo:.1f}, {100*hi:.1f}]')
P('  sesi dengan >=1 pemulihan: Bob %d/4, identitas %d/4, Eve %d/4' % (sum(s['M'] > 0 for s in S), sum(s['ident'] > 0 for s in S), sum(s['eve'] > 0 for s in S)))

# (c) Table 8: arah pemisahan varians per sesi indoor
P('\n(c) Table 8, per sesi: median varians blok, penyerang pulih lawan tidak (dan Bob pulih lawan tidak)')
B = [x for x in rows(f'{ROOT}/hasil/e41/blok.csv') if x['dalam_ronde'] == '1']
for lab in [l for l, _ in LAB]:
    g = [x for x in B if x['sesi'] == lab]
    def med(key, v):
        s = [float(x['sigma2']) for x in g if x[key] == v]
        return (st.median(s), len(s)) if s else (float('nan'), 0)
    (a1, na1), (a0, na0) = med('konstan', '1'), med('konstan', '0'); (b1, nb1), (b0, nb0) = med('bob', '1'), med('bob', '0')
    P(f'  {lab}: penyerang {a1:6.2f} (n={na1:3}) lawan {a0:6.2f} (n={na0:3}) | Bob {b1:6.2f} (n={nb1:3}) lawan {b0:6.2f} (n={nb0:3})')
