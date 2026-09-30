#!/usr/bin/env python3
"""E40: pengali publik kedua di H-CAP (Pi_b pada state STATIC).

Read-only atas kode hidup dan data. Replika H-CAP offline (salinan process_block dari
`hcap_alice.py`, sha256 1cd43a7d11c3bd39) dijalankan untuk kedua node dari RSSI mentah,
dengan pengali STATIC hidup atau dimatikan. Gerbang: mode hidup harus mereproduksi
`hasil/harvest/<S>/{alice,bob}_hcap_output.csv` dan statelog persis.

Pakai: python3 analisis/e40_hcap_static.py gerbang
       python3 analisis/e40_hcap_static.py peta      (butir 1 dan 5)
"""
import csv, os, sys
import numpy as np
from scipy.signal import butter, filtfilt, medfilt

HERE = os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT = _AR.ROOT
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)

SIGMA_REF, T_LOW, T_HIGH, MARGIN, SEED, BLOCK = 6.0, 0.4, 1.6, 0.2, 42, 50
NAMES = {0: "BYPASS", 2: "DYNAMIC", 3: "STATIC", 4: "DROP"}
A = ROOT + "/files"
SESS = {  # label: (alice_rssi, bob_rssi, profil)
 'A1': (f"{A}/RSSI_ITS_AULIA_preprocessed/Alice/skenario1_aul_itsjet.csv", f"{A}/RSSI_ITS_AULIA_preprocessed/Bob/skenario1_aul_its.csv", 'aulia'),
 'A2': (f"{A}/RSSI_ITS_AULIA_preprocessed/Alice/skenario2_aul_itsjet.csv", f"{A}/RSSI_ITS_AULIA_preprocessed/Bob/skenario2_aul_its.csv", 'aulia'),
 'A3': (f"{A}/RSSI_ITS_AULIA_preprocessed/Alice/skenario3_aul_itsjet.csv", f"{A}/RSSI_ITS_AULIA_preprocessed/Bob/skenario3_aul_its.csv", 'aulia'),
 'B1': (f"{A}/RSSI_ITS_MITA_preprocessed/Alice/skenario1_mita_itsjet_fix.csv", f"{A}/RSSI_ITS_MITA_preprocessed/Bob/skenario1_mita_its_fix.csv", 'mita'),
 'B2': (f"{A}/RSSI_ITS_MITA_preprocessed/Alice/skenario2_mita_itsjet_fix_2.csv", f"{A}/RSSI_ITS_MITA_preprocessed/Bob/skenario2_mita_its_fix_2.csv", 'mita'),
 'B3': (f"{A}/RSSI_ITS_MITA_preprocessed/Alice/skenario3_mita_itsjet_fix.csv", f"{A}/RSSI_ITS_MITA_preprocessed/Bob/skenario3_mita_its_fix.csv", 'mita'),
 'B4': (f"{A}/RSSI_ITS_MITA_preprocessed/Alice/skenario4_mita_itsjet_fix.csv", f"{A}/RSSI_ITS_MITA_preprocessed/Bob/skenario4_mita_its_fix.csv", 'mita'),
 'C':  (f"{A}/indoor/LOS_LAB1/Alice/LAB1_alice_sender.csv", f"{A}/indoor/LOS_LAB1/Bob/LAB1_bob_receiver.csv", 'mita'),
 'D':  (f"{A}/indoor/LOS_Koridor/Alice/Koridor_alice_sender.csv", f"{A}/indoor/LOS_Koridor/Bob/Koridor_bob_receiver.csv", 'mita'),
 'E':  (f"{A}/indoor/NLOS_1Tembok/Alice/1Tembok_alice_sender.csv", f"{A}/indoor/NLOS_1Tembok/Bob/1Tembok_bob_receiver.csv", 'mita'),
 'F':  (f"{A}/indoor/NLOS_2Tembok/Alice/2Tembok_alice_sender.csv", f"{A}/indoor/NLOS_2Tembok/Bob/2Tembok_bob_receiver.csv", 'mita'),
}
HARVEST = {'A1':'AULIA_S1','A2':'AULIA_S2','A3':'AULIA_S3','B1':'MITA_S1','B2':'MITA_S2','B3':'MITA_S3','B4':'MITA_S4',
           'C':'IN_LAB1','D':'IN_KORIDOR','E':'IN_NLOS1','F':'IN_NLOS2'}


def load_raw(path):
    """prepare_hcap_input (run_pipeline_mr.py:479-529) tanpa src_filter."""
    vals = []
    with open(path) as f:
        r = csv.DictReader(f); fn = r.fieldnames or []
        sig = next((c for c in fn if 'signal_dbm' in c or ('dbm' in c.lower() and 'signal' in c.lower())), None)
        if sig is None: sig = next((c for c in fn if 'dbm' in c.lower() or 'rssi' in c.lower()), fn[-1] if fn else None)
        for row in r:
            v = (row.get(sig) or '').strip().strip('"')
            if v.lower().endswith(' dbm'): v = v[:-4].strip()
            if v:
                try: vals.append(float(v))
                except ValueError: pass
    return np.array(vals, dtype=np.float64)


def hcap(rssi, static_mult=True):
    """Salinan HCAPv34_Final.process_block + main(); static_mult=False melewati Pi_b."""
    prng = np.random.RandomState(SEED); bb, ba = butter(2, 0.2, btype='low')
    out, states = [], []
    for bi in range(0, len(rssi) // BLOCK * BLOCK + (BLOCK if len(rssi) % BLOCK else 0), BLOCK):
        x_raw = rssi[bi:bi + BLOCK]
        if len(x_raw) == 0: break
        N = len(x_raw)
        if N < 3:
            out.append(x_raw.copy()); states.append(0); continue
        x = medfilt(x_raw, kernel_size=3); mu = np.mean(x); rho = np.var(x, ddof=1) / SIGMA_REF
        if (abs(rho - T_LOW) < MARGIN) or (abs(rho - T_HIGH) < MARGIN): st = 4
        elif rho > T_HIGH: st = 2
        elif rho < T_LOW: st = 3
        else: st = 0
        if st == 4: y = None
        elif st == 2: y = filtfilt(bb, ba, x, padlen=min(9, N - 1))
        elif st == 3:
            Pi = prng.uniform(0.5, 1.5, N)          # ditarik APA PUN mode, agar stream identik
            y = (x - mu) * Pi + mu if static_mult else x.copy()
        else: y = x
        out.append(np.full(N, np.nan) if y is None else y); states.append(st)
    return (np.concatenate(out) if out else np.array([])), states


def read_harvest_signal(scen, side):
    p = os.path.join(ROOT, 'hasil/harvest', scen, f'{side}_hcap_output.csv')
    v = []
    with open(p) as f:
        for row in csv.DictReader(f):
            s = row['hcap_signal_dbm']
            v.append(np.nan if s in ('nan', '') else float(s))
    return np.array(v)


def read_harvest_states(scen, side):
    p = os.path.join(ROOT, 'hasil/harvest', scen, f'{side}_hcap_statelog.csv')
    return [r['state'] for r in csv.DictReader(open(p))]


def gerbang():
    ok = True
    for lab, (pa, pb, _) in SESS.items():
        for side, path in (('alice', pa), ('bob', pb)):
            sig, st = hcap(load_raw(path), True)
            ref = read_harvest_signal(HARVEST[lab], side); refst = read_harvest_states(HARVEST[lab], side)
            n = min(len(sig), len(ref))
            same_sig = n > 0 and np.allclose(sig[:n], ref[:n], equal_nan=True, atol=1e-9)
            same_st = [NAMES[s] for s in st][:len(refst)] == refst[:len(st)]
            flag = 'OK' if (same_sig and same_st and len(sig) == len(ref)) else 'BEDA'
            if flag != 'OK': ok = False
            print(f"  {lab:3} {side:5} sampel {len(sig):5}/{len(ref):5} sinyal {'sama' if same_sig else 'BEDA'} "
                  f"state {'sama' if same_st else 'BEDA'} -> {flag}")
    print('GERBANG', 'LULUS' if ok else 'GAGAL')
    return ok


def peta():
    print('per sesi: pola state Alice lawan Bob, dan blok STATIC')
    tot = {'sama': 0, 'beda': 0}
    for lab, (pa, pb, _) in SESS.items():
        _, sa = hcap(load_raw(pa), True); _, sb = hcap(load_raw(pb), True)
        n = min(len(sa), len(sb)); same = sum(1 for i in range(n) if sa[i] == sb[i])
        tot['sama'] += same; tot['beda'] += n - same
        stat_a = sum(1 for s in sa if s == 3); stat_b = sum(1 for s in sb if s == 3)
        both = sum(1 for i in range(n) if sa[i] == 3 and sb[i] == 3)
        print(f"  {lab:3} blok A/B {len(sa):3}/{len(sb):3} label sama {same:3}/{n:3}  "
              f"STATIC A {stat_a:3} B {stat_b:3} keduanya {both:3}")
    print(f"  TOTAL label sama {tot['sama']} beda {tot['beda']}")


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'gerbang'
    if cmd == 'gerbang': gerbang()
    elif cmd == 'peta': peta()


# ============================================================================
# Butir 2-5: Layer-1 di atas replika H-CAP, empat kondisi
# ============================================================================
import m4_gerbang_ro as RO      # noqa: E402
import m4_gerbang_bob as BB     # noqa: E402
from m4_kurva_recovery import cayley  # noqa: E402
import ascon                    # noqa: E402

SNAP = os.path.join(ROOT, 'hasil/harvest_pra_ablasi_20260828')
GRID = (-16.0, -30.0, -40.0, -50.0, -60.0, -75.0)
ID8 = list(range(8))


def feats(sig, states, num_bins, perturb):
    out = []
    for b, st in enumerate(states):
        if st == 4:
            continue
        blk = sig[b * BLOCK: min((b + 1) * BLOCK, len(sig))]
        if len(blk) == 0 or np.any(np.isnan(blk)):
            continue
        x = RO.noise_perturbation(blk, b) if perturb else blk
        a, t = RO.extract_hybrid_features(x, num_bins)
        if len(a) == 0:
            continue
        out.append((b, a, t))
    return out


def alice_rounds(sig, states, num_bins, perturb):
    rounds = []; aa, at, ab = [], [], []
    for b, a, t in feats(sig, states, num_bins, perturb):
        aa.extend(a.tolist()); at.extend(t.tolist()); ab.append(b)
        if len(aa) >= RO.MIN_BINS_PER_RO:
            r1, r2 = RO.generate_dual_ro(np.array(aa), np.array(at))
            rounds.append(dict(blocks=list(ab), ro1=r1, ro2=r2)); aa, at, ab = [], [], []
    if len(aa) >= num_bins:
        r1, r2 = RO.generate_dual_ro(np.array(aa), np.array(at))
        rounds.append(dict(blocks=list(ab), ro1=r1, ro2=r2))
    return rounds


def encapsulate(pin, ro1, ro2):
    h = ascon.hash(pin.encode(), variant='Ascon-Hash', hashlength=32).hex()
    sb = BB.ro_seed_bytes(ro1, ro2); pat = BB.derive_shuffle_pattern(sb, BB.PIN_LENGTH)
    shuffled = ''.join(pin[p] for p in pat)
    return BB.xor_bits(shuffled, BB.pin_mask(sb, BB.PIN_LENGTH)), h


def ro_from_blocks(sig, states, blocks, num_bins, perturb, const_level=None):
    aa, at = [], []
    for b in blocks:
        if b >= len(states) or states[b] == 4:
            return None
        blk = sig[b * BLOCK: min((b + 1) * BLOCK, len(sig))]
        if len(blk) == 0 or np.any(np.isnan(blk)):
            return None
        if const_level is not None:
            blk = np.full(len(blk), const_level)
        x = RO.noise_perturbation(blk, b) if perturb else blk
        a, t = RO.extract_hybrid_features(x, num_bins)
        if len(a) == 0:
            return None
        aa.extend(a.tolist()); at.extend(t.tolist())
    return np.array(aa), np.array(at)


def decap(prof, ro1, ro2, aq, tq, spin, hsh, d_hint):
    if BB.bob_decapsulate(ro1, ro2, spin, hsh)[1]:
        return True
    if d_hint is not None and d_hint >= 3:
        return False
    return BB.safety_net(ro1, ro2, aq, tq, spin, hsh, BB.PROFILES[prof]['TMAX'])[0]


def kondisi(lab, static_mult, perturb, want_rows=False):
    pa, pb, prof = SESS[lab]
    nb = 4 if prof == 'aulia' else 8
    sa, sta = hcap(load_raw(pa), static_mult); sb, stb = hcap(load_raw(pb), static_mult)
    pins = [g['original_PIN_binary'] for g in csv.DictReader(open(os.path.join(SNAP, HARVEST[lab], 'alice_groundtruth_PINs.csv')))]
    rounds = alice_rounds(sa, sta, nb, perturb)
    res = dict(R=len(rounds), M=0, const=0, ident=0, d_sum=0.0, d_n=0, rows=[])
    for k, r in enumerate(rounds):
        pin = pins[k] if k < len(pins) else pins[-1]
        spin, hsh = encapsulate(pin, r['ro1'], r['ro2'])
        # Bob
        fb = ro_from_blocks(sb, stb, r['blocks'], BB.PROFILES[prof]['NUM_BINS'], perturb)
        d = None; ok_bob = False
        if fb is not None:
            rb1, rb2, aq, tq = BB.generate_dual_ro(fb[0], fb[1], BB.PROFILES[prof])
            d = cayley(list(rb1), list(r['ro1'])) + cayley(list(rb2), list(r['ro2']))
            ok_bob = decap(prof, rb1, rb2, aq, tq, spin, hsh, d)
            res['d_sum'] += d; res['d_n'] += 1
        res['M'] += ok_bob
        # penyerang konstan (kisi) dan identitas
        ok_const = False
        for L in GRID:
            fc = ro_from_blocks(sa, sta, r['blocks'], BB.PROFILES[prof]['NUM_BINS'], perturb, const_level=L)
            if fc is None:
                continue
            rc1, rc2, aqc, tqc = BB.generate_dual_ro(fc[0], fc[1], BB.PROFILES[prof])
            dc = cayley(list(rc1), list(r['ro1'])) + cayley(list(rc2), list(r['ro2']))
            if decap(prof, rc1, rc2, aqc, tqc, spin, hsh, dc):
                ok_const = True; break
        res['const'] += ok_const
        z = np.zeros(len(r['ro1']))
        ok_id = decap(prof, np.array(ID8[:len(r['ro1'])]), np.array(ID8[:len(r['ro2'])]), z, z, spin, hsh, None)
        res['ident'] += ok_id
        if want_rows:
            bst = [NAMES[sta[b]] for b in r['blocks']]
            res['rows'].append(dict(S=lab, blocks=r['blocks'], states=bst, bob=ok_bob, const=ok_const, ident=ok_id, d=d))
    return res


def empat_kondisi():
    KON = [('a penuh', True, True), ('b tanpa Layer-1', True, False),
           ('c tanpa STATIC', False, True), ('d tanpa keduanya', False, False)]
    out = {}
    for name, sm, pt in KON:
        agg = {'outdoor': dict(R=0, M=0, const=0, ident=0, d_sum=0.0, d_n=0),
               'indoor': dict(R=0, M=0, const=0, ident=0, d_sum=0.0, d_n=0)}
        per = {}
        for lab in SESS:
            camp = 'outdoor' if lab[0] in 'AB' else 'indoor'
            r = kondisi(lab, sm, pt)
            per[lab] = (r['R'], r['M'], r['const'], r['ident'])
            for k in ('R', 'M', 'const', 'ident', 'd_sum', 'd_n'):
                agg[camp][k] += r[k]
        out[name] = (agg, per)
        for camp in ('outdoor', 'indoor'):
            a = agg[camp]
            print(f"{name:18} {camp:8} R={a['R']:4} M_Bob={a['M']:4} konstan={a['const']:4} identitas={a['ident']:4} "
                  f"Cayley={a['d_sum']/a['d_n'] if a['d_n'] else 0:.2f}", flush=True)
        print(f"  per sesi (R/M/konst/id): " + ' '.join(f"{k}:{v[0]}/{v[1]}/{v[2]}/{v[3]}" for k, v in per.items()), flush=True)
    return out


def butir15():
    """Butir 1 dan 5: state blok lawan siapa yang memulihkan ronde itu (kondisi hidup)."""
    from collections import Counter
    cnt = Counter(); ronde = Counter(); det = []
    for lab in SESS:
        camp = 'outdoor' if lab[0] in 'AB' else 'indoor'
        r = kondisi(lab, True, True, want_rows=True)
        for row in r['rows']:
            allstat = all(s == 'STATIC' for s in row['states'])
            anystat = any(s == 'STATIC' for s in row['states'])
            key = ('semua STATIC' if allstat else ('sebagian STATIC' if anystat else 'tanpa STATIC'))
            ronde[(camp, key, 'R')] += 1
            if row['bob']: ronde[(camp, key, 'Bob')] += 1
            if row['const']: ronde[(camp, key, 'konstan')] += 1
            if row['ident']: ronde[(camp, key, 'identitas')] += 1
            for s in row['states']:
                cnt[(camp, s, 'blok')] += 1
                if row['bob']: cnt[(camp, s, 'blok_Bob')] += 1
                if row['const']: cnt[(camp, s, 'blok_konstan')] += 1
        det.append((lab, r['R'], r['M'], r['const']))
    print('\nBUTIR 1: blok menurut state, dan ronde yang memuatnya')
    for camp in ('outdoor', 'indoor'):
        for s in ('DYNAMIC', 'STATIC', 'BYPASS'):
            b = cnt[(camp, s, 'blok')]
            if b:
                print(f"  {camp:8} {s:8} blok dalam ronde {b:5}  di ronde yang Bob pulihkan {cnt[(camp,s,'blok_Bob')]:4} "
                      f"({100*cnt[(camp,s,'blok_Bob')]/b:4.1f}%)  penyerang konstan {cnt[(camp,s,'blok_konstan')]:4} "
                      f"({100*cnt[(camp,s,'blok_konstan')]/b:4.1f}%)")
    print('\nBUTIR 5: ronde menurut komposisi STATIC')
    for camp in ('outdoor', 'indoor'):
        for key in ('semua STATIC', 'sebagian STATIC', 'tanpa STATIC'):
            R = ronde[(camp, key, 'R')]
            if R:
                print(f"  {camp:8} {key:16} R={R:4} Bob={ronde[(camp,key,'Bob')]:4} "
                      f"konstan={ronde[(camp,key,'konstan')]:4} identitas={ronde[(camp,key,'identitas')]:4}")
    print('  per sesi (R/M/konst):', ' '.join(f"{l}:{R}/{M}/{C}" for l, R, M, C in det))


if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] in ('empat', 'butir15'):
    (empat_kondisi() if sys.argv[1] == 'empat' else butir15())
