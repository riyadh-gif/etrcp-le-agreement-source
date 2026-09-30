#!/usr/bin/env python3
"""Bagian 4: ukur ronde hidup mean32 dari berkas panen (hasil/harvest/<S> atau salinan).

Untuk tiap baris alice_public_payload.csv: RO Alice dari alice_groundtruth_PINs.csv,
RO Bob dihitung ulang dari bob_hcap_output.csv dengan fungsi hidup yang SAMA
(mean32_features + generate_dual_ro diimpor dari ETRCP_LE_Alice; teks identik di Bob),
status dari bob_decapsulation_results.csv. Jarak: Cayley mentah per RO (argsort fitur
mentah, rerata RO1/RO2) dan Cayley kuantisasi RO1+RO2, definisi m4_kurva_recovery.cayley.
Pakai: python3 analisis/bagian4_ukur.py <dir_panen> [<dir_panen> ...]
"""
import csv, os, sys
import numpy as np
import analysis_root as _AR
sys.path.insert(0, _AR.ROOT)
sys.path.insert(0, os.path.join(_AR.ROOT, 'analisis'))
import ETRCP_LE_Alice as A
from m4_kurva_recovery import cayley

def rows(p):
    with open(p) as f: return list(csv.DictReader(f))

def ukur(d):
    sig = A.load_hcap_signal(os.path.join(d, 'bob_hcap_output.csv'))
    gt = {r['block_idx']: r for r in rows(os.path.join(d, 'alice_groundtruth_PINs.csv'))}
    bob = {r['block_idx']: r for r in rows(os.path.join(d, 'bob_decapsulation_results.csv'))}
    feat = {r['block_idx']: (np.array([float(x) for x in r['amp_features_dA'].strip('[]').split(',')]),
                             np.array([float(x) for x in r['tv_features_TV'].strip('[]').split(',')]))
            for r in rows(os.path.join(d, 'alice_ETRCP_features.csv'))}
    out = []
    for p in rows(os.path.join(d, 'alice_public_payload.csv')):
        k = p['block_idx']; g = gt[k]; b = bob.get(k)
        ro1 = [int(x) for x in g['RO1'].split(',')]; ro2 = [int(x) for x in g['RO2'].split(',')]
        blks = [int(x) for x in p['valid_block_indices'].split(',')]
        samp = np.concatenate([sig[i*A.BLOCK_SIZE:(i+1)*A.BLOCK_SIZE] for i in blks])
        amp, tv = A.mean32_features(samp)
        rb1, rb2, _, _ = A.generate_dual_ro(amp, tv)
        fa = feat.get(k)
        draw = -1.0
        if fa is not None:
            draw = 0.5 * (cayley(list(np.argsort(amp, kind='stable')), list(np.argsort(fa[0], kind='stable')))
                          + cayley(list(np.argsort(tv, kind='stable')), list(np.argsort(fa[1], kind='stable'))))
        dq = cayley(list(rb1), ro1) + cayley(list(rb2), ro2)
        reason = b['reason'] if b else 'TIDAK_ADA'
        ok = reason == 'HASH_VERIFIED' or reason.startswith('CORRECTED')
        out.append(dict(blok=k, rentang=p['block_range'], n_blok=len(blks), dq=dq, draw=draw, ok=ok, reason=reason,
                        nan=int(np.isnan(samp).any())))
    return out


if __name__ == '__main__':
    tot = dict(R=0, M=0, dq=0.0, draw=0.0, le1=0, eq2=0, ge3=0, rle1=0, req2=0, rge3=0)
    for d in sys.argv[1:]:
        o = ukur(d); R = len(o); M = sum(x['ok'] for x in o)
        print(f"{os.path.basename(d.rstrip('/')):<24} R={R:<3} M={M:<3} draw={np.mean([x['draw'] for x in o]) if o else 0:.2f} dq={np.mean([x['dq'] for x in o]) if o else 0:.2f}  "
              + ' '.join(f"[{x['rentang']}:{x['n_blok']}b d={x['dq']} {'M' if x['ok'] else 'x'}:{x['reason']}]" for x in o))
        for x in o:
            tot['R'] += 1; tot['M'] += x['ok']; tot['dq'] += x['dq']; tot['draw'] += x['draw']
            key = 'le1' if x['dq'] <= 1 else ('eq2' if x['dq'] == 2 else 'ge3')
            tot[key] += 1; tot['r' + key] += x['ok']
    R = tot['R']
    print(f"TOTAL R={R} M={tot['M']} ({100*tot['M']/R if R else 0:.1f}%) Cayley mentah/RO {tot['draw']/R if R else 0:.2f} kuantisasi RO1+RO2 {tot['dq']/R if R else 0:.2f}  "
          f"d<=1 {tot['le1']} (rec {tot['rle1']})  d=2 {tot['eq2']} (rec {tot['req2']})  d>=3 {tot['ge3']} (rec {tot['rge3']})")
