#!/usr/bin/env python3
"""R1-6: cacah uji kandidat dan waktu dinding penyerang terbatas, konfigurasi asli, sebelas sesi.

Penyerang tanpa kanal dijalankan ulang TANPA pemangkasan d>=3 (e35 memangkas ronde yang mustahil
dipulihkan; penyerang nyata tidak tahu d, jadi ia membayar anggaran penuh). Satu 'uji kandidat' =
satu evaluasi bob_decapsulate (derivasi D, pi, mu dari satu pasangan rank string + Ascon-Hash PIN
lawan komitmen c). Per masukan per ronde: 1 uji langsung + paling banyak min(Tmax, cacah kandidat)
uji swap; Tmax 500 (Scenario A, profil aulia) atau 100 (B dan indoor, profil mita).
Masukan: identitas; konstanta L dBm x u_b untuk L di kisi enam level. Kisi tiga level Table 9
{-30,-50,-75} adalah himpunan bagian, dihitung dari hasil per level.
GERBANG: status pulih per ronde per masukan harus sama dengan hasil/e35/legit_rounds.csv.
Bob: cacah dari recovery_attempts dan wall_ms_decap_total di bob_decapsulation_results.csv
(host Bob saat replay, bukan host ini).
Keluaran: hasil/analisis_r2/t3_ronde.csv, stdout -> t3_keluaran.txt.
Pakai: python3 hasil/analisis_r2/t3_anggaran_kerja.py > hasil/analisis_r2/t3_keluaran.txt
"""
import csv, platform, statistics as st, sys, time
from pathlib import Path
import numpy as np

import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
ROOT = Path(_AR.ROOT)
sys.path.insert(0, str(ROOT / 'analisis'))
import ablasi_dither_layer1 as X   # noqa: E402  (menyetel HARVEST ke harvest_pra_ablasi_20260828)
A, B = X.A, X.B
GRID = (-16.0, -30.0, -40.0, -50.0, -60.0, -75.0)
OUT = ROOT / 'hasil' / 'analisis_r2'
OK = lambda r: r == 'HASH_VERIFIED' or r.startswith('CORRECTED')


def rows(p):
    with open(p) as f:
        return list(csv.DictReader(f))


def feats_const(sigA, blocks, nb, level):
    fa, ft = [], []
    for b in blocks:
        n = len(sigA[b*A.BLOCK_SIZE: min((b+1)*A.BLOCK_SIZE, len(sigA))])
        u = np.random.RandomState(A.NP_CONST + b).uniform(0.5, 1.5, n)
        a_, t_ = A.extract_hybrid_features(level * u, nb); fa += a_.tolist(); ft += t_.tolist()
    return np.array(fa), np.array(ft)


def search(c1, c2, aq, tq, spin, hsh, tmax):
    """-> (pulih, uji_kandidat, detik). Tanpa pemangkasan."""
    t0 = time.perf_counter()
    if B.bob_decapsulate(c1, c2, spin, hsh)[1]:
        return True, 1, time.perf_counter() - t0
    found, att, _ = B.safety_net(c1, c2, aq, tq, spin, hsh, tmax)
    return found, 1 + att, time.perf_counter() - t0


def main():
    e35 = rows(ROOT / 'hasil' / 'e35' / 'legit_rounds.csv')
    out = []
    for lab, scen, prof, _ in X.SESS:
        p = B.PROFILES[prof]; nb = p['NUM_BINS']; tmax = p['TMAX']
        sigA = A.load_signal(scen); pay = B.load_payload(scen); dec = B.load_decap(scen)
        rr, _ = X.alice_rounds(scen, nb, True); er = [r for r in e35 if r['S'] == lab]
        assert len(rr) == len(pay) == len(dec) == len(er), lab
        for k, (r, pr, d, e) in enumerate(zip(rr, pay, dec, er)):
            spin, hsh = pr['masked_PIN_binary'], pr['hash_ascon']
            row = dict(S=lab, round=k, beta=len(r['ro1']), tmax=tmax,
                       bob_ok=int(OK(d['reason'])), bob_unavail=int(d['reason'] == 'BLOCK_UNAVAILABLE'),
                       bob_tests=0 if d['reason'] == 'BLOCK_UNAVAILABLE' else 1 + int(d['recovery_attempts']),
                       bob_ms=float(d['wall_ms_decap_total'] or 0))
            ins = {'identitas': None}; ins.update({f'grid_{int(L)}': L for L in GRID})
            for name, L in ins.items():
                if L is None:
                    n1, n2 = len(r['ro1']), len(r['ro2'])
                    c1, c2, aq, tq = np.arange(n1), np.arange(n2), np.zeros(n1), np.zeros(n2)
                else:
                    c1, c2, aq, tq = B.generate_dual_ro(*feats_const(sigA, r['blocks'], nb, L), p)
                ok, n, sec = search(np.asarray(c1), np.asarray(c2), aq, tq, spin, hsh, tmax)
                assert int(ok) == int(e[f'ok_{name}']), (lab, k, name, ok, e[f'ok_{name}'])
                row[f'{name}_ok'] = int(ok); row[f'{name}_tests'] = n; row[f'{name}_s'] = sec
            out.append(row)
        print(f'# {lab} selesai', file=sys.stderr, flush=True)

    with open(OUT / 't3_ronde.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)

    P = print
    P(f'host: {platform.processor() or platform.machine()}, python {platform.python_version()}, satu proses')
    P('GERBANG: status pulih identitas + enam level = e35/legit_rounds.csv untuk 514 ronde: lulus\n')
    G3 = ('grid_-30', 'grid_-50', 'grid_-75'); G6 = tuple(f'grid_{int(L)}' for L in GRID)
    for camp, sel in (('outdoor A (Tmax 500)', lambda r: r['S'][0] == 'A'), ('outdoor B (Tmax 100)', lambda r: r['S'][0] == 'B'),
                      ('outdoor A+B', lambda r: r['S'][0] in 'AB'), ('indoor (Tmax 100)', lambda r: r['S'][0] not in 'AB')):
        g = [r for r in out if sel(r)]; n = len(g)
        P(f'=== {camp}: {n} ronde diumumkan ===')
        def rep(name, tests, oks, secs):
            P(f'  {name:<26} uji/ronde rerata {st.mean(tests):7.1f}  maks {max(tests):5d}  total {sum(tests):7d}  '
              f'pulih {sum(oks):4d}/{n}  detik total {sum(secs):8.2f}  ms/ronde rerata {1000*st.mean(secs):7.2f}')
        rep('Bob (host Bob, replay)', [r['bob_tests'] for r in g], [r['bob_ok'] for r in g], [r['bob_ms']/1000 for r in g])
        rep('identitas', [r['identitas_tests'] for r in g], [r['identitas_ok'] for r in g], [r['identitas_s'] for r in g])
        rep('konstanta -50 dBm', [r['grid_-50_tests'] for r in g], [r['grid_-50_ok'] for r in g], [r['grid_-50_s'] for r in g])
        for lab_, G in (('kisi 3 level (Table 9)', G3), ('kisi 6 level (Table 7)', G6)):
            # penyerang berhenti di level pertama yang lolos (urutan kisi); kalau tidak lolos, bayar semua level
            tests, oks, secs = [], [], []
            for r in g:
                t = s_ = 0; ok = 0
                for nm in G:
                    t += r[f'{nm}_tests']; s_ += r[f'{nm}_s']
                    if r[f'{nm}_ok']: ok = 1; break
                tests.append(t); oks.append(ok); secs.append(s_)
            rep(lab_ + ' berhenti-di-lolos', tests, oks, secs)
            rep(lab_ + ' semua level', [sum(r[f'{nm}_tests'] for nm in G) for r in g],
                [int(any(r[f'{nm}_ok'] for nm in G)) for r in g], [sum(r[f'{nm}_s'] for nm in G) for r in g])
    allsec = [r[f'{nm}_s'] for r in out for nm in ('identitas',) + G6]; alltest = [r[f'{nm}_tests'] for r in out for nm in ('identitas',) + G6]
    P(f'\nlaju uji kandidat Python, host ini: {sum(alltest)/sum(allsec):.0f} uji/detik ({sum(alltest)} uji, {sum(allsec):.1f} s)')
    bt = [r['bob_tests'] for r in out if not r['bob_unavail']]; bs = [r['bob_ms'] for r in out if not r['bob_unavail']]
    P(f'laju Bob (host Bob, replay, termasuk overhead): {sum(bt)/(sum(bs)/1000):.0f} uji/detik ({sum(bt)} uji)')


if __name__ == '__main__':
    main()
