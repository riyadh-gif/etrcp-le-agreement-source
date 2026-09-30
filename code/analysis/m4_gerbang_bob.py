#!/usr/bin/env python3
"""M4 tahap 2 — gerbang FUNGSIONAL sisi penerima. READ-ONLY.

Sisi Bob tidak menyimpan RO, jadi perbandingan langsung tidak mungkin.
Gerbang penggantinya menguji seluruh rantai sampai komitmen Alice:

  reason tersimpan            yang harus terjadi
  --------------------------  --------------------------------------------
  HASH_VERIFIED               dekapsulasi langsung HARUS cocok
  CORRECTED_DEPTH_1(l,i,j)    langsung HARUS TIDAK; setelah swap itu HARUS cocok
  CORRECTED_DEPTH_2(a,b/c,d)  langsung HARUS TIDAK; setelah kedua swap HARUS cocok
  EXHAUSTED (n)               langsung HARUS TIDAK; safety_net ulang HARUS habis
                              pada n yang sama persis
  BLOCK_UNAVAILABLE           blok memang tidak dapat dipakai di sisi penerima

Baris EXHAUSTED yang paling kuat: mencocokkan cacah attempt menguji URUTAN
kandidat, bukan hanya hasil akhirnya.

Keluar status bukan-nol kalau ada satu ronde saja yang menyimpang.
Nol jarak Kendall, nol kurva. Jejak Eve TIDAK disentuh.
"""
import csv, hashlib, itertools, re, sys
from collections import Counter
from pathlib import Path

import numpy as np
import ascon

import analysis_root as _AR; BASE = Path(_AR.ROOT)
HARVEST = BASE / 'hasil' / 'harvest'

BLOCK_SIZE = 50
PIN_LENGTH = 256
NP_CONST = 137
PROFILES = {
    'mita':  dict(NUM_BINS=8, AMP_QUANTUM=2.0, TV_QUANTUM=5.0,
                  FUZZY_AMP_THRESHOLD=3.0, FUZZY_TV_THRESHOLD=8.0, TMAX=100),
    'aulia': dict(NUM_BINS=4, AMP_QUANTUM=2.0, TV_QUANTUM=5.0,
                  FUZZY_AMP_THRESHOLD=3.0, FUZZY_TV_THRESHOLD=8.0, TMAX=500),
}
SESSIONS = [('A1', 'AULIA_S1', 'aulia'), ('A2', 'AULIA_S2', 'aulia'),
            ('A3', 'AULIA_S3', 'aulia'),
            ('B1', 'MITA_S1', 'mita'), ('B2', 'MITA_S2', 'mita'),
            ('B3', 'MITA_S3', 'mita'), ('B4', 'MITA_S4', 'mita'),
            ('C', 'IN_LAB1', 'mita'), ('D', 'IN_KORIDOR', 'mita'),
            ('E', 'IN_NLOS1', 'mita'), ('F', 'IN_NLOS2', 'mita')]

RE_D1 = re.compile(r'^CORRECTED_DEPTH_1 \((AMP|TV) swap (\d+)<->(\d+), diff=([\d.]+)\)$')
RE_D2 = re.compile(r'^CORRECTED_DEPTH_2 \(AMP (\d+)<->(\d+)/TV (\d+)<->(\d+)\)$')
RE_EX = re.compile(r'^EXHAUSTED \((\d+) attempts\)$')


# ---------------------------------------- salinan verbatim dari ETRCP_LE_Bob.py
def noise_perturbation(block_signal, block_idx, seed=NP_CONST):
    prng = np.random.RandomState(seed + block_idx)
    return block_signal * prng.uniform(0.5, 1.5, len(block_signal))


def extract_hybrid_features(y, num_bins):
    N = len(y)
    if N < num_bins:
        return np.array([]), np.array([])
    bin_size = N // num_bins
    amp, tv = [], []
    for i in range(num_bins):
        seg = y[i*bin_size: (i+1)*bin_size if i < num_bins-1 else N]
        amp.append(float(np.max(seg) - np.min(seg)))
        tv.append(float(np.sum(np.abs(np.diff(seg)))) if len(seg) > 1 else 0.0)
    return np.array(amp), np.array(tv)


def fuzzy_quantize(values, quantum, fuzzy_threshold):
    q = np.round(values / quantum) * quantum
    su = np.sort(np.unique(q))
    merge = {}
    if len(su) > 0:
        gs, gv = su[0], [su[0]]
        for k in range(1, len(su)):
            if su[k] - gs <= fuzzy_threshold:
                gv.append(su[k])
            else:
                rep = np.median(gv)
                for v in gv:
                    merge[v] = rep
                gs, gv = su[k], [su[k]]
        rep = np.median(gv)
        for v in gv:
            merge[v] = rep
    return np.array([merge.get(v, v) for v in q])


def generate_dual_ro(amp, tv, p):
    aq = fuzzy_quantize(amp, p['AMP_QUANTUM'], p['FUZZY_AMP_THRESHOLD'])
    tq = fuzzy_quantize(tv, p['TV_QUANTUM'], p['FUZZY_TV_THRESHOLD'])
    return np.argsort(aq, kind='stable'), np.argsort(tq, kind='stable'), aq, tq


def ro_seed_bytes(ro1, ro2):
    combined = ','.join(map(str, ro1)) + '|' + ','.join(map(str, ro2))
    return ascon.hash(combined.encode(), variant='Ascon-Hash', hashlength=32)


def derive_shuffle_pattern(seed_bytes, n):
    stream = hashlib.shake_256(seed_bytes).digest(16 * n)
    pattern = list(range(n))
    for i in range(n - 1, 0, -1):
        j = int.from_bytes(stream[16*i:16*i+16], 'big') % (i + 1)
        pattern[i], pattern[j] = pattern[j], pattern[i]
    return pattern


def pin_mask(seed_bytes, n):
    stream = hashlib.shake_256(seed_bytes + b'|PINMASK|v1').digest((n + 7) // 8)
    return ''.join(format(b, '08b') for b in stream)[:n]


def xor_bits(a, b):
    return ''.join('1' if x != y else '0' for x, y in zip(a, b))


def bob_decapsulate(ro1, ro2, shuffled_pin_str, hash_ascon):
    sb = ro_seed_bytes(ro1, ro2)
    pat = derive_shuffle_pattern(sb, PIN_LENGTH)
    s = xor_bits(shuffled_pin_str, pin_mask(sb, PIN_LENGTH))
    un = [''] * PIN_LENGTH
    for i, pos in enumerate(pat):
        un[pos] = s[i]
    pin = ''.join(un)
    h = ascon.hash(pin.encode(), variant='Ascon-Hash', hashlength=32).hex()
    return pin, h == hash_ascon


def generate_swap_candidates(fq, label):
    M = len(fq)
    c = [(i, j, abs(fq[i] - fq[j]), label)
         for i in range(M) for j in range(i + 1, M)]
    c.sort(key=lambda x: x[2])
    return c


def apply_swap(ro, i, j):
    r = ro.copy()
    pi, pj = np.where(r == i)[0], np.where(r == j)[0]
    if len(pi) and len(pj):
        r[pi[0]], r[pj[0]] = r[pj[0]], r[pi[0]]
    return r


def safety_net(ro1, ro2, aq, tq, spin, hsh, max_attempts):
    ac = generate_swap_candidates(aq, 'AMP')
    tc = generate_swap_candidates(tq, 'TV')
    allc = sorted(ac + tc, key=lambda x: x[2])
    attempt = 0
    for i, j, diff, label in allc:
        if attempt >= max_attempts:
            break
        attempt += 1
        r1 = apply_swap(ro1, i, j) if label == 'AMP' else ro1.copy()
        r2 = ro2.copy() if label == 'AMP' else apply_swap(ro2, i, j)
        if bob_decapsulate(r1, r2, spin, hsh)[1]:
            return True, attempt, f'CORRECTED_DEPTH_1 ({label} swap {i}<->{j}, diff={diff:.2f})'
    for (ai, aj, _, _), (ti, tj, _, _) in itertools.product(ac[:min(10, len(ac))],
                                                           tc[:min(10, len(tc))]):
        if attempt >= max_attempts:
            break
        attempt += 1
        if bob_decapsulate(apply_swap(ro1, ai, aj), apply_swap(ro2, ti, tj), spin, hsh)[1]:
            return True, attempt, f'CORRECTED_DEPTH_2 (AMP {ai}<->{aj}/TV {ti}<->{tj})'
    for k1 in range(min(8, len(ac))):
        for k2 in range(k1 + 1, min(8, len(ac))):
            if attempt >= max_attempts:
                break
            attempt += 1
            a1, b1, _, _ = ac[k1]
            a2, b2, _, _ = ac[k2]
            if bob_decapsulate(apply_swap(apply_swap(ro1, a1, b1), a2, b2), ro2.copy(),
                               spin, hsh)[1]:
                return True, attempt, f'CORRECTED_DEPTH_2 (AMP {a1}<->{b1}+{a2}<->{b2})'
    for k1 in range(min(8, len(tc))):
        for k2 in range(k1 + 1, min(8, len(tc))):
            if attempt >= max_attempts:
                break
            attempt += 1
            t1, u1, _, _ = tc[k1]
            t2, u2, _, _ = tc[k2]
            if bob_decapsulate(ro1.copy(), apply_swap(apply_swap(ro2, t1, u1), t2, u2),
                               spin, hsh)[1]:
                return True, attempt, f'CORRECTED_DEPTH_2 (TV {t1}<->{u1}+{t2}<->{u2})'
    return False, attempt, f'EXHAUSTED ({attempt} attempts)'


# --------------------------------------------------------------------------- io
def load_signal(scen, who):
    v = []
    for r in csv.DictReader(open(HARVEST / scen / f'{who}_hcap_output.csv')):
        s = r['hcap_signal_dbm'].strip()
        v.append(float('nan') if s in ('', 'nan', 'NaN') else float(s))
    return np.array(v)


def load_states(scen, who):
    return {int(r['block_idx']): r['state'].strip()
            for r in csv.DictReader(open(HARVEST / scen / f'{who}_hcap_statelog.csv'))}


def load_payload(scen):
    return list(csv.DictReader(open(HARVEST / scen / 'alice_public_payload.csv')))


def load_decap(scen):
    return list(csv.DictReader(open(HARVEST / scen / 'bob_decapsulation_results.csv')))


# ------------------------------------------------------------------- the gate
def check(label, scen, prof_name, verbose_limit=3):
    p = PROFILES[prof_name]
    signal = load_signal(scen, 'bob')
    states = load_states(scen, 'bob')
    payload = load_payload(scen)
    decap = load_decap(scen)
    assert len(payload) == len(decap), f'{scen}: payload {len(payload)} != decap {len(decap)}'

    ok = Counter()
    fails = []
    for pay, dec in zip(payload, decap):
        reason = dec['reason']
        idxs = [int(x) for x in pay['valid_block_indices'].split(',')]
        acc_a, acc_t, skip = [], [], False
        for b in idxs:
            if b not in states or states[b] == 'DROP':
                skip = True
                break
            blk = signal[b*BLOCK_SIZE: min((b+1)*BLOCK_SIZE, len(signal))]
            if len(blk) == 0 or np.any(np.isnan(blk)):
                skip = True
                break
            a, t = extract_hybrid_features(noise_perturbation(blk, b), p['NUM_BINS'])
            if len(a) == 0:
                skip = True
                break
            acc_a.extend(a.tolist())
            acc_t.extend(t.tolist())

        if skip or not acc_a:
            if reason == 'BLOCK_UNAVAILABLE':
                ok['unavail'] += 1
            else:
                fails.append((dec['block_idx'], reason, 'penerima tak dapat memakai blok'))
            continue
        if reason == 'BLOCK_UNAVAILABLE':
            fails.append((dec['block_idx'], reason, 'blok justru dapat dipakai'))
            continue

        ro1, ro2, aq, tq = generate_dual_ro(np.array(acc_a), np.array(acc_t), p)
        spin, hsh = pay['masked_PIN_binary'], pay['hash_ascon']
        direct = bob_decapsulate(ro1, ro2, spin, hsh)[1]

        if reason == 'HASH_VERIFIED':
            if direct:
                ok['direct'] += 1
            else:
                fails.append((dec['block_idx'], reason, 'langsung TIDAK cocok'))
            continue
        if direct:
            fails.append((dec['block_idx'], reason, 'langsung cocok padahal seharusnya tidak'))
            continue

        m = RE_D1.match(reason)
        if m:
            lab, i, j = m.group(1), int(m.group(2)), int(m.group(3))
            r1 = apply_swap(ro1, i, j) if lab == 'AMP' else ro1
            r2 = ro2 if lab == 'AMP' else apply_swap(ro2, i, j)
            if bob_decapsulate(r1, r2, spin, hsh)[1]:
                ok['depth1'] += 1
            else:
                fails.append((dec['block_idx'], reason, 'swap tercatat tidak membalik komitmen'))
            continue
        m = RE_D2.match(reason)
        if m:
            ai, aj, ti, tj = (int(m.group(k)) for k in (1, 2, 3, 4))
            if bob_decapsulate(apply_swap(ro1, ai, aj), apply_swap(ro2, ti, tj), spin, hsh)[1]:
                ok['depth2'] += 1
            else:
                fails.append((dec['block_idx'], reason, 'pasangan swap tidak membalik komitmen'))
            continue
        m = RE_EX.match(reason)
        if m:
            want = int(m.group(1))
            found, attempts, got = safety_net(ro1, ro2, aq, tq, spin, hsh, p['TMAX'])
            if not found and attempts == want:
                ok['exhausted'] += 1
            else:
                fails.append((dec['block_idx'], reason,
                              f'ulangan memberi {got} (attempts={attempts})'))
            continue
        fails.append((dec['block_idx'], reason, 'bentuk reason tidak dikenali'))

    return ok, fails


if __name__ == '__main__':
    only = sys.argv[1:] or None
    print('=' * 78)
    print('GERBANG M4 TAHAP 2 — uji fungsional sisi penerima')
    print('=' * 78)
    print(f"\n{'S':<3}{'profil':>8}{'ronde':>7}{'lgsg':>6}{'d1':>5}{'d2':>5}"
          f"{'exh':>6}{'unav':>6}{'MENYIMPANG':>12}")
    tot, allfails = Counter(), []
    for label, scen, prof in SESSIONS:
        if only and label not in only:
            continue
        ok, fails = check(label, scen, prof)
        tot.update(ok)
        tot['fail'] += len(fails)
        allfails += [(label,) + f for f in fails]
        n = sum(ok.values()) + len(fails)
        print(f"{label:<3}{prof:>8}{n:>7}{ok['direct']:>6}{ok['depth1']:>5}{ok['depth2']:>5}"
              f"{ok['exhausted']:>6}{ok['unavail']:>6}{len(fails):>12}")
    print(f"\nTOTAL  langsung {tot['direct']}  depth-1 {tot['depth1']}  depth-2 {tot['depth2']}"
          f"  exhausted {tot['exhausted']}  unavailable {tot['unavail']}"
          f"  MENYIMPANG {tot['fail']}")

    if allfails:
        print('\n--- ronde yang menyimpang (maks 25 ditampilkan) ---')
        for f in allfails[:25]:
            print(f'  {f[0]} blok {f[1]}: {f[3]}   [{f[2]}]')
        print('\nGERBANG GAGAL — berhenti. Tidak ada jarak Kendall dari sisi yang '
              'belum tereproduksi.')
        sys.exit(1)
    n_sesi = len(only) if only else len(SESSIONS)
    print(f'\nGERBANG LOLOS — {n_sesi} sesi berperilaku persis sesuai `reason` '
          'tersimpan, termasuk cacah attempt pada tiap ronde EXHAUSTED.')
    sys.exit(0)
