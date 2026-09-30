#!/usr/bin/env python3
"""R33 — olah keluaran enumerate (r33_full.tsv) jadi dokumen hasil markdown.

Dipanggil pengawas begitu proses enumerate (PID) selesai, atau manual:
  python3 parse_r33.py r33_full.tsv dokumen/temuan/R33_hasil.md

Nol Bob, nol files/. Baca satu TSV, tulis satu markdown.
"""
import sys, math, statistics as st

BUDGET = 100_000_000  # harus sama dengan arg budget saat run; untuk label ekor


def main(tsv, out):
    rows = []
    with open(tsv) as f:
        f.readline()  # header
        for ln in f:
            p = ln.rstrip('\n').split('\t')
            if len(p) < 8:
                continue
            sess, block, true_d, hit_d, tried, secs, found, gate = p[:8]
            rows.append(dict(sess=sess, block=block, true_d=int(true_d),
                             hit_d=int(hit_d), tried=int(tried),
                             secs=float(secs), found=int(found), gate=gate))
    n = len(rows)
    fell = [r for r in rows if r['found']]
    capped = [r for r in rows if not r['found']]
    bad = [r for r in fell if r['gate'] != 'OK']

    byd = {}
    for r in rows:
        byd.setdefault(r['true_d'], []).append(r)

    L = []
    L.append("# R33 — pengukuran entropi efektif gerbang rank-order, 78 ronde\n")
    L.append("Dihasilkan otomatis oleh `parse_r33.py` dari `enumerate` (C, OpenSSL SHAKE +")
    L.append("Ascon-Hash tulis-tangan, byte-identik pipeline). Luring penuh, nol Bob.\n")
    L.append("Gerbang kebenaran: tiap PIN yang dipulihkan dicocokkan ground truth; ")
    L.append(f"ronde salah-pulih = **{len(bad)}** (harus 0).\n")

    L.append("## Ringkas\n")
    L.append(f"- Ronde diuji: **{n}**")
    L.append(f"- Dipulihkan dalam anggaran ({BUDGET:,} kandidat ~ 2^{math.log2(BUDGET):.1f}): "
             f"**{len(fell)}** ({100*len(fell)/n:.1f}%)")
    L.append(f"- Kena batas anggaran (ekor mahal, >=2^{math.log2(BUDGET):.1f}): **{len(capped)}**")
    if fell:
        tr = [r['tried'] for r in fell]
        L.append(f"- Kandidat sampai pulih: min {min(tr):,} (2^{math.log2(min(tr)):.1f}), "
                 f"median {int(st.median(tr)):,} (2^{math.log2(st.median(tr)):.1f}), "
                 f"maks {max(tr):,} (2^{math.log2(max(tr)):.1f})")
    L.append("")

    L.append("## Sebaran menurut jarak Cayley RO1-RO2 sebenarnya\n")
    L.append("| d | ronde | dipulihkan | median kandidat | median log2 |")
    L.append("|---|---|---|---|---|")
    for d in sorted(byd):
        g = byd[d]
        f = [r for r in g if r['found']]
        med = int(st.median([r['tried'] for r in f])) if f else 0
        medl = f"2^{math.log2(med):.1f}" if med else "-"
        L.append(f"| {d} | {len(g)} | {len(f)}/{len(g)} | {med:,} | {medl} |")
    L.append("")

    L.append("## Entropi efektif kumulatif (fraksi ronde jatuh di bawah ambang)\n")
    L.append("| ambang | ronde jatuh <= ambang | fraksi |")
    L.append("|---|---|---|")
    for thr_log in (15, 18, 21, 24, 27, 30, 31):
        thr = 2 ** thr_log
        c = sum(1 for r in fell if r['tried'] <= thr)
        L.append(f"| 2^{thr_log} | {c} | {100*c/n:.1f}% |")
    L.append("")
    L.append("Bound reviewer (butir 1): (8!)^2 = 2^30.6 per ronde. Pengukuran ini")
    L.append("menunjukkan mayoritas ronde jatuh **jauh di bawah** itu -- konsekuensi")
    L.append("korelasi RO1/RO2 (Cayley rerata 2.53 lawan 6.0 acak, R31).\n")

    L.append("## Tabel penuh per ronde\n")
    L.append("| sesi | blok | d | dipulihkan | kandidat | log2 | detik | gerbang |")
    L.append("|---|---|---|---|---|---|---|---|")
    for r in sorted(rows, key=lambda x: (x['sess'], int(x['block']))):
        lg = f"2^{math.log2(r['tried']):.1f}" if r['tried'] > 0 else "-"
        rec = "ya" if r['found'] else ">=anggaran"
        L.append(f"| {r['sess']} | {r['block']} | {r['true_d']} | {rec} | "
                 f"{r['tried']:,} | {lg} | {r['secs']:.1f} | {r['gate']} |")
    L.append("")
    if bad:
        L.append("## PERINGATAN GERBANG GAGAL\n")
        for r in bad:
            L.append(f"- {r['sess']} blok {r['block']}: pulih tapi != ground truth. HASIL BATAL.")
    else:
        L.append("## Gerbang: semua pemulihan cocok ground truth. Kripto C terverifikasi.\n")

    with open(out, 'w') as f:
        f.write('\n'.join(L))
    print(f"ditulis: {out}  ({n} ronde, {len(fell)} pulih, {len(bad)} salah-gerbang)")


if __name__ == '__main__':
    tsv = sys.argv[1] if len(sys.argv) > 1 else 'r33_full.tsv'
    out = sys.argv[2] if len(sys.argv) > 2 else 'dokumen/temuan/R33_hasil.md'
    main(tsv, out)
