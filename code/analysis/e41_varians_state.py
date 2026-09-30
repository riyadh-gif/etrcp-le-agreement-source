#!/usr/bin/env python3
"""E41: kenapa penyerang berhasil di blok STATIC. Varians, label, dan simbol unik dA.

Read-only. Memakai replika H-CAP E40 (gerbang 22/22) dan jalur Layer-1 yang sama.
Menulis satu CSV per blok, lalu menganalisis dari CSV.

Pakai: python3 analisis/e41_varians_state.py kumpul    -> hasil/e41/blok.csv
       python3 analisis/e41_varians_state.py analisis   -> butir 1, 2, 3
       python3 analisis/e41_varians_state.py viii       -> butir 4
"""
import csv, os, sys
import numpy as np
from scipy.signal import medfilt
HERE = os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT = _AR.ROOT
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
import m4_gerbang_ro as RO
import m4_gerbang_bob as BB
from e40_hcap_static import hcap, load_raw, SESS, HARVEST, BLOCK, NAMES, SIGMA_REF, kondisi
OUT = os.path.join(ROOT, 'hasil/e41'); os.makedirs(OUT, exist_ok=True)
CSVP = os.path.join(OUT, 'blok.csv')


def block_stats(rssi, b):
    """sigma^2 dan rho persis seperti H-CAP: medfilt(3) lalu var ddof=1."""
    x_raw = rssi[b * BLOCK: (b + 1) * BLOCK]
    if len(x_raw) < 3:
        return None
    x = medfilt(x_raw, kernel_size=3)
    v = float(np.var(x, ddof=1))
    return v, v / SIGMA_REF


def kumpul():
    rows = []
    for lab in SESS:
        pa, pb, prof = SESS[lab]
        camp = 'outdoor' if lab[0] in 'AB' else 'indoor'
        nb = 4 if prof == 'aulia' else 8
        raw = load_raw(pa)
        sig, states = hcap(raw, True)
        r = kondisi(lab, True, True, want_rows=True)
        blk2round = {}
        for ri, row in enumerate(r['rows']):
            for b in row['blocks']:
                blk2round[b] = row
        for b, st in enumerate(states):
            bs = block_stats(raw, b)
            if bs is None:
                continue
            v, rho = bs
            row = blk2round.get(b)
            # simbol unik dA pada blok ini (fitur setelah pengali Layer-1, seperti Alice)
            nu_raw = nu_q = ''
            if st != 4:
                blk = sig[b * BLOCK: min((b + 1) * BLOCK, len(sig))]
                if len(blk) and not np.any(np.isnan(blk)):
                    x = RO.noise_perturbation(blk, b)
                    amp, tv = RO.extract_hybrid_features(x, nb)
                    if len(amp):
                        nu_raw = len(set(np.round(amp, 6).tolist()))
                        aq = RO.fuzzy_quantize(amp, RO.AMP_QUANTUM, RO.FUZZY_AMP_THRESHOLD)
                        nu_q = len(set(aq.tolist()))
            rows.append(dict(sesi=lab, kampanye=camp, blok=b, state=NAMES[st],
                             sigma2=f"{v:.4f}", rho=f"{rho:.4f}", nbins=nb,
                             dalam_ronde=int(row is not None),
                             bob=int(bool(row and row['bob'])), konstan=int(bool(row and row['const'])),
                             identitas=int(bool(row and row['ident'])),
                             cayley='' if not row or row['d'] is None else row['d'],
                             unik_dA_mentah=nu_raw, unik_dA_kuantisasi=nu_q))
        print(f"  {lab} selesai ({len(rows)} baris)", flush=True)
    with open(CSVP, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print('ditulis', CSVP)


def load():
    return [r for r in csv.DictReader(open(CSVP))]


def q(xs, p):
    return float(np.percentile(xs, p)) if xs else float('nan')


def analisis():
    rows = [r for r in load() if r['dalam_ronde'] == '1']
    print("BUTIR 1: sebaran varians blok menurut hasil penyerang konstan\n")
    for camp in ('outdoor', 'indoor'):
        for who, key in (('penyerang konstan', 'konstan'), ('Bob', 'bob')):
            yes = [float(r['sigma2']) for r in rows if r['kampanye'] == camp and r[key] == '1']
            no = [float(r['sigma2']) for r in rows if r['kampanye'] == camp and r[key] == '0']
            print(f"  {camp:8} {who:18} pulih  n={len(yes):4} sigma^2 median {np.median(yes) if yes else float('nan'):7.2f} "
                  f"[p10 {q(yes,10):6.2f}, p90 {q(yes,90):7.2f}]  rho median {np.median(yes)/SIGMA_REF if yes else float('nan'):5.2f}")
            print(f"  {camp:8} {'':18} tidak  n={len(no):4} sigma^2 median {np.median(no) if no else float('nan'):7.2f} "
                  f"[p10 {q(no,10):6.2f}, p90 {q(no,90):7.2f}]  rho median {np.median(no)/SIGMA_REF if no else float('nan'):5.2f}")
        print()
    print("BUTIR 2: apakah ada blok DYNAMIC/BYPASS bervarians serendah STATIC")
    st = [float(r['sigma2']) for r in rows if r['state'] == 'STATIC']
    other = [(r['state'], float(r['sigma2'])) for r in rows if r['state'] in ('DYNAMIC', 'BYPASS')]
    hi = max(st) if st else float('nan')
    overlap = [s for s, v in other if v <= hi]
    print(f"  STATIC n={len(st)} sigma^2 maks {hi:.3f}; DYNAMIC+BYPASS n={len(other)} dengan sigma^2 <= {hi:.3f}: {len(overlap)}")
    print(f"  rentang analitik H-CAP: STATIC < 1.20, DROP 1.20-3.60, BYPASS 3.60-8.40, DROP 8.40-10.80, DYNAMIC > 10.80")
    print("  -> tidak ada blok pembanding: label dan varians tidak dapat dipisahkan pada data ini.\n")
    print("  Pengganti: gradien varians DI DALAM setiap kelas (indoor, blok dalam ronde)")
    for state in ('STATIC', 'BYPASS', 'DYNAMIC'):
        sel = [r for r in rows if r['kampanye'] == 'indoor' and r['state'] == state]
        if len(sel) < 8:
            print(f"    {state:8} n={len(sel)} terlalu sedikit"); continue
        vs = sorted(float(r['sigma2']) for r in sel); med = np.median(vs)
        lo = [r for r in sel if float(r['sigma2']) <= med]; hiq = [r for r in sel if float(r['sigma2']) > med]
        f = lambda g, k: 100 * sum(1 for r in g if r[k] == '1') / len(g) if g else float('nan')
        print(f"    {state:8} n={len(sel):4} median sigma^2 {med:7.3f} | separuh bawah konstan {f(lo,'konstan'):5.1f}% Bob {f(lo,'bob'):5.1f}%"
              f" | separuh atas konstan {f(hiq,'konstan'):5.1f}% Bob {f(hiq,'bob'):5.1f}%")
    print("\nBUTIR 3: simbol unik dA per blok (dari nbins bin), menurut state dan hasil penyerang")
    for camp in ('outdoor', 'indoor'):
        for state in ('STATIC', 'BYPASS', 'DYNAMIC'):
            sel = [r for r in rows if r['kampanye'] == camp and r['state'] == state and r['unik_dA_kuantisasi']]
            if not sel: continue
            nb = int(sel[0]['nbins'])
            for key, nm in (('konstan', 'penyerang pulih'), ('bob', 'Bob pulih')):
                yes = [int(r['unik_dA_kuantisasi']) for r in sel if r[key] == '1']
                no = [int(r['unik_dA_kuantisasi']) for r in sel if r[key] == '0']
                if key == 'konstan':
                    print(f"  {camp:8} {state:8} n={len(sel):4} (dari {nb} bin)  mentah median "
                          f"{np.median([int(r['unik_dA_mentah']) for r in sel]):.1f}  kuantisasi median {np.median([int(r['unik_dA_kuantisasi']) for r in sel]):.1f}")
                print(f"      {nm:16} ya n={len(yes):4} median {np.median(yes) if yes else float('nan'):4.1f} | "
                      f"tidak n={len(no):4} median {np.median(no) if no else float('nan'):4.1f}")


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'analisis'
    if cmd == 'kumpul': kumpul()
    elif cmd == 'analisis': analisis()


def dominasi():
    """Mekanisme: rasio suku pengali terhadap suku kanal per blok (lanjutan E35 §2).

    Fitur dA blok = range(y_b * u_b). Suku pengali ~ |mean(y_b)| * range(u_b); suku kanal ~
    range(y_b). Rasio besar berarti urutan bin ditentukan u_b, yang penyerang tahu.
    """
    rows = [r for r in load() if r['dalam_ronde'] == '1']
    raws = {}
    for lab in SESS:
        raws[lab] = hcap(load_raw(SESS[lab][0]), True)[0]
    print("MEKANISME: rasio suku pengali / suku kanal per blok\n")
    for camp in ('outdoor', 'indoor'):
        for key, nm in (('konstan', 'penyerang konstan'), ('bob', 'Bob')):
            for want, tag in (('1', 'pulih'), ('0', 'tidak')):
                vals = []
                for r in rows:
                    if r['kampanye'] != camp or r[key] != want: continue
                    sig = raws[r['sesi']]; b = int(r['blok'])
                    blk = sig[b*BLOCK:min((b+1)*BLOCK, len(sig))]
                    if len(blk) == 0 or np.any(np.isnan(blk)): continue
                    u = np.random.RandomState(RO.NP_CONST + b).uniform(0.5, 1.5, len(blk))
                    kanal = float(np.max(blk) - np.min(blk))
                    pengali = abs(float(np.mean(blk))) * float(np.max(u) - np.min(u))
                    if kanal > 0: vals.append(pengali / kanal)
                if vals:
                    print(f"  {camp:8} {nm:18} {tag:6} n={len(vals):4} rasio median {np.median(vals):8.2f} "
                          f"[p10 {q(vals,10):7.2f}, p90 {q(vals,90):8.2f}]")
        print()


if __name__ == '__main__' and len(sys.argv) > 1 and sys.argv[1] == 'dominasi':
    dominasi()
