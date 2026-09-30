# EKSPLORATORI (tidak dipraregistrasi): Eve memakai trace arah-ALICE (eve_alice.csv -> alice_hcap_output.csv
# panen HO_EVE_*), bukan arah-Bob seperti prosedur baku. Selain baris itu dan path HERE, identik dengan sumbernya.
#!/usr/bin/env python3
"""Bagian 4 butir 4: tiga penyerang lawan payload HIDUP mean32 (bukan replika Alice).

Payload = alice_public_payload.csv hasil run hidup ETRCP_MODE=mean32x. Dekapsulasi
persis Bob (m4_gerbang_bob.bob_decapsulate + safety_net, TMAX profil sesi).
  konstan   : sinyal konstan L dBm untuk L di kisi; mean/median tiap jendela = 10L,
              fuzzy_quantize menyamakan semuanya, RO = identitas untuk SEMUA L.
  identitas : RO1 = RO2 = arange(8) langsung.
  eve       : capture Eve sendiri (dir panen *_EVE_* mean32x) direkonstruksi pada
              valid_block_indices Alice sesi yang sama; = yang dilakukan run Eve hidup.
Pakai: python3 analisis/bagian4_penyerang.py <dir_panen_sah> [...]  (Eve dicari otomatis)

SALINAN HOLD-OUT (29 Sep 2026). Perubahan terhadap bagian4_penyerang.py HANYA:
  (1) pemetaan nama Eve HO_X -> HO_EVE_X; (2) profil: HO_A* = aulia, HO lain = mita
  (CONFIG_FROZEN.md §1); (3) keluaran tambahan JSON per ronde (env HOLDOUT_JSON), tanpa
  mengubah perhitungan apa pun.
"""
import csv, glob, json, os, sys
import numpy as np
HERE = '<ALICE_BASE>/analisis'; ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
import ETRCP_LE_Alice as A
import m4_gerbang_bob as B
from m4_kurva_recovery import cayley
from bagian4_ukur import rows
GRID = (-16.0, -30.0, -40.0, -50.0, -60.0, -75.0)

def eve_dir(d):
    n = os.path.basename(d.rstrip('/')).rsplit('_', 1)[0]
    key = n.replace('HO_', 'HO_EVE_')
    c = sorted(glob.glob(os.path.join(os.path.dirname(d.rstrip('/')), key + '_*')))
    return c[-1] if c else None

def decap(ro1, ro2, aq, tq, spin, hsh, tmax, d):
    if B.bob_decapsulate(ro1, ro2, spin, hsh)[1]: return 'direct'
    if d >= 3: return 'exhausted*'
    found, attempts, reason = B.safety_net(ro1, ro2, aq, tq, spin, hsh, tmax)
    return ('depth1' if reason.startswith('CORRECTED_DEPTH_1') else 'depth2') if found else 'exhausted'

if __name__ == '__main__':
    tot = {}; dump = {}
    for d in sys.argv[1:]:
        name = os.path.basename(d.rstrip('/')).rsplit('_', 1)[0]
        prof = 'aulia' if name.startswith('HO_A') else 'mita'; tmax = B.PROFILES[prof]['TMAX']
        gt = {r['block_idx']: r for r in rows(os.path.join(d, 'alice_groundtruth_PINs.csv'))}
        ed = eve_dir(d); esig = A.load_hcap_signal(os.path.join(ed, 'alice_hcap_output.csv')) if ed else None
        res = {}; dump[name] = dict(prof=prof, tmax=tmax, eve_dir=ed, rounds=[])
        for p in rows(os.path.join(d, 'alice_public_payload.csv')):
            g = gt[p['block_idx']]; spin, hsh = p['masked_PIN_binary'], p['hash_ascon']
            ro1 = [int(x) for x in g['RO1'].split(',')]; ro2 = [int(x) for x in g['RO2'].split(',')]
            blks = [int(x) for x in p['valid_block_indices'].split(',')]
            cands = {}
            for L in GRID:
                amp, tv = A.mean32_features(np.full(A.MEAN32_SPAN, L)); r1, r2, aq, tq = A.generate_dual_ro(amp, tv)
                cands[f'konstan{L:g}'] = (np.array(r1), np.array(r2), aq, tq)
            ci = np.arange(A.MEAN32_NB); q = np.zeros(A.MEAN32_NB)
            cands['identitas'] = (ci.copy(), ci.copy(), q, q)
            if esig is not None:
                need = (max(blks) + 1) * A.BLOCK_SIZE
                if len(esig) >= need:
                    s = np.concatenate([esig[i*A.BLOCK_SIZE:(i+1)*A.BLOCK_SIZE] for i in blks])
                    if not np.isnan(s).any():
                        amp, tv = A.mean32_features(s); r1, r2, aq, tq = A.generate_dual_ro(amp, tv)
                        cands['eve'] = (np.array(r1), np.array(r2), aq, tq)
                    else: cands['eve'] = None
                else: cands['eve'] = None
            for k, v in cands.items():
                if v is None: out = 'blok_eve_tak_ada'; dd = -1
                else:
                    dd = cayley(list(v[0]), ro1) + cayley(list(v[1]), ro2); out = decap(v[0], v[1], v[2], v[3], spin, hsh, tmax, dd)
                res.setdefault(k, []).append((dd, out))
            dump[name]['rounds'].append(dict(block_idx=p['block_idx'], **{k: [v[-1][0], v[-1][1]] for k, v in res.items()}))
        print(f"{name:<14} R={len(next(iter(res.values())))}  " + '  '.join(
            f"{k}: M={sum(o in ('direct','depth1','depth2') for _, o in v)} d={[x for x,_ in v]}" for k, v in res.items()))
        for k, v in res.items():
            t = tot.setdefault(k, [0, 0]); t[0] += len(v); t[1] += sum(o in ('direct','depth1','depth2') for _, o in v)
    print('TOTAL ' + '  '.join(f"{k}: M={m}/{r}" for k, (r, m) in tot.items()))
    if os.environ.get('HOLDOUT_JSON'):
        json.dump(dump, open(os.environ['HOLDOUT_JSON'], 'w'), indent=1)
