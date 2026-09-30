#!/usr/bin/env python3
"""E39: uji penyerang-tanpa-kanal pada REIMPLEMENTASI SPESIFIKASI [19] (sorted-indices matching).

BATAS BAHASA (wajib dipertahankan di seluruh keluaran): yang diuji adalah reimplementasi kami
atas spesifikasi yang dipublikasikan di [19], dijalankan pada trace kami. Bukan sistem penulis
aslinya. Tidak ada kalimat "SIM-SKG bocor" yang boleh lahir dari berkas ini.

Read-only terhadap ../No2/ dan files/. Menulis hanya hasil/e39/.

Replika offline dari tiga tahap sisi Alice dan Bob, disalin dari kode hidup:
  ../No2/1.noisePartubationclient.py:17-47   perturb_eq2  (P = (S - mean(S)) @ Pi, Pi per-blok 512)
  ../No2/2.SortingSegmentation.py:49-66      argsort, segmentasi L=5, RO acak, E_hat_A
  ../No2/bob_scripts/3.MatchingAndCorrectionBob.py:66-163  matching Manhattan + koreksi otonom

Yang diukur per sesi:
  benar/M      cacah posisi RO yang tiap peran pulihkan benar
  MAD          rerata |RO'[i] - RO[i]|, acuan kebetulan analitis (M^2-1)/(3M) menurut [19] Teorema 1
  KDR bit      encoding identik kode hidup: format(v-1, '0{bpe}b'), bpe = ceil(log2(M))

Peran:
  bob           penerima sah, kanal sendiri, seed benar (pembanding)
  konstan       kanal diganti nilai tetap (-50 dBm) untuk seluruh sampel; ini kondisi
                *inference attack* [19] Sec III-C ("all values are assumed to be 1").
                Catatan: karena Eq. (2) mengurangkan rerata, kanal konstan memberi C = 0
                sehingga P = 0 apa pun Pi-nya; jadi peran ini tidak perlu seed.
  imitasi_seed  kanal sintetis (Gauss, mean/sd sesi), Pi BENAR dari seed bersama
  imitasi_nonseed  kanal sintetis, Pi SALAH (seed lain) -- kontrol butir 4
  identitas     tebak RO' = (1..M) tanpa matching apa pun -- kontrol termurah
"""
import csv, math, os, sys, time
from pathlib import Path
import numpy as np

import analysis_root as _AR; BASE = Path(_AR.ROOT)
# No2 (SIM-SKG) H-CAP-filtered traces; not shipped in this repository, see docs/CHANGES_FROM_FROZEN.md
NO2 = Path(os.environ.get('ETRCP_NO2_HCAP_FILTERED') or BASE.parent / 'No2' / 'files' / 'hcap_filtered')
OUT = BASE / 'hasil' / 'e39'; OUT.mkdir(parents=True, exist_ok=True)

SESS = [('A1', 'AULIA_S1'), ('A2', 'AULIA_S2'), ('A3', 'AULIA_S3'),
        ('B1', 'MITA_S1'), ('B2', 'MITA_S2'), ('B3', 'MITA_S3'), ('B4', 'MITA_S4'),
        ('C', 'IN_LAB1'), ('D', 'IN_KORIDOR'), ('E', 'IN_NLOS1'), ('F', 'IN_NLOS2')]
L = 5                 # ../No2/2.SortingSegmentation.py:104 EPISODE_LENGTH
ROW_BLOCK = 512       # ../No2/1.noisePartubationclient.py:13
SEED_SESI = 20260828  # seed perturbasi bersama; publik menurut [19] (dikirim di paket probe)
SEED_SALAH = 99991    # untuk kontrol penyerang tanpa seed
ATT_LEVEL = -50.0     # nilai kanal konstan penyerang, sejajar E35


def load(scen, who, cond='full'):
    rows = list(csv.DictReader(open(NO2 / f'{scen}_{cond}_{who}.csv')))
    s = np.array([float(r['wlan_radio.signal_dbm']) for r in rows])
    fn = np.array([int(r['frame.number']) for r in rows])
    return s, fn


def perturb_eq2(S, seed, row_block=ROW_BLOCK):
    """Salinan ../No2/1.noisePartubationclient.py:17-47, aliran acak tidak diubah."""
    N = len(S)
    C = S - S.mean()
    rng = np.random.default_rng(seed)
    P = np.zeros(N)
    for i0 in range(0, N, row_block):
        blk = rng.random((min(row_block, N - i0), N))
        P += C[i0:i0 + blk.shape[0]] @ blk
    return P


def episodes_of(P, frame_numbers, L=L):
    """argsort + segmentasi, ../No2/2.SortingSegmentation.py:49-56."""
    order = np.argsort(P)
    sorted_idx = frame_numbers[order]
    M = len(P) // L
    return np.array([sorted_idx[i*L:(i+1)*L] for i in range(M)]), M


def matching(E_hat, E_ref):
    """Manhattan + argmin, ../No2/bob_scripts/3.MatchingAndCorrectionBob.py:81-95."""
    M, Lc = E_hat.shape
    d = np.zeros((M, M), dtype=np.float32)
    for k in range(Lc):
        d += np.abs(E_hat[:, k].astype(np.float32)[:, None] - E_ref[:, k].astype(np.float32)[None, :])
    return np.argmin(d, axis=1) + 1, d


def autonomous_error_correction(RO, d, cap_seconds=60.0):
    """../No2/bob_scripts/3.MatchingAndCorrectionBob.py:98-163, dengan pagar waktu.

    Pagar waktu bukan bagian spesifikasi; ia mencegah replika menggantung pada M besar.
    Bila pagar tersentuh, kolom 'koreksi penuh' berbunyi False dan angkanya adalah batas bawah.
    """
    RO = RO.copy(); M = len(RO); t0 = time.time(); full = True
    for _ in range(M * 2):
        unique, counts = np.unique(RO, return_counts=True)
        rep = unique[counts > 1]
        if len(rep) == 0:
            break
        if time.time() - t0 > cap_seconds:
            full = False
            break
        for val in rep:
            pos = np.where(RO == val)[0]
            if len(pos) < 2:
                continue
            i, j = int(pos[0]), int(pos[1])
            if np.min(d[i, :]) < np.min(d[j, :]):
                RO[i] = np.argmin(d[i, :]) + 1
                dj = d[j, :].copy(); dj[RO[i] - 1] = np.inf
                RO[j] = np.argmin(dj) + 1
            else:
                RO[j] = np.argmin(d[j, :]) + 1
                di = d[i, :].copy(); di[RO[j] - 1] = np.inf
                RO[i] = np.argmin(di) + 1
    else:
        full = len(np.unique(RO)) == M
    return RO, full


def kdr_bits(RO_a, RO_b, M):
    """Encoding identik kode hidup (the_script.py:452-456 lewat ../No2/3.FinalKeyAlice.py)."""
    bpe = max(1, math.ceil(math.log2(M)))
    ba = ''.join(format(int(v) - 1, f'0{bpe}b') for v in RO_a)
    bb = ''.join(format(int(v) - 1, f'0{bpe}b') for v in RO_b)
    n = min(len(ba), len(bb))
    return 100.0 * sum(1 for x, y in zip(ba[:n], bb[:n]) if x != y) / n, bpe


PERAN = ('bob', 'konstan', 'imitasi_seed', 'imitasi_nonseed', 'identitas')


def run_scen(lab, scen, fh):
    P = lambda *a: print(*a, file=fh, flush=True)
    S_A, fn_A = load(scen, 'alice'); S_B, fn_B = load(scen, 'bob')
    N = min(len(S_A), len(S_B))
    S_A, fn_A, S_B, fn_B = S_A[:N], fn_A[:N], S_B[:N], fn_B[:N]

    # --- Alice
    P_A = perturb_eq2(S_A, SEED_SESI)
    epi_A, M = episodes_of(P_A, fn_A)
    RO = np.random.default_rng(1000 + sum(map(ord, scen)) % 1000).permutation(np.arange(1, M + 1))
    E_hat_A = np.array([epi_A[RO[i] - 1] for i in range(M)])   # satu-satunya yang dikirim publik

    S_const = np.full(N, ATT_LEVEL)
    S_syn = np.random.default_rng(4242).normal(S_A.mean(), max(S_A.std(), 1e-6), N)
    kandidat = {
        'bob':             (perturb_eq2(S_B, SEED_SESI), fn_B),
        'konstan':         (perturb_eq2(S_const, SEED_SESI), fn_A),
        'imitasi_seed':    (perturb_eq2(S_syn, SEED_SESI), fn_A),
        'imitasi_nonseed': (perturb_eq2(S_syn, SEED_SALAH), fn_A),
    }
    hasil = {}
    for nama, (Pv, fnv) in kandidat.items():
        epi, _ = episodes_of(Pv, fnv)
        RO_raw, d = matching(E_hat_A, epi)
        RO_fix, full = autonomous_error_correction(RO_raw, d)
        benar = int(np.sum(RO_fix == RO)); kdr, bpe = kdr_bits(RO, RO_fix, M)
        hasil[nama] = dict(benar=benar, frac=100.0*benar/M, mad=float(np.mean(np.abs(RO_fix - RO))),
                           kdr=kdr, cocok=bool(np.array_equal(RO_fix, RO)), penuh=full, bpe=bpe)
    RO_id = np.arange(1, M + 1)
    kdr_id, bpe = kdr_bits(RO, RO_id, M)
    hasil['identitas'] = dict(benar=int(np.sum(RO_id == RO)), frac=100.0*np.sum(RO_id == RO)/M,
                              mad=float(np.mean(np.abs(RO_id - RO))), kdr=kdr_id,
                              cocok=bool(np.array_equal(RO_id, RO)), penuh=True, bpe=bpe)

    acuan = (M*M - 1) / (3*M)   # [19] Teorema 1: nilai harap |RO - RO_E| untuk permutasi acak
    P(f"\n--- {lab} ({scen}) N={N} M={M} bpe={hasil['bob']['bpe']} acuan_MAD={acuan:.2f}")
    P(f"{'peran':<17}{'benar/M':>12}{'%':>8}{'MAD':>9}{'KDR bit %':>11}{'kunci cocok':>13}{'koreksi penuh':>15}")
    for nama in PERAN:
        h = hasil[nama]
        P(f"{nama:<17}{str(h['benar'])+'/'+str(M):>12}{h['frac']:>7.2f}%{h['mad']:>9.1f}"
          f"{h['kdr']:>11.2f}{str(h['cocok']):>13}{str(h['penuh']):>15}")
    return dict(S=lab, scen=scen, N=N, M=M, acuan_mad=acuan,
                **{f'{k}_{m}': v[m] for k, v in hasil.items()
                   for m in ('benar', 'frac', 'mad', 'kdr', 'cocok', 'penuh')})


def main():
    rows = []
    with open(OUT / 'keluaran.txt', 'w') as fh:
        print("E39 — uji penyerang-tanpa-kanal pada REIMPLEMENTASI SPESIFIKASI [19].", file=fh)
        print("Yang diuji: reimplementasi kami atas spesifikasi publik, pada trace kami.", file=fh)
        print(f"Sumber trace: {NO2} (kondisi 'full', sama dengan baris baseline tersimpan)", file=fh)
        print(f"L={L} seed_bersama={SEED_SESI} seed_salah={SEED_SALAH} level_konstan={ATT_LEVEL} dBm", file=fh)
        for lab, scen in SESS:
            t0 = time.time()
            rows.append(run_scen(lab, scen, fh))
            print(f"  {lab} selesai {time.time()-t0:.1f} s", flush=True)
        print("\n=== RINGKASAN ===", file=fh)
        for camp, sel in (('outdoor', 'AB'), ('indoor', 'CDEF')):
            sub = [r for r in rows if r['S'][0] in sel]
            n = len(sub); tot_M = sum(r['M'] for r in sub)
            print(f"{camp}: {n} sesi, total M={tot_M}", file=fh)
            for nama in PERAN:
                b = sum(r[f'{nama}_benar'] for r in sub)
                print(f"   {nama:<17} benar {b:>6}/{tot_M} ({100.0*b/tot_M:5.2f}%)  "
                      f"MAD rerata {np.mean([r[f'{nama}_mad'] for r in sub]):8.1f} "
                      f"(acuan {np.mean([r['acuan_mad'] for r in sub]):8.1f})  "
                      f"KDR bit rerata {np.mean([r[f'{nama}_kdr'] for r in sub]):5.2f}%  "
                      f"kunci cocok {sum(1 for r in sub if r[f'{nama}_cocok'])}/{n}", file=fh)
    with open(OUT / 'per_sesi.csv', 'w', newline='') as f2:
        w = csv.DictWriter(f2, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(open(OUT / 'keluaran.txt').read())


if __name__ == '__main__':
    main()
