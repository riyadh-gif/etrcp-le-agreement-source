#!/usr/bin/env python3
"""E36 run penuh: varian pengali/fitur pada replika (kode hidup tak disentuh). Keluaran hasil/e36/.
Per varian, 11 sesi sah (+ Eve untuk varian bertanda): M Bob, sebaran Cayley A-B dan kurva tangga,
penyerang publik (u dari 137, level -50 dan kisi), penyerang TAHU seed tanpa kanal (-50, kisi), identitas.
Pemangkasan sah: pencarian swap hanya pada d<=2 (Cayley = cacah transposisi minimum; safety_net <= 2)."""
import sys, csv, json, hashlib, statistics as st
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import ablasi_dither_layer1 as X
import e35_penentu_ro as E
from m4_kurva_recovery import cayley
A, B = X.A, X.B; HV = X.BASE/'hasil'/'harvest'; A.HARVEST = HV; B.HARVEST = HV; X.SNAP = HV
OUT = X.BASE/'hasil'/'e36'; OUT.mkdir(exist_ok=True)
GRID = (-30.0, -50.0, -75.0)
ORIG_NP, ORIG_FEAT = A.noise_perturbation, A.extract_hybrid_features
EVE = E.EVE

def kprev_seed(scen):
    st_ = json.load(open(X.BASE/'session_state'/f"{scen.replace('_EVE', '')}_k.json"))   # sesi Eve: rantai Alice skenario sah pasangannya
    return int.from_bytes(hashlib.sha256(bytes.fromhex(st_['prev_k_final_hex']) + b'dither').digest()[:4], 'big')

def mult(seed):   # pengali uniform(0.5,1.5) dari seed rahasia
    return lambda blk, b, seed=seed: blk*np.random.RandomState((seed + b) % (2**32)).uniform(0.5, 1.5, len(blk))
def additive(seed, amp):
    return lambda blk, b: blk + np.random.RandomState((seed + b) % (2**32)).uniform(-amp, amp, len(blk))
def normalise(blk, b):
    sd = float(np.std(blk)); return (blk - float(np.mean(blk)))/sd if sd > 0 else np.zeros_like(blk)
def feat_mean_median(y, num_bins):
    N = len(y)
    if N < num_bins: return np.array([]), np.array([])
    bs = N // num_bins; a, t = [], []
    for i in range(num_bins):
        seg = y[i*bs:((i+1)*bs if i < num_bins-1 else N)]; a.append(float(np.mean(seg))); t.append(float(np.median(seg)))
    return np.array(a), np.array(t)

# nama -> (fungsi pengali(blk,b,scen), fitur, Eve?)
VARIANTS = {
    'hidup_137':        (lambda blk, b, s: ORIG_NP(blk, b), ORIG_FEAT, True),
    'skalar_x10':       (lambda blk, b, s: blk*10.0, ORIG_FEAT, False),
    'seed_kprev':       (lambda blk, b, s: mult(kprev_seed(s))(blk, b), ORIG_FEAT, True),
    'seed_9001':        (lambda blk, b, s: mult(9001)(blk, b), ORIG_FEAT, False),
    'aditif_0.5_137':   (lambda blk, b, s: additive(137, 0.5)(blk, b), ORIG_FEAT, False),
    'aditif_1.0_137':   (lambda blk, b, s: additive(137, 1.0)(blk, b), ORIG_FEAT, False),
    'normalisasi_blok': (lambda blk, b, s: normalise(blk, b)*10.0, ORIG_FEAT, False),
    'fitur_mean_x10':   (lambda blk, b, s: blk*10.0, feat_mean_median, True),
}

def run_variant(name, sess_list, fh):
    fn, feat, _ = VARIANTS[name]
    res = defaultdict(Counter); per = {}
    for label, scen, prof, *_ in sess_list:
        A.noise_perturbation = lambda blk, b, fn=fn, scen=scen: fn(blk, b, scen); B.noise_perturbation = A.noise_perturbation
        A.extract_hybrid_features = feat; B.extract_hybrid_features = feat
        p = B.PROFILES[prof]; nb = p['NUM_BINS']; camp = 'outdoor' if label[0] in 'AB' else 'indoor'
        gt = list(csv.DictReader(open(HV/scen/'alice_groundtruth_PINs.csv'))); pins = [g['original_PIN_binary'] for g in gt]
        rows, _ = X.run_condition(label, scen, prof, True, pins)
        rounds, _ = X.alice_rounds(scen, nb, True); sigA = A.load_signal(scen)
        c = Counter()
        for r, row in zip(rounds, rows):
            ok = row['kind'] in ('direct', 'depth1', 'depth2'); c['R'] += 1; c['M'] += ok
            if row['cayley'] is not None:
                d = row['cayley']; c['n_d'] += 1; c['d_sum'] += d
                for k in ('<=1', '==2', '>=3'):
                    if eval(f'{d}{k}'): c['d'+k] += 1; c['rec'+k] += ok
            ro1, ro2 = list(r['ro1']), list(r['ro2']); M = len(ro1)
            spin, hsh = X.encapsulate(pins[row['round']] if row['round'] < len(pins) else pins[-1], r['ro1'], r['ro2'])
            # penyerang publik: u dari 137 pada fitur HIDUP? tidak -- penyerang meniru jalur varian yang publik: pakai fitur varian dengan pengali 137
            def att(sig_fn, only50=False):
                best_ok = False; best_d = 99
                for lv in ((-50.0,) if only50 else GRID):
                    fa, ft = [], []
                    for b in r['blocks']:
                        n = len(sigA[b*A.BLOCK_SIZE: min((b+1)*A.BLOCK_SIZE, len(sigA))]); a_, t_ = feat(sig_fn(np.full(n, lv), b), nb); fa += a_.tolist(); ft += t_.tolist()
                    if len(fa) != M: return None
                    c1, c2, aq, tq = B.generate_dual_ro(np.array(fa), np.array(ft), p); d = cayley(list(c1), ro1) + cayley(list(c2), ro2)
                    kind, _ = E.attack(c1, c2, aq, tq, spin, hsh, p['TMAX'], d); okk = kind in ('direct', 'depth1', 'depth2')
                    if lv == -50.0: r50 = (okk, d)
                    best_ok |= okk; best_d = min(best_d, d)
                return r50, (best_ok, best_d)
            secret = name.startswith('seed_')
            know = att(lambda v, b: fn(v, b, scen))          # tahu seed varian (atau jalur publik), tanpa kanal
            pub = att(lambda v, b: ORIG_NP(v, b), only50=True) if secret else know   # publik 137 lawan seed rahasia: cukup -50
            for tag, res_ in (('pub', pub), ('know', know)):
                if res_ is None: continue
                (o50, d50), (og, dg) = res_; c[f'M_{tag}_-50'] += o50; c[f'M_{tag}_kisi'] += og; c[f'd_{tag}_-50'] += d50; c[f'd_{tag}_kisi'] += dg; c[f'n_{tag}'] += 1
            ci = np.arange(M); d = cayley(list(ci), ro1) + cayley(list(ci), ro2); kind, _ = E.attack(ci, ci, np.zeros(M), np.zeros(M), spin, hsh, p['TMAX'], d); c['M_id'] += kind in ('direct', 'depth1', 'depth2')
        per[label] = dict(c); res[camp].update(c); res['all'].update(c)
        print(f"  {name} {label}: R={c['R']} M={c['M']} pub-50={c['M_pub_-50']} know-50={c['M_know_-50']} id={c['M_id']}", file=fh, flush=True)
    for g in ('outdoor', 'indoor', 'all'):
        c = res[g]
        if not c['R']: continue
        nd = max(c['n_d'], 1)
        print(f"== {name:<18} {g:<8} R={c['R']:<4} M={c['M']:<4} | Cayley mean {c['d_sum']/nd:.2f}  d<=1 {c['d<=1']} (rec {c['rec<=1']})  d=2 {c['d==2']} (rec {c['rec==2']})  d>=3 {c['d>=3']} (rec {c['rec>=3']})"
              f" | publik137: -50 {c['M_pub_-50']} kisi {c['M_pub_kisi']} | tahu-seed: -50 {c['M_know_-50']} kisi {c['M_know_kisi']} | identitas {c['M_id']}", file=fh, flush=True)
    A.noise_perturbation = ORIG_NP; B.noise_perturbation = ORIG_NP; A.extract_hybrid_features = ORIG_FEAT; B.extract_hybrid_features = ORIG_FEAT
    return per

def main():
    DONE = {('hidup_137', 'sah'), ('hidup_137', 'eve'), ('skalar_x10', 'sah'), ('seed_kprev', 'sah')}   # lanjut setelah crash 28 Agu
    with open(OUT/'keluaran_varian.txt', 'a') as fh:
        allper = {}
        for name in VARIANTS:
            if (name, 'sah') not in DONE: allper[(name, 'sah')] = run_variant(name, X.SESS, fh)
            if VARIANTS[name][2] and (name, 'eve') not in DONE:
                allper[(name, 'eve')] = run_variant(name, EVE, fh)
        json.dump({f'{k[0]}|{k[1]}': v for k, v in allper.items()}, open(OUT/'per_sesi.json', 'w'), indent=1)
        print('SELESAI', file=fh, flush=True)

if __name__ == '__main__':
    main()
