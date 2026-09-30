#!/usr/bin/env python3
"""R51 - indeks kandidat tuntas untuk seluruh 78 ronde R33.

Urutan pencarian `enumerate.c` deterministik:
  for r = 0..7:                       # bobot Cayley displacement
    for ai = 0..40319:                # PERMS, leksikografik
      for gi in GDISP[grup r]:        # leksikografik di dalam grup
        kandidat = (a=PERMS[ai], b=a o GDISP[gi]); tried++

Maka indeks tempat pasangan benar ditemukan bisa dihitung tanpa kripto.
Validasi: reproduksi `tried` dari 57 ronde yang R33 sudah pulihkan.
"""
import itertools, sys, os, re
from math import log2

M = 8
PERMS = list(itertools.permutations(range(M)))          # leksikografik
RANK  = {p: i for i, p in enumerate(PERMS)}
NPERM = len(PERMS)

def cayley_weight(e):
    seen = [0]*M; cyc = 0
    for i in range(M):
        if not seen[i]:
            cyc += 1; j = i
            while not seen[j]: seen[j] = 1; j = e[j]
    return M - cyc

# GDISP: permutasi dikelompokkan per bobot, urutan leksikografik dipertahankan
GCNT = [0]*8
_by_w = [[] for _ in range(8)]
for p in PERMS:
    w = cayley_weight(p); _by_w[w].append(p); GCNT[w] += 1
GPOS = {}                                  # permutasi -> (bobot, posisi dalam grup)
for w in range(8):
    for pos, p in enumerate(_by_w[w]): GPOS[p] = (w, pos)
GROUP_OFF = [0]*9
for w in range(8): GROUP_OFF[w+1] = GROUP_OFF[w] + GCNT[w]

TOTAL = NPERM * NPERM                      # (8!)^2

def inv(p):
    q = [0]*M
    for i, v in enumerate(p): q[v] = i
    return tuple(q)

def compose(a, e):                          # b[i] = a[e[i]]
    return tuple(a[e[i]] for i in range(M))

def candidate_index(a, b):
    """1-based indeks 'tried' saat (a,b) diuji."""
    e = compose(inv(a), b)                  # b = a o e  =>  e = a^-1 o b
    r, pos = GPOS[e]
    before = sum(NPERM * GCNT[k] for k in range(r))
    return before + RANK[a] * GCNT[r] + pos + 1, r

def parse_perm(s):
    return tuple(int(x) for x in s.strip().split(","))

# ---------- muat target ----------
tgt = {}
import analysis_root as _AR  # frozen: targets_r33.tsv in the working directory
with open(os.path.join(_AR.ROOT, "hasil", "r33", "targets_r33.tsv")) as f:
    n = int(f.readline().strip())
    for line in f:
        p = line.rstrip("\n").split("\t")
        if len(p) < 7: continue
        sess, block, true_d = p[0], p[1], int(p[2])
        a, b = parse_perm(p[5]), parse_perm(p[6])
        tgt[(sess, block)] = (true_d, a, b)
print(f"target dimuat: {len(tgt)} (header menyebut {n})")

# ---------- muat hasil R33 terukur ----------
meas = {}
md = os.path.join(_AR.ROOT, "dokumen", "temuan", "R33_hasil.md")  # frozen: ../../dokumen/temuan/R33_hasil.md
for line in open(md):
    m = re.match(r"\|\s*([A-Z_0-9]+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\S+)\s*\|\s*([\d,]+)\s*\|", line)
    if m:
        sess, block, d, ok, tried = m.groups()
        meas[(sess, block)] = (ok, int(tried.replace(",", "")))
print(f"hasil R33 terbaca: {len(meas)} ronde")

# ---------- validasi + hitung ----------
ok_match = mismatch = 0
capped_rows = []
all_rows = []
for key, (true_d, a, b) in sorted(tgt.items()):
    idx, r = candidate_index(a, b)
    all_rows.append((key, true_d, r, idx))
    if key in meas:
        state, tried = meas[key]
        if state == "ya":
            if tried == idx: ok_match += 1
            else:
                mismatch += 1
                if mismatch <= 5:
                    print(f"  BEDA {key}: terukur {tried:,} vs hitung {idx:,} (d={true_d}, r={r})")
        else:
            capped_rows.append((key, true_d, r, idx, tried))

print(f"\nVALIDASI ronde terpulih: cocok {ok_match}, beda {mismatch}")
print(f"Ronde kena anggaran: {len(capped_rows)}")
print(f"Ruang penuh (8!)^2 = {TOTAL:,} = 2^{log2(TOTAL):.2f}")
if capped_rows:
    print("\n| sesi | blok | d | indeks tuntas | log2 |")
    print("|---|---|---|---|---|")
    for (s, blk), d, r, idx, _ in sorted(capped_rows, key=lambda x: x[3]):
        print(f"| {s} | {blk} | {d} | {idx:,} | 2^{log2(idx):.1f} |")
    mx = max(x[3] for x in capped_rows)
    print(f"\nindeks maksimum di antara 21: {mx:,} = 2^{log2(mx):.2f}  "
          f"({100*mx/TOTAL:.1f}% ruang)")
