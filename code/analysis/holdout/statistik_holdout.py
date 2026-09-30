#!/usr/bin/env python3
"""Statistik hold-out (CONFIG_FROZEN §3). READ-ONLY terhadap panen; menulis ke hasil/holdout_20260929/.

Masukan (semua sudah dihasilkan skrip analisis yang ada / salinan *_holdout.py):
  orig    : e35_holdout/legit_rounds.csv          (Bob, identitas, 6 level konstanta, d_rx = Cayley A-B)
            r52_orig.json                         (Eve dari trace sendiri, d_eve = Cayley A-E)
  mean32x : penyerang_mean32x.json                (6 level konstanta, identitas, Eve + Cayley A-E)
            bagian4_ukur.ukur(dir)                (Cayley A-B terkuantisasi 'dq', status Bob)
  kedua   : bob_decapsulation_results.csv         (diumumkan / terekonstruksi / pulih)
Pasangan acak (empiris, per sesi): RO Alice ronde i lawan RO Bob ronde j != i, dua-duanya ronde
terekonstruksi; RO Bob dihitung dengan fungsi yang sama yang dipakai skrip analisis (mean32x: persis
bagian4_ukur; orig: persis r52/r53 ro_from_signal). Acuan analitik permutasi seragam n=8, RO1+RO2: 2(8-H_8).
Fisher exact dua-sisi per sesi atas ronde DIUMUMKAN: [pulih, tidak] Bob lawan penyerang.
Cluster bootstrap: unit = sesi, resampel sesi dengan pengembalian di dalam kampanye, statistik = rasio
gabungan sum(M)/sum(R); 10 000 ulangan, seed 20260929, interval persentil 95%.
Pakai: python3 hasil/holdout_20260929/statistik_holdout.py
"""
import csv, json, math, os, sys
import numpy as np
from scipy.stats import fisher_exact

import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
ROOT = _AR.ROOT
R = f'{ROOT}/hasil/holdout_20260929'
sys.path.insert(0, ROOT); sys.path.insert(0, f'{ROOT}/analisis')
import ETRCP_LE_Alice as A            # noqa: E402
import m4_gerbang_bob as B            # noqa: E402
from m4_kurva_recovery import cayley  # noqa: E402
from bagian4_ukur import ukur, rows   # noqa: E402

OUT_S = ['HO_A1', 'HO_A2', 'HO_A3', 'HO_B1', 'HO_B2', 'HO_B3', 'HO_B4']
IN_S = ['HO_LAB1', 'HO_KORIDOR', 'HO_NLOS1']
LAB = {'HO_A1': 'A1', 'HO_A2': 'A2', 'HO_A3': 'A3', 'HO_B1': 'B1', 'HO_B2': 'B2', 'HO_B3': 'B3',
       'HO_B4': 'B4', 'HO_LAB1': 'C', 'HO_KORIDOR': 'D', 'HO_NLOS1': 'E'}
PROF = {s: ('aulia' if s.startswith('HO_A') else 'mita') for s in OUT_S + IN_S}
GRID = (-16, -30, -40, -50, -60, -75)
OK = lambda r: r == 'HASH_VERIFIED' or r.startswith('CORRECTED')
H8 = sum(1 / k for k in range(1, 9))
RAND_ANALYTIC = 2 * (8 - H8)


def decap_counts(d):
    dec = rows(os.path.join(d, 'bob_decapsulation_results.csv'))
    pay = rows(os.path.join(d, 'alice_public_payload.csv'))
    assert [r['block_idx'] for r in dec] == [p['block_idx'] for p in pay], d
    return dict(R=len(pay), rek=sum(r['reason'] != 'BLOCK_UNAVAILABLE' for r in dec),
                M=sum(OK(r['reason']) for r in dec), unavail=sum(r['reason'] == 'BLOCK_UNAVAILABLE' for r in dec))


def bob_ro_mean32(d):
    """RO Bob per ronde, baris-demi-baris sama dengan bagian4_ukur.ukur (None bila blok NaN)."""
    sig = A.load_hcap_signal(os.path.join(d, 'bob_hcap_output.csv')); out = []
    for p in rows(os.path.join(d, 'alice_public_payload.csv')):
        blks = [int(x) for x in p['valid_block_indices'].split(',')]
        samp = np.concatenate([sig[i*A.BLOCK_SIZE:(i+1)*A.BLOCK_SIZE] for i in blks])
        if np.isnan(samp).any(): out.append(None); continue
        rb1, rb2, _, _ = A.generate_dual_ro(*A.mean32_features(samp)); out.append((list(rb1), list(rb2)))
    return out


def bob_ro_orig(d, prof):
    """RO Bob per ronde, sama dengan ro_from_signal di r52/r53 (None bila blok tak terpakai)."""
    sig = A.load_hcap_signal(os.path.join(d, 'bob_hcap_output.csv')); p = B.PROFILES[prof]; out = []
    for pl in rows(os.path.join(d, 'alice_public_payload.csv')):
        blks = [int(x) for x in pl['valid_block_indices'].split(',')]; aa, tt = [], []; bad = False
        for b in blks:
            blk = sig[b*B.BLOCK_SIZE:min((b+1)*B.BLOCK_SIZE, len(sig))]
            if len(blk) == 0 or np.any(np.isnan(blk)): bad = True; break
            a, t = B.extract_hybrid_features(B.noise_perturbation(blk, b), p['NUM_BINS'])
            if len(a) == 0: bad = True; break
            aa.extend(a.tolist()); tt.extend(t.tolist())
        if bad or not aa: out.append(None); continue
        r1, r2, _, _ = B.generate_dual_ro(np.array(aa), np.array(tt), p); out.append((list(r1), list(r2)))
    return out


def alice_ro(d):
    return [([int(x) for x in g['RO1'].split(',')], [int(x) for x in g['RO2'].split(',')])
            for g in (lambda gt: [gt[p['block_idx']] for p in rows(os.path.join(d, 'alice_public_payload.csv'))])(
                {g['block_idx']: g for g in rows(os.path.join(d, 'alice_groundtruth_PINs.csv'))})]


def random_pair(aro, bro):
    """Rerata Cayley RO Alice ronde i lawan RO Bob ronde j != i (hanya ronde Bob terekonstruksi)."""
    ds = [cayley(a[0], b[0]) + cayley(a[1], b[1]) for i, a in enumerate(aro) for j, b in enumerate(bro)
          if i != j and b is not None and len(a[0]) == len(b[0])]  # ronde ekor 4-bin hanya dipasang sesama panjang
    return (float(np.mean(ds)) if ds else float('nan')), len(ds)


def fisher(mb, ma, n):
    if n == 0: return float('nan')
    return fisher_exact([[mb, n - mb], [ma, n - ma]], alternative='two-sided')[1]


def boot(sess, key_m, key_r='R', reps=10000, seed=20260929, diff_key=None):
    rng = np.random.default_rng(seed); k = len(sess)
    M = np.array([s[key_m] for s in sess], float); N = np.array([s[key_r] for s in sess], float)
    D = np.array([s[diff_key] for s in sess], float) if diff_key else None
    stats = []
    for _ in range(reps):
        idx = rng.integers(0, k, k); n = N[idx].sum()
        if n == 0: continue
        stats.append((M[idx].sum() - (D[idx].sum() if diff_key else 0)) / n)
    lo, hi = np.percentile(stats, [2.5, 97.5])
    pt = (M.sum() - (D.sum() if diff_key else 0)) / N.sum() if N.sum() else float('nan')
    return pt, lo, hi


def main():
    res = {'orig': {}, 'mean32x': {}}
    # ---------------- orig
    e35 = list(csv.DictReader(open(f'{R}/e35_holdout/legit_rounds.csv')))
    r52 = json.load(open(f'{R}/r52_orig.json'))
    for s in OUT_S + IN_S:
        d = f'{R}/orig/harvest/{s}'; c = decap_counts(d)
        er = [r for r in e35 if r['S'] == LAB[s]]; assert len(er) == c['R'], (s, len(er), c['R'])
        assert sum(int(r['bob_ok']) for r in er) == c['M'], s
        ev = r52[s]; assert len(ev) == c['R'] and sum(x['ok_bob'] for x in ev) == c['M'], s
        c['ident'] = sum(int(r['ok_identitas']) for r in er)
        for L in GRID: c[f'k{L}'] = sum(int(r[f'ok_grid_{L}']) for r in er)
        c['k_any'] = sum(int(r['ok_grid_any']) for r in er)
        c['eve'] = sum(x['ok_eve'] for x in ev)
        c['eve_avail'] = sum(x['d_eve'] is not None for x in ev)
        dab = [int(r['d_rx']) for r in er if r['d_rx'] != '']
        dae = [x['d_eve'] for x in ev if x['d_eve'] is not None]
        c['dAB'], c['n_dAB'] = (float(np.mean(dab)) if dab else float('nan')), len(dab)
        c['dAE'], c['n_dAE'] = (float(np.mean(dae)) if dae else float('nan')), len(dae)
        c['dRand'], c['n_dRand'] = random_pair(alice_ro(d), bob_ro_orig(d, PROF[s]))
        c['p_bob_id'] = fisher(c['M'], c['ident'], c['R']); c['p_bob_eve'] = fisher(c['M'], c['eve'], c['R'])
        c['p_bob_kany'] = fisher(c['M'], c['k_any'], c['R'])
        res['orig'][s] = c
    # ---------------- mean32x
    pj = json.load(open(f'{R}/penyerang_mean32x.json'))
    for s in OUT_S + IN_S:
        d = f'{R}/mean32x/harvest/{s}'; c = decap_counts(d); rr = pj[s]['rounds']
        assert len(rr) == c['R'] and pj[s]['prof'] == PROF[s], s
        okk = lambda o: o in ('direct', 'depth1', 'depth2')
        c['ident'] = sum(okk(x['identitas'][1]) for x in rr)
        for L in GRID: c[f'k{L}'] = sum(okk(x[f'konstan{L}'][1]) for x in rr)
        c['k_any'] = sum(any(okk(x[f'konstan{L}'][1]) for L in GRID) for x in rr)
        c['eve'] = sum(okk(x['eve'][1]) for x in rr if 'eve' in x)
        c['eve_avail'] = sum(1 for x in rr if 'eve' in x and x['eve'][0] >= 0)
        u = ukur(d); assert len(u) == c['R'] and sum(x['ok'] for x in u) == c['M'], s
        dab = [x['dq'] for x in u if not x['nan']]
        dae = [x['eve'][0] for x in rr if 'eve' in x and x['eve'][0] >= 0]
        c['dAB'], c['n_dAB'] = (float(np.mean(dab)) if dab else float('nan')), len(dab)
        c['dAE'], c['n_dAE'] = (float(np.mean(dae)) if dae else float('nan')), len(dae)
        c['dRand'], c['n_dRand'] = random_pair(alice_ro(d), bob_ro_mean32(d))
        c['p_bob_id'] = fisher(c['M'], c['ident'], c['R']); c['p_bob_eve'] = fisher(c['M'], c['eve'], c['R'])
        c['p_bob_kany'] = fisher(c['M'], c['k_any'], c['R'])
        res['mean32x'][s] = c
    json.dump(res, open(f'{R}/statistik_holdout.json', 'w'), indent=1)

    # ---------------- cetak
    P = print
    P(f"Acuan analitik pasangan acak (permutasi seragam n=8, RO1+RO2): 2(8-H_8) = {RAND_ANALYTIC:.2f}")
    for mode in ('orig', 'mean32x'):
        P(f"\n=== MODE {mode} ===")
        P("sesi        R  rek  M_Bob  ident  k-16 k-30 k-40 k-50 k-60 k-75 k_any  Eve(avail)  dAB(n)      dAE(n)      dRand(n)       p(Bob,id) p(Bob,Eve) p(Bob,k_any)")
        for s in OUT_S + IN_S:
            c = res[mode][s]
            P(f"{s:<10}{c['R']:>4}{c['rek']:>5}{c['M']:>6}{c['ident']:>7}  " + ' '.join(f"{c[f'k{L}']:>4}" for L in GRID)
              + f"{c['k_any']:>6}  {c['eve']:>3}({c['eve_avail']:>3})   {c['dAB']:5.2f}({c['n_dAB']:>3})  {c['dAE']:5.2f}({c['n_dAE']:>3})  "
              f"{c['dRand']:5.2f}({c['n_dRand']:>5})  {c['p_bob_id']:9.3g} {c['p_bob_eve']:9.3g} {c['p_bob_kany']:9.3g}")
        for camp, ss in (('OUTDOOR', OUT_S), ('INDOOR', IN_S)):
            sess = [res[mode][s] for s in ss]
            P(f"  {camp} gabungan ronde: R={sum(x['R'] for x in sess)} rek={sum(x['rek'] for x in sess)} "
              f"Bob={sum(x['M'] for x in sess)} ident={sum(x['ident'] for x in sess)} k_any={sum(x['k_any'] for x in sess)} "
              f"Eve={sum(x['eve'] for x in sess)} (Eve tersedia {sum(x['eve_avail'] for x in sess)})")
            for key, rk, lab in (('M', 'R', 'Bob/diumumkan'), ('M', 'rek', 'Bob/terekonstruksi'), ('ident', 'R', 'identitas/diumumkan'),
                                 ('k_any', 'R', 'konstanta-any/diumumkan'), ('eve', 'R', 'Eve/diumumkan')):
                pt, lo, hi = boot(sess, key, rk)
                P(f"    cluster bootstrap {lab:<26} {pt:.3f}  95% CI [{lo:.3f}, {hi:.3f}]  (k={len(sess)} sesi)")
            for att in ('ident', 'k_any', 'eve'):
                pt, lo, hi = boot(sess, 'M', 'R', diff_key=att)
                P(f"    cluster bootstrap selisih (Bob - {att})/R        {pt:+.3f}  95% CI [{lo:+.3f}, {hi:+.3f}]")
            P(f"    rerata antar-sesi proporsi Bob/R = {np.mean([x['M']/x['R'] for x in sess if x['R']]):.3f}; "
              f"sesi dengan Bob>0: {sum(x['M'] > 0 for x in sess)}/{len(sess)}; sesi dengan penyerang-terbatas (ident|k_any) >0: "
              f"{sum((x['ident'] + x['k_any']) > 0 for x in sess)}/{len(sess)}; sesi dengan Eve>0: {sum(x['eve'] > 0 for x in sess)}/{len(sess)}")


if __name__ == '__main__':
    main()
