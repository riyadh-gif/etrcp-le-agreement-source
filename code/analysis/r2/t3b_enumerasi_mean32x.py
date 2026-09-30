#!/usr/bin/env python3
"""R1-6 (bagian enumerasi dan konfigurasi mean/bin-32): cacah uji kandidat, waktu dinding, peluang sukses.

Masukan (read-only):
  dokumen/temuan/R33_hasil.md          tabel per ronde keluaran enumerate.c (parse_r33.py), anggaran 1e8
  hasil/r51_r52/r51_enumerasi.txt      indeks tuntas 21 ronde yang kena anggaran (R51, dihitung, 57/57 tervalidasi)
  analisis/serangan/r51_{0..3}.out     verifikasi empiris 4 ronde (budget=0), dengan detik
  hasil/bagian4/harvest_mean32x/<S>_*/bob_decapsulation_results.csv   Bob mean/bin-32 hidup
Pakai: python3 hasil/analisis_r2/t3b_enumerasi_mean32x.py > hasil/analisis_r2/t3b_keluaran.txt
"""
import csv, glob, math, re, statistics as st

import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
ROOT = _AR.ROOT
SPACE = math.factorial(8) ** 2
OK = lambda r: r == 'HASH_VERIFIED' or r.startswith('CORRECTED')

r33 = []
for ln in open(f'{ROOT}/dokumen/temuan/R33_hasil.md'):
    m = re.match(r'\| (\S+) \| (\d+) \| (\d+) \| (ya|>=anggaran) \| ([\d,]+) \| 2\^[\d.]+ \| ([\d.]+) \| (OK|-) \|', ln)
    if m:
        r33.append(dict(sess=m[1], blk=m[2], d=int(m[3]), found=m[4] == 'ya', tried=int(m[5].replace(',', '')), secs=float(m[6])))
assert len(r33) == 78 and sum(r['found'] for r in r33) == 57
idx = {}
for ln in open(f'{ROOT}/hasil/r51_r52/r51_enumerasi.txt'):
    m = re.match(r'\| (\S+) \| (\d+) \| (\d+) \| ([\d,]+) \| 2\^', ln)
    if m:
        idx[(m[1], m[2])] = int(m[4].replace(',', ''))
assert len(idx) == 21
cost = [(r['sess'], r['tried'] if r['found'] else idx[(r['sess'], r['blk'])]) for r in r33]
out = [c for s, c in cost if s.startswith(('AULIA', 'MITA'))]; ind = [c for s, c in cost if s.startswith('IN_')]
assert len(out) == 15 and len(ind) == 63
lg = lambda x: math.log2(x) if x > 0 else 0.0

P = print
P(f'ruang (8!)^2 = {SPACE:,} = 2^{lg(SPACE):.2f}; populasi = transkrip mean/bin-32 (78 ronde diumumkan)')
for name, g in (('outdoor', out), ('indoor', ind), ('semua', out + ind)):
    P(f'  {name:<8} n={len(g):>2}  median uji sampai pulih 2^{lg(st.median(g)):.1f}  maks 2^{lg(max(g)):.2f}  '
      f'total 2^{lg(sum(g)):.2f}  pulih 100%')
for B in (1, 101, 213, 303, 606, 639, 1278, 10**8):
    k = sum(c <= B for _, c in cost); ko = sum(c <= B for c in out)
    P(f'  enumerasi dengan anggaran {B:>11,} uji/ronde: pulih {k}/78 (outdoor {ko}/15)')
# laju per utas
fr = [r for r in r33 if r['secs'] > 0 and r['tried'] >= 10**6]
rate33 = sum(r['tried'] for r in fr) / sum(r['secs'] for r in fr)
o51 = []
for i in range(4):
    for ln in open(f'{ROOT}/hasil/r51_r52/r51_{i}.out'):
        p = ln.split('\t')
        if len(p) >= 8 and p[0] != 'sess':
            o51.append((int(p[4]), float(p[5])))
rate51 = sum(t for t, _ in o51) / sum(s for _, s in o51)
P(f'\nlaju enumerate.c per utas: R33 (78 ronde paralel OpenMP, ronde >=1e6 uji) {rate33:,.0f} uji/s; '
  f'R51 (4 proses budget=0) {rate51:,.0f} uji/s')
P(f'ruang penuh satu utas: {SPACE/rate33/3600:.1f} jam (laju R33) / {SPACE/rate51/3600:.1f} jam (laju R51); '
  f'median ronde (2^{lg(st.median(out+ind)):.1f}) {st.median(out+ind)/rate33:.0f} s / {st.median(out+ind)/rate51:.0f} s')
P(f'R51 terverifikasi empiris: {len(o51)} ronde, {sum(t for t,_ in o51):,} uji, {sum(s for _,s in o51):.0f} s')

# Bob mean/bin-32
P('\nBob mean/bin-32 hidup (host Bob saat replay):')
rows = []
for d in sorted(glob.glob(f'{ROOT}/hasil/bagian4/harvest_mean32x/*_1*')):
    s = d.split('/')[-1]
    if 'EVE' in s: continue
    for r in csv.DictReader(open(f'{d}/bob_decapsulation_results.csv')):
        un = r['reason'] == 'BLOCK_UNAVAILABLE'
        rows.append(dict(S=s, out=s.startswith(('AULIA', 'MITA')), un=un, ok=OK(r['reason']),
                         tests=0 if un else 1 + int(r['recovery_attempts']), ms=float(r['wall_ms_decap_total'] or 0)))
for name, g in (('outdoor', [r for r in rows if r['out']]), ('indoor', [r for r in rows if not r['out']])):
    t = [r['tests'] for r in g if not r['un']]
    P(f'  {name:<8} R={len(g)} RB={len(t)} pulih={sum(r["ok"] for r in g)}  uji/ronde rerata {st.mean(t):.1f} maks {max(t)}  '
      f'total {sum(t)}  ms/ronde rerata {st.mean([r["ms"] for r in g if not r["un"]]):.1f}')
