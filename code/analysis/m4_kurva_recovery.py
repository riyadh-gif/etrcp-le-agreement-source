#!/usr/bin/env python3
"""M4 — kurva recovery lawan jarak rank, dan M6 — jarak diterima lawan ditolak.

READ-ONLY. Tidak ada berkas yang dibuka untuk ditulis.

RO Alice  : alice_groundtruth_PINs.csv, sudah diverifikasi gerbang M4 tahap 1
            (analisis/m4_gerbang_ro.py, 514/514 persis)
RO Bob    : direkomputasi lewat jalur analisis/m4_gerbang_bob.py, sudah
            diverifikasi gerbang tahap 2 (514/514 fungsional)

Tidak ada rantai baru di sini; hanya jarak dan tabulasi.
"""
import csv, itertools, sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m4_gerbang_bob as B          # noqa: E402

HARVEST = B.HARVEST
REGIME = {'aulia': 'Sc. A (tak terpotong, ruang habis di 212)',
          'mita':  'Sc. B + indoor (terpotong: 100 dari 212 = 47%)'}


# --------------------------------------------------------------------- metrics
def cayley(p, q):
    """Transposisi SEMBARANG minimum dari p ke q = n - cacah siklus.

    Ini yang dilakukan apply_swap (ETRCP_LE_Bob.py:298-307): ia menukar posisi
    dua NILAI sembarang, bukan dua posisi bersebelahan.
    """
    n = len(p)
    pos = {v: i for i, v in enumerate(q)}
    perm = [pos[v] for v in p]
    seen = [False] * n
    cycles = 0
    for i in range(n):
        if not seen[i]:
            cycles += 1
            j = i
            while not seen[j]:
                seen[j] = True
                j = perm[j]
    return n - cycles


def kendall(p, q):
    """Transposisi BERSEBELAHAN minimum = cacah inversi. Dilaporkan sebagai
    pembanding, bukan sebagai metrik utama."""
    pos = {v: i for i, v in enumerate(q)}
    a = [pos[v] for v in p]
    n = len(a)
    return sum(1 for i in range(n) for j in range(i + 1, n) if a[i] > a[j])


# ------------------------------------------------------------------------- data
def alice_ro(scen):
    return [([int(x) for x in r['RO1'].split(',')],
             [int(x) for x in r['RO2'].split(',')])
            for r in csv.DictReader(open(HARVEST / scen / 'alice_groundtruth_PINs.csv'))]


def kind_of(reason):
    if reason == 'HASH_VERIFIED':
        return 'direct'
    if reason.startswith('CORRECTED_DEPTH_1'):
        return 'depth1'
    if reason.startswith('CORRECTED_DEPTH_2'):
        return 'depth2'
    if reason.startswith('EXHAUSTED'):
        return 'exhausted'
    if reason == 'BLOCK_UNAVAILABLE':
        return 'unavail'
    raise ValueError(reason)


def build():
    rows = []
    for label, scen, prof in B.SESSIONS:
        p = B.PROFILES[prof]
        signal = B.load_signal(scen, 'bob')
        states = B.load_states(scen, 'bob')
        payload = B.load_payload(scen)
        decap = B.load_decap(scen)
        aro = alice_ro(scen)
        assert len(payload) == len(decap) == len(aro), scen
        for k, (pay, dec) in enumerate(zip(payload, decap)):
            kind = kind_of(dec['reason'])
            rec = dict(S=label, scen=scen, prof=prof, block=int(dec['block_idx']),
                       kind=kind, reason=dec['reason'],
                       spin=pay['masked_PIN_binary'], hsh=pay['hash_ascon'])
            idxs = [int(x) for x in pay['valid_block_indices'].split(',')]
            acc_a, acc_t, skip = [], [], False
            for b in idxs:
                if b not in states or states[b] == 'DROP':
                    skip = True
                    break
                blk = signal[b*B.BLOCK_SIZE: min((b+1)*B.BLOCK_SIZE, len(signal))]
                if len(blk) == 0 or np.any(np.isnan(blk)):
                    skip = True
                    break
                a, t = B.extract_hybrid_features(
                    B.noise_perturbation(blk, b), p['NUM_BINS'])
                if len(a) == 0:
                    skip = True
                    break
                acc_a.extend(a.tolist())
                acc_t.extend(t.tolist())
            if skip or not acc_a:
                rec.update(usable=False)
                rows.append(rec)
                continue
            r1, r2, aq, tq = B.generate_dual_ro(np.array(acc_a), np.array(acc_t), p)
            g1, g2 = aro[k]
            c1, c2 = cayley(list(r1), g1), cayley(list(r2), g2)
            rec.update(usable=True, c1=c1, c2=c2, c=c1+c2,
                       k1=kendall(list(r1), g1), k2=kendall(list(r2), g2),
                       ro1=r1, ro2=r2, aq=aq, tq=tq)
            rec['k'] = rec['k1'] + rec['k2']
            rows.append(rec)
    return rows


def selfcheck(rows):
    c = Counter(r['kind'] for r in rows)
    want = dict(direct=52, depth1=62, depth2=22, exhausted=320, unavail=58)
    bad = [f'{k}: {c[k]} != {v}' for k, v in want.items() if c[k] != v]
    if len(rows) != 514:
        bad.append(f'total ronde {len(rows)} != 514')
    for r in rows:
        if r['usable'] != (r['kind'] != 'unavail'):
            bad.append(f"{r['S']} blok {r['block']}: usable tidak sejalan dengan reason")
    if bad:
        print('SELFCHECK GAGAL:')
        for b in bad:
            print('  ' + b)
        sys.exit(1)
    print('SELFCHECK LOLOS — 514 ronde; 52 / 62 / 22 / 320 / 58 sesuai gerbang '
          'tahap 2 dan E32.\n')


# ----------------------------------------------------------------------- tables
KINDS = ['direct', 'depth1', 'depth2', 'exhausted']
HEAD = f"{'jarak':>6}{'direct':>9}{'depth-1':>9}{'depth-2':>9}{'EXH':>7}{'n':>7}{'pulih':>9}"


def curve(rows, judul):
    print(f'\n--- {judul} ---')
    use = [r for r in rows if r['usable']]
    if not use:
        print('  (nol ronde)')
        return
    print(HEAD)
    for d in sorted({r['c'] for r in use}):
        sel = [r for r in use if r['c'] == d]
        cnt = Counter(r['kind'] for r in sel)
        ok = cnt['direct'] + cnt['depth1'] + cnt['depth2']
        print(f"{d:>6}{cnt['direct']:>9}{cnt['depth1']:>9}{cnt['depth2']:>9}"
              f"{cnt['exhausted']:>7}{len(sel):>7}{ok/len(sel)*100:>8.1f}%")
    cnt = Counter(r['kind'] for r in use)
    ok = cnt['direct'] + cnt['depth1'] + cnt['depth2']
    print(f"{'total':>6}{cnt['direct']:>9}{cnt['depth1']:>9}{cnt['depth2']:>9}"
          f"{cnt['exhausted']:>7}{len(use):>7}{ok/len(use)*100:>8.1f}%")


def metric_compare(rows):
    print('\n\n' + '=' * 78)
    print('1. Kenapa Cayley, bukan Kendall — diukur, bukan diargumentasikan')
    print('=' * 78)
    use = [r for r in rows if r['usable']]
    for nama, key in (('Cayley (transposisi sembarang)', 'c'),
                      ('Kendall (transposisi bersebelahan)', 'k')):
        mixed = []
        for d in sorted({r[key] for r in use}):
            sel = [r for r in use if r[key] == d]
            ok = sum(1 for r in sel if r['kind'] != 'exhausted')
            if 0 < ok < len(sel):
                mixed.append(d)
        print(f'\n  {nama}')
        print(f'    nilai jarak yang MENCAMPUR berhasil dan gagal: '
              f'{len(mixed)} -> {mixed}')
    print('\n  apply_swap (ETRCP_LE_Bob.py:298-307) menukar posisi dua NILAI')
    print('  sembarang. Cayley mengukur itu; Kendall mengukur hal lain.')
    print('  Bukti pilihan metrik adalah baris di atas, bukan kalimat ini.')

    print('\n  Kendall atas data yang sama, untuk pembanding:')
    print(f"{'Kendall':>8}{'direct':>9}{'depth-1':>9}{'depth-2':>9}{'EXH':>7}")
    for d in sorted({r['k'] for r in use})[:14]:
        sel = [r for r in use if r['k'] == d]
        cnt = Counter(r['kind'] for r in sel)
        print(f"{d:>8}{cnt['direct']:>9}{cnt['depth1']:>9}{cnt['depth2']:>9}"
              f"{cnt['exhausted']:>7}")


def d2_breakdown(rows):
    print('\n\n' + '=' * 78)
    print('3. Baris jarak 2 — satu-satunya yang bercampur, dan ia terjelaskan')
    print('=' * 78)
    sel = [r for r in rows if r['usable'] and r['c'] == 2]
    tab = Counter()
    for r in sel:
        shape = 'silang (1,1)' if (r['c1'] == 1 and r['c2'] == 1) \
            else f"satu-RO ({r['c1']},{r['c2']})"
        tab[(r['prof'], shape, r['kind'])] += 1
    print(f"\n{'profil':>7}{'bentuk':>16}{'hasil':>12}{'n':>5}")
    for k in sorted(tab):
        print(f'{k[0]:>7}{k[1]:>16}{k[2]:>12}{tab[k]:>5}')
    print('\n  Aritmetika ruang kandidat (E34_tmax.md §2), M = 8:')
    print('    attempt   1..56   depth-1')
    print('    attempt  57..156  depth-2 silang')
    print('    attempt 157..184  depth-2 satu-RO1')
    print('    attempt 185..212  depth-2 satu-RO2')
    print('  T_max = 100 (mita) berhenti di tengah loop silang, jadi kedua loop')
    print('  satu-RO tidak pernah terjangkau dan hanya 44 dari 100 kombinasi')
    print('  silang sempat dicoba. Itu, bukan kanal, yang menjelaskan kolom EXH.')


def counterfactual(rows):
    print('\n\n' + '=' * 78)
    print('4. KONTRAFAKTUAL — BUKAN HASIL PENGUKURAN KAMPANYE, JANGAN DIKUTIP')
    print('   SEBAGAI ANGKA NASKAH. Bahan future work saja.')
    print('=' * 78)
    sel = [r for r in rows if r['usable'] and r['c'] == 2
           and r['kind'] == 'exhausted' and r['prof'] == 'mita']
    print(f'\n  Menjalankan ulang safety_net dengan max_attempts = 212 alih-alih 100')
    print(f'  pada {len(sel)} ronde mita berjarak 2 yang gagal.\n')
    pulih = Counter()
    for r in sel:
        found, attempts, reason = B.safety_net(r['ro1'], r['ro2'], r['aq'], r['tq'],
                                               r['spin'], r['hsh'], 212)
        shape = 'silang' if (r['c1'] == 1 and r['c2'] == 1) else 'satu-RO'
        pulih[(shape, 'pulih' if found else 'tetap gagal')] += 1
    for k in sorted(pulih):
        print(f'    {k[0]:<9} {k[1]:<12} {pulih[k]:>3}')
    n_pulih = sum(v for k, v in pulih.items() if k[1] == 'pulih')
    print(f'\n  Pulih: {n_pulih} dari {len(sel)}.')
    print(f'  Yield hipotetis: (136 + {n_pulih}) / 456 = '
          f'{(136+n_pulih)/456*100:.1f}% lawan {136/456*100:.1f}% terukur.')
    print('\n  SEKALI LAGI: angka di atas kontrafaktual. Yang boleh masuk naskah')
    print('  adalah pernyataan mekanistiknya, dan itu berdiri tanpa bagian ini.')


def m6(rows):
    print('\n\n' + '=' * 78)
    print('5. M6 — sebaran jarak ronde DITERIMA lawan DITOLAK')
    print('=' * 78)
    use = [r for r in rows if r['usable']]
    adm = [r['c'] for r in use if r['kind'] != 'exhausted']
    rej = [r['c'] for r in use if r['kind'] == 'exhausted']

    def q(v, p):
        s = sorted(v)
        import math
        k = (len(s) - 1) * p
        f, c = math.floor(k), math.ceil(k)
        return s[f] if f == c else s[f]*(c-k) + s[c]*(k-f)
    print(f'\n  diterima  n={len(adm):>3}  min {min(adm)}  Q1 {q(adm,.25):.1f}  '
          f'median {q(adm,.5):.1f}  Q3 {q(adm,.75):.1f}  max {max(adm)}')
    print(f'  ditolak   n={len(rej):>3}  min {min(rej)}  Q1 {q(rej,.25):.1f}  '
          f'median {q(rej,.5):.1f}  Q3 {q(rej,.75):.1f}  max {max(rej)}')

    print(f'\n{"jarak":>6}{"diterima":>10}{"ditolak":>10}')
    for d in sorted(set(adm) | set(rej)):
        print(f'{d:>6}{adm.count(d):>10}{rej.count(d):>10}')

    ov = sorted(set(adm) & set(rej))
    print(f'\n  Tumpang tindih: {ov}  ->  {sum(rej.count(d) for d in ov)} ronde '
          f'ditolak berdiri di jarak yang ronde diterima tempati.')

    # AUC Mann-Whitney: P(jarak ditolak > jarak diterima)
    gt = sum(1 for a in adm for r in rej if r > a)
    eq = sum(1 for a in adm for r in rej if r == a)
    auc = (gt + 0.5 * eq) / (len(adm) * len(rej))
    print(f'  AUC (Mann-Whitney) = {auc:.4f}')
    print('  Pemisahannya nyaris sempurna karena KONSTRUKSI — pencarian hanya')
    print('  menerapkan sampai dua transposisi — bukan karena kanal.')

    sel = [r for r in use if r['c'] == 2 and r['kind'] == 'exhausted']
    tab = Counter()
    for r in sel:
        if r['prof'] == 'mita' and r['c1'] == 1 and r['c2'] == 1:
            tab['anggaran terpotong (mita, silang)'] += 1
        elif r['prof'] == 'mita':
            tab['urutan loop (mita, satu-RO tak terjangkau)'] += 1
        else:
            tab['di luar top-8 (aulia)'] += 1
    print(f'\n  Sebab {len(sel)} ronde "seharusnya bisa" itu:')
    for k, v in sorted(tab.items(), key=lambda x: -x[1]):
        print(f'    {v:>3}  {k}')
    print('\n  Yield 136/514 = 26,5% atas ronde ditawarkan, atau 136/456 = 29,8%')
    print('  atas ronde yang dapat dipakai, karenanya punya penjelasan yang')
    print('  BUKAN "kanal buruk".')



def hamming_vs_rank(rows):
    """Bukti bahwa argumen Hamming di naskah sirkular: jarak Hamming PIN tidak
    bergerak sedikit pun terhadap jarak rank."""
    import statistics as st
    print('\n\n' + '=' * 78)
    print('6. Kenapa argumen Hamming di naskah sirkular — diukur, bukan diklaim')
    print('=' * 78)
    buck = {}
    for label, scen, prof in B.SESSIONS:
        gt = list(csv.DictReader(open(HARVEST / scen / 'alice_groundtruth_PINs.csv')))
        dec = B.load_decap(scen)
        sel = [r for r in rows if r['scen'] == scen]
        for k, (g, d, r) in enumerate(zip(gt, dec, sel)):
            if r['kind'] != 'exhausted' or not r['usable']:
                continue
            raw = d['bob_raw_PIN_binary'].strip()
            true = g['original_PIN_binary'].strip()
            if len(raw) != 256 or len(true) != 256:
                continue
            buck.setdefault(r['c'], []).append(
                sum(1 for a, b in zip(raw, true) if a != b))
    print(f"\n{'Cayley':>7}{'n':>6}{'rerata':>9}{'median':>9}{'min':>6}{'max':>6}")
    for d in sorted(buck):
        v = buck[d]
        print(f'{d:>7}{len(v):>6}{sum(v)/len(v):>9.1f}{st.median(v):>9.1f}'
              f'{min(v):>6}{max(v):>6}')
    allv = [x for v in buck.values() for x in v]
    print(f'\n  seluruh ronde ditolak: n={len(allv)} rerata {sum(allv)/len(allv):.1f} '
          f'median {st.median(allv):.1f} rentang {min(allv)}-{max(allv)} '
          f'sd {st.pstdev(allv):.1f}')
    print('  (naskah section6_results.tex:166-168 menulis mean 127,5 median 128')
    print('   rentang 103-149, dan sd rujukan 8 — angkanya benar dan direproduksi)')
    print('\n  Jarak Hamming DATAR dari Cayley 2 sampai 13. Ronde yang hanya satu')
    print('  transposisi dari terpulihkan punya profil Hamming yang sama dengan')
    print('  ronde 13 transposisi jauhnya. Jadi 127,5 mengukur sifat avalanche')
    print('  SHAKE-256/Ascon, BUKAN kedekatan kanal. "No rejected round lands')
    print('  within 32 bits" dijamin konstruksi, apa pun keadaan kanalnya.')

if __name__ == '__main__':
    rows = build()
    selfcheck(rows)
    metric_compare(rows)

    print('\n\n' + '=' * 78)
    print('2. Kurva pemulihan lawan jarak Cayley')
    print('=' * 78)
    print('\nBATAS DI SETIAP TABEL: ronde EXHAUSTED berarti "gagal PADA ANGGARAN')
    print('INI", bukan "gagal". Untuk jarak >= 3 kedua bacaan sama (konstruksi')
    print('hanya sampai dua transposisi). Untuk jarak = 2 keduanya TIDAK sama.')
    curve([r for r in rows if r['prof'] == 'aulia'],
          f"Sc. A — {REGIME['aulia']}")
    curve([r for r in rows if r['prof'] == 'mita'],
          f"Sc. B + indoor — {REGIME['mita']}")
    print('\n  Sc. A hanya punya 28 ronde yang dapat dipakai; rezim itu tidak')
    print('  bisa menopang kurva sendirian. Gabungan di bawah mencampur dua')
    print('  anggaran berbeda dan menyembunyikan perbedaan itu.')
    curve(rows, 'GABUNGAN (dua anggaran dicampur — baca dengan peringatan di atas)')

    d2_breakdown(rows)
    counterfactual(rows)
    m6(rows)
    hamming_vs_rank(rows)
