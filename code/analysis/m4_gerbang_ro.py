#!/usr/bin/env python3
"""M4 tahap 1 — gerbang reproduksi rank-order. READ-ONLY.

Dua lapis, dilaporkan terpisah supaya kegagalan punya alamat:

  Lapis A  jejak H-CAP -> amp_features_dA / tv_features_TV
           dibandingkan dengan alice_ETRCP_features.csv
  Lapis B  fitur hasil hitung sendiri -> RO1 / RO2
           dibandingkan PERSIS dengan alice_groundtruth_PINs.csv

Keluar dengan status bukan-nol kalau lapis B tidak persis di kesebelas sesi.
Tidak ada jarak Kendall, tidak ada kurva, tidak ada jejak Eve yang disentuh.

Konstanta, seluruhnya dari ETRCP_LE_Alice.py:
  BLOCK_SIZE           50    :38
  NUM_BINS_DEFAULT      8    :40    NUM_BINS_NOISY  4  :41
  AMP_QUANTUM         2.0    :42    TV_QUANTUM    5.0  :43
  FUZZY_AMP_THRESHOLD 3.0    :46    FUZZY_TV_THRESHOLD 8.0 :47
  MIN_BINS_PER_RO       8    :330,334 (kedua mode)
  NP_CONST            137    :63
"""
import csv, sys
from pathlib import Path
import numpy as np

import analysis_root as _AR; BASE = Path(_AR.ROOT)
HARVEST = BASE / 'hasil' / 'harvest'

BLOCK_SIZE = 50
AMP_QUANTUM = 2.0
TV_QUANTUM = 5.0
FUZZY_AMP_THRESHOLD = 3.0
FUZZY_TV_THRESHOLD = 8.0
MIN_BINS_PER_RO = 8
NP_CONST = 137

SESSIONS = [('A1', 'AULIA_S1'), ('A2', 'AULIA_S2'), ('A3', 'AULIA_S3'),
            ('B1', 'MITA_S1'), ('B2', 'MITA_S2'), ('B3', 'MITA_S3'), ('B4', 'MITA_S4'),
            ('C', 'IN_LAB1'), ('D', 'IN_KORIDOR'), ('E', 'IN_NLOS1'), ('F', 'IN_NLOS2')]


# ------------------------------------------------- salinan verbatim dari kode hidup
def noise_perturbation(block_signal, block_idx, seed=NP_CONST):
    prng = np.random.RandomState(seed + block_idx)
    perturbation = prng.uniform(0.5, 1.5, len(block_signal))
    return block_signal * perturbation


def extract_hybrid_features(y, num_bins):
    N = len(y)
    if N < num_bins:
        return np.array([]), np.array([])
    bin_size = N // num_bins
    amp, tv = [], []
    for i in range(num_bins):
        start = i * bin_size
        end = (i + 1) * bin_size if i < num_bins - 1 else N
        seg = y[start:end]
        amp.append(float(np.max(seg) - np.min(seg)))
        tv.append(float(np.sum(np.abs(np.diff(seg)))) if len(seg) > 1 else 0.0)
    return np.array(amp), np.array(tv)


def fuzzy_quantize(values, quantum, fuzzy_threshold):
    q = np.round(values / quantum) * quantum
    sorted_unique = np.sort(np.unique(q))
    merge_map = {}
    if len(sorted_unique) > 0:
        group_start = sorted_unique[0]
        group_vals = [sorted_unique[0]]
        for k in range(1, len(sorted_unique)):
            if sorted_unique[k] - group_start <= fuzzy_threshold:
                group_vals.append(sorted_unique[k])
            else:
                rep = np.median(group_vals)
                for v in group_vals:
                    merge_map[v] = rep
                group_start = sorted_unique[k]
                group_vals = [sorted_unique[k]]
        rep = np.median(group_vals)
        for v in group_vals:
            merge_map[v] = rep
    return np.array([merge_map.get(v, v) for v in q])


def generate_dual_ro(amp_features, tv_features):
    if len(amp_features) == 0:
        e = np.array([], dtype=int)
        return e, e
    amps_q = fuzzy_quantize(amp_features, AMP_QUANTUM, FUZZY_AMP_THRESHOLD)
    tvs_q = fuzzy_quantize(tv_features, TV_QUANTUM, FUZZY_TV_THRESHOLD)
    return np.argsort(amps_q, kind='stable'), np.argsort(tvs_q, kind='stable')


# ------------------------------------------------------------------------- io
def load_signal(scen):
    vals = []
    for r in csv.DictReader(open(HARVEST / scen / 'alice_hcap_output.csv')):
        s = r['hcap_signal_dbm'].strip()
        vals.append(float('nan') if s in ('', 'nan', 'NaN') else float(s))
    return np.array(vals)


def load_statelog(scen):
    out = []
    for r in csv.DictReader(open(HARVEST / scen / 'alice_hcap_statelog.csv')):
        out.append((int(r['block_idx']), r['state'].strip()))
    return out


def parse_vec(s):
    return [float(x) for x in s.strip('[]').split(',')]


def load_features(scen):
    d = {}
    nb = set()
    for r in csv.DictReader(open(HARVEST / scen / 'alice_ETRCP_features.csv')):
        d[int(r['block_idx'])] = (parse_vec(r['amp_features_dA']),
                                  parse_vec(r['tv_features_TV']))
        nb.add(int(r['num_bins']))
    assert len(nb) == 1, f'{scen}: num_bins tidak seragam: {nb}'
    return d, nb.pop()


def load_groundtruth(scen):
    out = []
    for r in csv.DictReader(open(HARVEST / scen / 'alice_groundtruth_PINs.csv')):
        out.append((r['block_range'],
                    [int(x) for x in r['RO1'].split(',')],
                    [int(x) for x in r['RO2'].split(',')],
                    int(r['accumulated_bins'])))
    return out


# ------------------------------------------------------------------- the gate
def run(label, scen):
    signal = load_signal(scen)
    statelog = load_statelog(scen)
    stored, num_bins = load_features(scen)
    gt = load_groundtruth(scen)

    a_ok = a_bad = 0
    a_examples = []
    acc_amps, acc_tvs, acc_blocks = [], [], []
    mine = []

    for block_idx, state in statelog:
        if state == 'DROP':
            continue
        start = block_idx * BLOCK_SIZE
        blk = signal[start:min(start + BLOCK_SIZE, len(signal))]
        if len(blk) == 0 or np.any(np.isnan(blk)):
            continue
        amp, tv = extract_hybrid_features(noise_perturbation(blk, block_idx), num_bins)
        if len(amp) == 0:
            continue

        # --- Lapis A: bandingkan dengan fitur tersimpan, pada presisi cetak
        if block_idx in stored:
            sa, st = stored[block_idx]
            same = (len(sa) == len(amp)
                    and all(abs(round(x, 4) - y) < 5e-5 for x, y in zip(amp, sa))
                    and all(abs(round(x, 4) - y) < 5e-5 for x, y in zip(tv, st)))
            if same:
                a_ok += 1
            else:
                a_bad += 1
                if len(a_examples) < 3:
                    a_examples.append((block_idx,
                                       [round(x, 4) for x in amp[:3]], sa[:3],
                                       [round(x, 4) for x in tv[:3]], st[:3]))

        acc_amps.extend(amp.tolist())
        acc_tvs.extend(tv.tolist())
        acc_blocks.append(block_idx)

        if len(acc_amps) >= MIN_BINS_PER_RO:
            RO1, RO2 = generate_dual_ro(np.array(acc_amps), np.array(acc_tvs))
            mine.append((f'{acc_blocks[0]}-{acc_blocks[-1]}',
                         RO1.tolist(), RO2.tolist(), len(acc_amps)))
            acc_amps, acc_tvs, acc_blocks = [], [], []

    if len(acc_amps) >= num_bins:
        RO1, RO2 = generate_dual_ro(np.array(acc_amps), np.array(acc_tvs))
        mine.append((f'{acc_blocks[0]}-{acc_blocks[-1]}',
                     RO1.tolist(), RO2.tolist(), len(acc_amps)))

    # --- Lapis B: bandingkan RO persis, ronde demi ronde
    b_ok = b_bad = 0
    b_examples = []
    pola = {'ro1 saja': 0, 'ro2 saja': 0, 'keduanya': 0,
            'satu transposisi': 0, 'lebih dari satu': 0}
    n = min(len(mine), len(gt))
    for k in range(n):
        mr, m1, m2, mb = mine[k]
        gr, g1, g2, gb = gt[k]
        if m1 == g1 and m2 == g2:
            b_ok += 1
            continue
        b_bad += 1
        d1 = sum(1 for a, b in zip(m1, g1) if a != b) if len(m1) == len(g1) else -1
        d2 = sum(1 for a, b in zip(m2, g2) if a != b) if len(m2) == len(g2) else -1
        pola['ro1 saja' if (d1 and not d2) else 'ro2 saja' if (d2 and not d1) else 'keduanya'] += 1
        worst = max(d1, d2)
        pola['satu transposisi' if worst == 2 else 'lebih dari satu'] += 1
        if len(b_examples) < 3:
            b_examples.append((mr, gr, d1, d2, m1, g1, m2, g2))

    return dict(label=label, scen=scen, num_bins=num_bins,
                a_ok=a_ok, a_bad=a_bad, a_examples=a_examples,
                n_mine=len(mine), n_gt=len(gt),
                b_ok=b_ok, b_bad=b_bad, b_examples=b_examples, pola=pola)


if __name__ == '__main__':
    print('=' * 78)
    print('GERBANG M4 TAHAP 1 — reproduksi rank-order dari jejak H-CAP tersimpan')
    print('=' * 78)
    print(f'\nKonstanta: BLOCK_SIZE={BLOCK_SIZE} NP_CONST={NP_CONST} '
          f'MIN_BINS_PER_RO={MIN_BINS_PER_RO}')
    print(f'           AMP_QUANTUM={AMP_QUANTUM} TV_QUANTUM={TV_QUANTUM} '
          f'FUZZY_AMP={FUZZY_AMP_THRESHOLD} FUZZY_TV={FUZZY_TV_THRESHOLD}\n')

    print(f"{'S':<3}{'bins':>5}{'':3}{'LAPIS A cocok/beda':>21}{'':3}"
          f"{'ronde saya/gt':>15}{'':3}{'LAPIS B cocok/beda':>21}")
    results = []
    for label, scen in SESSIONS:
        r = run(label, scen)
        results.append(r)
        print(f"{r['label']:<3}{r['num_bins']:>5}{'':3}"
              f"{f'{r[chr(97)+chr(95)+chr(111)+chr(107)]} / {r['a_bad']}':>21}{'':3}"
              f"{f'{r[chr(110)+chr(95)+chr(109)+chr(105)+chr(110)+chr(101)]} / {r['n_gt']}':>15}{'':3}"
              f"{f'{r[chr(98)+chr(95)+chr(111)+chr(107)]} / {r['b_bad']}':>21}")

    A_ok = sum(r['a_ok'] for r in results); A_bad = sum(r['a_bad'] for r in results)
    B_ok = sum(r['b_ok'] for r in results); B_bad = sum(r['b_bad'] for r in results)
    print(f'\nTOTAL  lapis A  {A_ok} cocok / {A_bad} beda'
          f'      lapis B  {B_ok} cocok / {B_bad} beda')

    if A_bad:
        print('\n--- contoh selisih LAPIS A (blok, amp saya[:3], amp tersimpan[:3], '
              'tv saya[:3], tv tersimpan[:3]) ---')
        for r in results:
            for ex in r['a_examples']:
                print(f'  {r["label"]}  {ex}')
    if B_bad:
        print('\n--- pola kegagalan LAPIS B ---')
        agg = {}
        for r in results:
            for k, v in r['pola'].items():
                agg[k] = agg.get(k, 0) + v
        print('  ' + str(agg))
        print('\n--- contoh selisih LAPIS B ---')
        for r in results:
            for mr, gr, d1, d2, m1, g1, m2, g2 in r['b_examples'][:1]:
                print(f'  {r["label"]} rentang saya {mr} / gt {gr}  '
                      f'posisi beda RO1 {d1}, RO2 {d2}')
                print(f'      RO1 saya {m1}')
                print(f'      RO1 gt   {g1}')
                print(f'      RO2 saya {m2}')
                print(f'      RO2 gt   {g2}')

    print()
    if B_bad == 0 and B_ok > 0 and A_bad == 0:
        print('GERBANG LOLOS — lapis A dan lapis B keduanya persis di 11 sesi.')
        sys.exit(0)
    print('GERBANG GAGAL — berhenti di sini. Tidak ada jarak Kendall, tidak ada '
          'kurva, tidak ada jejak Eve yang disentuh.')
    sys.exit(1)
