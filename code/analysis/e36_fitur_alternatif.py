#!/usr/bin/env python3
"""E36 varian wajib: fitur alternatif TANPA pengali. Jarak Cayley RO Alice lawan RO Bob per fitur.
Read-only; keluaran hasil/e36/fitur_alternatif.txt dan .csv.
Fitur per bin: maxmin (hidup), mean, sum, median, tv (hidup RO2); bin = 8 per ronde (≈6 sampel),
serta mean pada bin 16 dan 32 sampel (8 bin x 16 = 128 sampel = 3 blok usable berurutan; 8 x 32 = 256 = 6 blok).
Urutan: 'mentah' = argsort stabil fitur; 'kuantisasi' = fuzzy_quantize hidup (kuantum 2 / gabung 3 untuk amp-like)."""
import sys, csv, statistics as st, random
from collections import Counter
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import ablasi_dither_layer1 as X
from m4_kurva_recovery import cayley
A, B = X.A, X.B; HV = X.BASE/'hasil'/'harvest'; A.HARVEST = HV; B.HARVEST = HV
OUT = X.BASE/'hasil'/'e36'; OUT.mkdir(exist_ok=True)
FEATS = {'maxmin(hidup)': lambda s: float(np.max(s)-np.min(s)), 'mean': lambda s: float(np.mean(s)),
         'sum': lambda s: float(np.sum(s)), 'median': lambda s: float(np.median(s)),
         'tv(hidup RO2)': lambda s: float(np.sum(np.abs(np.diff(s)))) if len(s) > 1 else 0.0}

def bins_of(vec, nb):
    N = len(vec); bs = N // nb
    return [vec[i*bs:((i+1)*bs if i < nb-1 else N)] for i in range(nb)]

def ro_of(vals, quant):
    v = np.array(vals)
    if quant: v = A.fuzzy_quantize(v, A.AMP_QUANTUM, A.FUZZY_AMP_THRESHOLD)
    return list(np.argsort(v, kind='stable'))

def block_vec(sig, b):
    return sig[b*A.BLOCK_SIZE: min((b+1)*A.BLOCK_SIZE, len(sig))]

rows = []
for label, scen, prof, _ in X.SESS:
    nb = B.PROFILES[prof]['NUM_BINS']; camp = 'outdoor' if label[0] in 'AB' else 'indoor'
    sigA = A.load_signal(scen); sigB = B.load_signal(scen, 'bob'); stB = B.load_states(scen, 'bob')
    rounds, usable = X.alice_rounds(scen, nb, True)
    # (i) bin hidup: kelompok blok ronde persis seperti kode hidup, 8 bin per ronde (nb per blok)
    for r in rounds:
        if any((b not in stB or stB[b] == 'DROP') for b in r['blocks']): continue
        for fname, f in FEATS.items():
            fa, fb = [], []
            for b in r['blocks']:
                fa += [f(s) for s in bins_of(block_vec(sigA, b), nb)]; fb += [f(s) for s in bins_of(block_vec(sigB, b), nb)]
            for quant in (False, True):
                rows.append(dict(S=label, camp=camp, bin='hidup(~6)', feat=fname, quant=int(quant), M=len(fa),
                                 d=cayley(ro_of(fa, quant), ro_of(fb, quant))))
    # (ii) bin 16 / 32 sampel: 8 bin atas gabungan blok usable berurutan yang tersedia di Bob
    ok_blocks = [b for b in usable if b in stB and stB[b] != 'DROP']
    for bs in (16, 32):
        need = 8*bs; group = []; acc = 0
        for b in ok_blocks:
            group.append(b); acc += len(block_vec(sigA, b))
            if acc >= need:
                va = np.concatenate([block_vec(sigA, g) for g in group]); vb = np.concatenate([block_vec(sigB, g) for g in group])
                for fname in ('mean', 'median', 'maxmin(hidup)'):
                    f = FEATS[fname]; fa = [f(s) for s in bins_of(va, 8)]; fb = [f(s) for s in bins_of(vb, 8)]
                    for quant in (False, True):
                        rows.append(dict(S=label, camp=camp, bin=f'{bs}', feat=fname, quant=int(quant), M=8, d=cayley(ro_of(fa, quant), ro_of(fb, quant))))
                group = []; acc = 0
with open(OUT/'fitur_alternatif.csv', 'w', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
random.seed(1); rnd8 = [cayley(random.sample(range(8), 8), list(range(8))) for _ in range(20000)]
with open(OUT/'fitur_alternatif.txt', 'w') as fh:
    P = lambda *a: print(*a, file=fh)
    P(f"acuan acak satu RO n=8: mean {st.mean(rnd8):.2f} (analitik 5.28), P(d<=1) {100*sum(d<=1 for d in rnd8)/len(rnd8):.2f}%, P(d<=2) {100*sum(d<=2 for d in rnd8)/len(rnd8):.2f}%")
    P("Jarak Cayley RO Alice lawan RO Bob per RO (8 elemen), TANPA pengali. n = ronde/kelompok yang bloknya ada di Bob.")
    P(f"{'bin':<10}{'fitur':<16}{'urutan':<12}{'kampanye':<9}{'n':>5}{'mean d':>8}{'median':>8}{'d<=1':>8}{'d=2':>7}{'d>=3':>8}")
    for bn in ('hidup(~6)', '16', '32'):
        for fname in FEATS:
            for quant in (0, 1):
                for camp in ('outdoor', 'indoor'):
                    sub = [r['d'] for r in rows if r['bin'] == bn and r['feat'] == fname and r['quant'] == quant and r['camp'] == camp]
                    if not sub: continue
                    P(f"{bn:<10}{fname:<16}{('kuantisasi' if quant else 'mentah'):<12}{camp:<9}{len(sub):>5}{st.mean(sub):>8.2f}{st.median(sub):>8}{100*sum(d<=1 for d in sub)/len(sub):>7.1f}%{100*sum(d==2 for d in sub)/len(sub):>6.1f}%{100*sum(d>=3 for d in sub)/len(sub):>7.1f}%")
print(open(OUT/'fitur_alternatif.txt').read())
