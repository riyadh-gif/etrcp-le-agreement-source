#!/usr/bin/env python3
"""Ablasi dither Layer-1 (konstanta publik NP_CONST), sebelas sesi sah.

READ-ONLY terhadap files/ dan hasil/harvest*. Menulis hanya ke
hasil/ablasi_dither_layer1/.

Jalur yang dijalankan adalah replika byte-setia Layer 1 yang gerbangnya sudah
lolos: analisis/m4_gerbang_ro.py (Alice, 514/514 persis) dan
analisis/m4_gerbang_bob.py (Bob, 514/514 fungsional termasuk cacah attempt
EXHAUSTED persis). Masukannya keluaran H-CAP tersimpan di snapshot
hasil/harvest_pra_ablasi_20260828/, bukan hasil/harvest/ yang sedang ditimpa
oleh gerbang pipeline penuh yang berjalan paralel.

Kondisi:
  ON   noise_perturbation(block, block_idx) diterapkan, seperti kode hidup
       (ETRCP_LE_Alice.py:385; ETRCP_LE_Bob.py:535)
  OFF  langkah itu DILEWATI: fitur diekstraksi langsung dari blok H-CAP.
       Bukan mengubah konstanta (uniform(0.5,1.5) tak bisa dibuat identitas
       lewat seed); langkahnya yang dibypass, identik di kedua node.

Yang tidak disentuh: H-CAP (hulu), fuzzy_quantize, generate_dual_ro, encapsulate,
safety_net, T_max, dither Layer-2 (tidak ada di jalur ini).
"""
import csv, json, sys
from collections import Counter
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import m4_gerbang_ro as A          # noqa: E402
import m4_gerbang_bob as B         # noqa: E402
from m4_kurva_recovery import cayley   # noqa: E402

BASE = A.BASE
SNAP = BASE / 'hasil' / 'harvest_pra_ablasi_20260828'
OUT = BASE / 'hasil' / 'ablasi_dither_layer1'
OUT.mkdir(exist_ok=True)
A.HARVEST = SNAP; B.HARVEST = SNAP          # baca snapshot, bukan harvest hidup

SESS = [('A1','AULIA_S1','aulia',2),('A2','AULIA_S2','aulia',6),('A3','AULIA_S3','aulia',2),
        ('B1','MITA_S1','mita',6),('B2','MITA_S2','mita',2),('B3','MITA_S3','mita',3),('B4','MITA_S4','mita',3),
        ('C','IN_LAB1','mita',30),('D','IN_KORIDOR','mita',6),('E','IN_NLOS1','mita',8),('F','IN_NLOS2','mita',68)]


def features(signal, states_ordered, num_bins, perturb):
    """Blok usable berurut → (block_idx, amp, tv). Aturan retensi identik Alice/Bob."""
    out = []
    for b, st in states_ordered:
        if st == 'DROP':
            continue
        blk = signal[b*A.BLOCK_SIZE: min((b+1)*A.BLOCK_SIZE, len(signal))]
        if len(blk) == 0 or np.any(np.isnan(blk)):
            continue
        x = A.noise_perturbation(blk, b) if perturb else blk
        amp, tv = A.extract_hybrid_features(x, num_bins)
        if len(amp) == 0:
            continue
        out.append((b, amp, tv))
    return out


def alice_rounds(scen, num_bins, perturb):
    """Ulangi loop main() ETRCP_LE_Alice: akumulasi 8 bin, reset, sisa >= num_bins."""
    sig = A.load_signal(scen); st = A.load_statelog(scen)
    feats = features(sig, st, num_bins, perturb)
    rounds = []; acc_a, acc_t, acc_b = [], [], []
    for b, amp, tv in feats:
        acc_a.extend(amp.tolist()); acc_t.extend(tv.tolist()); acc_b.append(b)
        if len(acc_a) >= A.MIN_BINS_PER_RO:
            ro1, ro2 = A.generate_dual_ro(np.array(acc_a), np.array(acc_t))
            rounds.append(dict(blocks=list(acc_b), ro1=ro1, ro2=ro2))
            acc_a, acc_t, acc_b = [], [], []
    if len(acc_a) >= num_bins:
        ro1, ro2 = A.generate_dual_ro(np.array(acc_a), np.array(acc_t))
        rounds.append(dict(blocks=list(acc_b), ro1=ro1, ro2=ro2))
    return rounds, [b for b, _, _ in feats]


def encapsulate(pin, ro1, ro2):
    """alice_encapsulate (ETRCP_LE_Alice.py:255-286) dengan PIN diberikan."""
    import ascon
    h = ascon.hash(pin.encode(), variant='Ascon-Hash', hashlength=32).hex()
    sb = B.ro_seed_bytes(ro1, ro2)
    pat = B.derive_shuffle_pattern(sb, B.PIN_LENGTH)
    shuffled = ''.join(pin[pos] for pos in pat)
    masked = B.xor_bits(shuffled, B.pin_mask(sb, B.PIN_LENGTH))
    return masked, h


def bob_round(scen, blocks, spin, hsh, prof, perturb, sig, states):
    p = B.PROFILES[prof]
    acc_a, acc_t = [], []
    for b in blocks:
        if b not in states or states[b] == 'DROP':
            return 'unavail', 0, None, None
        blk = sig[b*B.BLOCK_SIZE: min((b+1)*B.BLOCK_SIZE, len(sig))]
        if len(blk) == 0 or np.any(np.isnan(blk)):
            return 'unavail', 0, None, None
        x = B.noise_perturbation(blk, b) if perturb else blk
        a, t = B.extract_hybrid_features(x, p['NUM_BINS'])
        if len(a) == 0:
            return 'unavail', 0, None, None
        acc_a.extend(a.tolist()); acc_t.extend(t.tolist())
    ro1, ro2, aq, tq = B.generate_dual_ro(np.array(acc_a), np.array(acc_t), p)
    if B.bob_decapsulate(ro1, ro2, spin, hsh)[1]:
        return 'direct', 0, ro1, ro2
    found, attempts, reason = B.safety_net(ro1, ro2, aq, tq, spin, hsh, p['TMAX'])
    if found:
        return ('depth1' if reason.startswith('CORRECTED_DEPTH_1') else 'depth2'), attempts, ro1, ro2
    return 'exhausted', attempts, ro1, ro2


def run_condition(label, scen, prof, perturb, pins):
    num_bins = 4 if prof == 'aulia' else 8
    rounds, usable = alice_rounds(scen, num_bins, perturb)
    sig = B.load_signal(scen, 'bob'); states = B.load_states(scen, 'bob')
    rows = []
    for k, r in enumerate(rounds):
        pin = pins[k] if k < len(pins) else pins[-1]
        spin, hsh = encapsulate(pin, r['ro1'], r['ro2'])
        kind, att, rb1, rb2 = bob_round(scen, r['blocks'], spin, hsh, prof, perturb, sig, states)
        d = None if rb1 is None else cayley(list(rb1), list(r['ro1'])) + cayley(list(rb2), list(r['ro2']))
        rows.append(dict(S=label, cond='ON' if perturb else 'OFF', round=k,
                         blocks=f"{r['blocks'][0]}-{r['blocks'][-1]}", kind=kind, attempts=att, cayley=d))
    return rows, usable


def gate(label, scen, prof, expected_M):
    """Replika ON harus mereproduksi RO Alice, payload Alice, dan reason Bob tersimpan."""
    gt = list(csv.DictReader(open(SNAP/scen/'alice_groundtruth_PINs.csv')))
    pay = list(csv.DictReader(open(SNAP/scen/'alice_public_payload.csv')))
    dec = list(csv.DictReader(open(SNAP/scen/'bob_decapsulation_results.csv')))
    pins = [g['original_PIN_binary'] for g in gt]
    num_bins = 4 if prof == 'aulia' else 8
    rounds, _ = alice_rounds(scen, num_bins, True)
    assert len(rounds) == len(gt) == len(pay) == len(dec), (label, len(rounds), len(gt))
    bad = 0
    for r, g, pr in zip(rounds, gt, pay):
        if [int(x) for x in g['RO1'].split(',')] != r['ro1'].tolist() or [int(x) for x in g['RO2'].split(',')] != r['ro2'].tolist():
            bad += 1; continue
        masked, h = encapsulate(g['original_PIN_binary'], r['ro1'], r['ro2'])
        if masked != pr['masked_PIN_binary'] or h != pr['hash_ascon']:
            bad += 1
    rows, _ = run_condition(label, scen, prof, True, pins)
    M = sum(1 for x in rows if x['kind'] in ('direct', 'depth1', 'depth2'))
    kinds_ok = sum(1 for x, d in zip(rows, dec)
                   if x['kind'] == ('direct' if d['reason'] == 'HASH_VERIFIED' else 'depth1' if d['reason'].startswith('CORRECTED_DEPTH_1')
                                    else 'depth2' if d['reason'].startswith('CORRECTED_DEPTH_2') else 'exhausted' if d['reason'].startswith('EXHAUSTED') else 'unavail')
                   and (x['kind'] != 'exhausted' or x['attempts'] == int(d['recovery_attempts'])))
    return dict(R=len(rounds), M=M, expected=expected_M, alice_mismatch=bad, bob_match=kinds_ok, pins=pins)


def main():
    print('=' * 78); print('GERBANG REPLIKA (kondisi ON lawan artefak tersimpan di snapshot)'); print('=' * 78)
    print(f"{'S':<3}{'R':>5}{'M':>5}{'M exp':>7}{'RO+payload Alice':>18}{'reason+attempt Bob':>20}")
    gate_ok = True; pins_all = {}
    for label, scen, prof, expM in SESS:
        g = gate(label, scen, prof, expM); pins_all[label] = g['pins']
        ok = g['alice_mismatch'] == 0 and g['bob_match'] == g['R'] and g['M'] == expM
        gate_ok &= ok
        print(f"{label:<3}{g['R']:>5}{g['M']:>5}{expM:>7}{(str(g['R']-g['alice_mismatch'])+'/'+str(g['R'])):>18}{(str(g['bob_match'])+'/'+str(g['R'])):>20}  {'OK' if ok else 'GAGAL'}")
    if not gate_ok:
        print('\nGERBANG GAGAL — ablasi tidak dijalankan.'); sys.exit(1)
    print('\nGERBANG LOLOS — replika mereproduksi RO, payload, reason, dan cacah attempt tersimpan di 11 sesi.\n')

    # ---------------- ablasi ----------------
    allrows = []; summary = []
    for label, scen, prof, expM in SESS:
        on, usable_on = run_condition(label, scen, prof, True, pins_all[label])
        off, usable_off = run_condition(label, scen, prof, False, pins_all[label])
        assert usable_on == usable_off, f'{label}: himpunan blok usable berubah'   # kontrol internal
        allrows += on + off
        def summ(rows):
            c = Counter(r['kind'] for r in rows); M = c['direct']+c['depth1']+c['depth2']
            return dict(R=len(rows), M=M, direct=c['direct'], d1=c['depth1'], d2=c['depth2'], exh=c['exhausted'], unav=c['unavail'])
        so, sf = summ(on), summ(off)
        st = A.load_statelog(scen); accepted = sum(1 for _, s_ in st if s_ != 'DROP')
        summary.append(dict(S=label, kind='outdoor' if label[0] in 'AB' else 'indoor', hcap_accepted=accepted, usable=len(usable_on),
                            R_on=so['R'], M_on=so['M'], R_off=sf['R'], M_off=sf['M'],
                            direct_on=so['direct'], d1_on=so['d1'], d2_on=so['d2'], exh_on=so['exh'], unav_on=so['unav'],
                            direct_off=sf['direct'], d1_off=sf['d1'], d2_off=sf['d2'], exh_off=sf['exh'], unav_off=sf['unav'],
                            failstop_on=int(so['M']==0), failstop_off=int(sf['M']==0)))
        with open(OUT/f'{scen}_rounds.csv', 'w', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=list((on+off)[0].keys())); w.writeheader(); w.writerows(on+off)
    with open(OUT/'summary.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary[0].keys())); w.writeheader(); w.writerows(summary)

    print('=' * 78); print('TABEL UTAMA — 11 sesi x 2 kondisi'); print('=' * 78)
    print(f"{'S':<3}{'blok':>5}{'usab':>5}{'R':>4} | {'M on':>5}{'yield':>7}{'dir/d1/d2/exh':>15} | {'M off':>6}{'yield':>7}{'dir/d1/d2/exh':>15} | {'FS':>3}")
    for s in summary:
        print(f"{s['S']:<3}{s['hcap_accepted']:>5}{s['usable']:>5}{s['R_on']:>4} | {s['M_on']:>5}{s['M_on']/s['R_on']*100:>6.1f}%"
              f"{f'{s[chr(100)+chr(105)+chr(114)+chr(101)+chr(99)+chr(116)+chr(95)+chr(111)+chr(110)]}/{s['d1_on']}/{s['d2_on']}/{s['exh_on']}':>15} | "
              f"{s['M_off']:>6}{s['M_off']/s['R_off']*100:>6.1f}%{f'{s[chr(100)+chr(105)+chr(114)+chr(101)+chr(99)+chr(116)+chr(95)+chr(111)+chr(102)+chr(102)]}/{s['d1_off']}/{s['d2_off']}/{s['exh_off']}':>15} | {'YA' if s['failstop_off'] else '-':>3}")
        assert s['R_on'] == s['R_off']
    for kind in ('outdoor', 'indoor', 'all'):
        sub = [s for s in summary if kind == 'all' or s['kind'] == kind]
        Ron = sum(s['R_on'] for s in sub); Mon = sum(s['M_on'] for s in sub); Moff = sum(s['M_off'] for s in sub)
        print(f"  {kind:<8} R={Ron:<4} M on={Mon:<4} ({Mon/Ron*100:5.1f}%)   M off={Moff:<4} ({Moff/Ron*100:5.1f}%)   rasio off/on = {Moff/Mon if Mon else float('nan'):.3f}   fail-stop off: {sum(s['failstop_off'] for s in sub)}/{len(sub)}")

    print('\n' + '=' * 78); print('JARAK CAYLEY RO_A lawan RO_B, per kampanye, kedua kondisi (ronde usable)'); print('=' * 78)
    for kind in ('outdoor', 'indoor'):
        for cond in ('ON', 'OFF'):
            ds = [r['cayley'] for r in allrows if r['cond'] == cond and r['cayley'] is not None and (('outdoor' if r['S'][0] in 'AB' else 'indoor') == kind)]
            c = Counter(ds); n = len(ds)
            frac = lambda lo, hi: sum(v for d, v in c.items() if lo <= d <= hi)/n*100
            print(f"  {kind:<8} {cond:<4} n={n:<4} d<=1: {frac(0,1):5.1f}%  d=2: {frac(2,2):5.1f}%  d>=3: {frac(3,99):5.1f}%   median={int(np.median(ds))}  mean={np.mean(ds):.2f}   hist={dict(sorted(c.items()))}")
    print('\nPemulihan lawan jarak, kedua kondisi (gabungan 11 sesi):')
    for cond in ('ON', 'OFF'):
        sub = [r for r in allrows if r['cond'] == cond and r['cayley'] is not None]
        line = f"  {cond:<4}"
        for lo, hi, lab in ((0,1,'d<=1'),(2,2,'d=2'),(3,99,'d>=3')):
            sel = [r for r in sub if lo <= r['cayley'] <= hi]; ok = sum(1 for r in sel if r['kind'] != 'exhausted')
            line += f"  {lab}: {ok}/{len(sel)} ({ok/len(sel)*100 if sel else 0:5.1f}%)"
        print(line)
    print(f'\nArtefak: {OUT}/summary.csv dan {OUT}/<SKENARIO>_rounds.csv')


if __name__ == '__main__':
    main()
