#!/usr/bin/env python3
"""Gambar VII-1 (F-A): pemulihan Bob lawan jarak Cayley kuantisasi RO1+RO2, lintas varian.

Sumber (semua dibaca, tidak ada angka ditulis tangan):
  hasil/e36/keluaran_varian.txt            8 varian replika, baris '== <varian> outdoor|indoor' pertama (sesi sah)
  hasil/ablasi_dither_layer1/keluaran_skrip.txt  baris 'ON'/'OFF' gabungan sebelas sesi
  hasil/e37/keluaran.txt                   '[sah] acuan 32/8' (mean/bin-32, replika)
  hasil/bagian4/harvest_mean32x/<7 sesi outdoor>  mean/bin-32 HIDUP, tanpa ronde BLOCK_UNAVAILABLE
Keluaran: hasil/jalurC/kurva_tangga_varian.csv, fig_VII1_kurva_tangga.{pdf,png}
"""
import csv, glob, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT = _AR.ROOT
sys.path.insert(0, HERE); sys.path.insert(0, ROOT)
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt

RX = re.compile(r"d<=1\s+(\d+)\s+\(rec\s+(\d+)\)\s+d=2\s+(\d+)\s+\(rec\s+(\d+)\)\s+d>=3\s+(\d+)\s+\(rec\s+(\d+)\)")
rows = []

def add(name, m):
    n1, r1, n2, r2, n3, r3 = map(int, m.groups())
    rows.append(dict(varian=name, n_le1=n1, rec_le1=r1, n_eq2=n2, rec_eq2=r2, n_ge3=n3, rec_ge3=r3))

# E36: delapan varian, gabungkan outdoor+indoor sesi sah (dua baris '==' pertama per varian)
seen = {}
for line in open(os.path.join(ROOT, 'hasil/e36/keluaran_varian.txt')):
    if not line.startswith('== ') or ' all ' in line: continue
    name = line.split()[1]; camp = line.split()[2]
    if seen.get(name, 0) >= 2: continue          # baris ke-3/4 = Eve
    seen[name] = seen.get(name, 0) + 1
    m = RX.search(line); add(f"E36 {name} {camp}", m)
# ablasi OFF (ON = hidup_137, sudah ada)
for line in open(os.path.join(ROOT, 'hasil/ablasi_dither_layer1/keluaran_skrip.txt')):
    m = re.search(r"^\s+OFF\s+d<=1:\s+(\d+)/(\d+).*d=2:\s+(\d+)/(\d+).*d>=3:\s+(\d+)/(\d+)", line)
    if m:
        r1, n1, r2, n2, r3, n3 = map(int, m.groups())
        rows.append(dict(varian='ablasi OFF (11 sesi)', n_le1=n1, rec_le1=r1, n_eq2=n2, rec_eq2=r2, n_ge3=n3, rec_ge3=r3))
# E37 acuan (replika mean/bin-32)
for line in open(os.path.join(ROOT, 'hasil/e37/keluaran.txt')):
    if line.startswith('[sah] acuan 32/8'): add('E37 mean/bin-32 replika outdoor', RX.search(line))
# Bagian 4 hidup
import bagian4_ukur as U
live = [x for d in sorted(glob.glob(os.path.join(ROOT, 'hasil/bagian4/harvest_mean32x/*')))
        if os.path.basename(d).split('_')[0] in ('AULIA', 'MITA') and 'EVE' not in d for x in U.ukur(d)]
live = [x for x in live if x['reason'] != 'BLOCK_UNAVAILABLE']
b = lambda f: [x for x in live if f(x['dq'])]
rows.append(dict(varian='Bagian 4 mean/bin-32 HIDUP outdoor',
                 n_le1=len(b(lambda d: d <= 1)), rec_le1=sum(x['ok'] for x in b(lambda d: d <= 1)),
                 n_eq2=len(b(lambda d: d == 2)), rec_eq2=sum(x['ok'] for x in b(lambda d: d == 2)),
                 n_ge3=len(b(lambda d: d >= 3)), rec_ge3=sum(x['ok'] for x in b(lambda d: d >= 3))))

# gabungkan outdoor+indoor per varian E36 untuk kurva (kampanye tetap tersimpan di CSV)
agg = {}
for r in rows:
    key = re.sub(r" (outdoor|indoor)$", "", r['varian'])
    a = agg.setdefault(key, dict(varian=key, n_le1=0, rec_le1=0, n_eq2=0, rec_eq2=0, n_ge3=0, rec_ge3=0))
    for k in a:
        if k != 'varian': a[k] += r[k]
out = os.path.join(ROOT, 'hasil/jalurC'); os.makedirs(out, exist_ok=True)
with open(os.path.join(out, 'kurva_tangga_varian.csv'), 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    w.writerows(agg.values())

LABEL = {'E36 hidup_137': 'live (137)', 'E36 skalar_x10': 'scalar x10', 'E36 seed_kprev': 'seed $k_{i-1}$',
         'E36 seed_9001': 'seed 9001', 'E36 aditif_0.5_137': 'additive 0.5 dB', 'E36 aditif_1.0_137': 'additive 1.0 dB',
         'E36 normalisasi_blok': 'block-normalised', 'E36 fitur_mean_x10': 'mean feature, live bins',
         'ablasi OFF (11 sesi)': 'multiplier off', 'E37 mean/bin-32 replika': 'mean/bin-32 replica',
         'Bagian 4 mean/bin-32 HIDUP': 'mean/bin-32 live'}
fig, ax = plt.subplots(figsize=(3.5, 2.7))
vals = list(agg.values()); xs = list(range(len(vals)))
frac = lambda a, k: a['rec_' + k] / a['n_' + k] if a['n_' + k] else float('nan')
ax.plot(xs, [frac(a, 'le1') for a in vals], 'o', ms=4, color='tab:blue', label=r'$d\leq1$')
ax.plot(xs, [frac(a, 'eq2') for a in vals], 's', ms=4, color='tab:orange', label=r'$d=2$')
ax.plot(xs, [frac(a, 'ge3') for a in vals], '^', ms=4, color='tab:gray', label=r'$d\geq3$')
for x, a in zip(xs, vals):
    ax.annotate(f"{a['rec_eq2']}/{a['n_eq2']}", (x, frac(a, 'eq2')), textcoords='offset points', xytext=(0, 5),
                ha='center', fontsize=4.5, color='tab:orange')
ax.set_xticks(xs); ax.set_xticklabels([LABEL.get(a['varian'], a['varian']) for a in vals], rotation=60, ha='right', fontsize=5.5)
ax.set_ylabel('recovered fraction', fontsize=7); ax.tick_params(axis='y', labelsize=6)
ax.set_ylim(-0.05, 1.12); ax.grid(axis='y', alpha=0.3, lw=0.5)
ax.legend(fontsize=6, loc='center right', frameon=False, ncol=1, bbox_to_anchor=(1.0, 0.55))
fig.tight_layout()
for ext in ('pdf', 'png'):
    fig.savefig(os.path.join(out, f'fig_VII1_kurva_tangga.{ext}'), dpi=300)
for a in agg.values():
    print(f"{a['varian']:<42} d<=1 {a['rec_le1']}/{a['n_le1']}  d=2 {a['rec_eq2']}/{a['n_eq2']}  d>=3 {a['rec_ge3']}/{a['n_ge3']}")
