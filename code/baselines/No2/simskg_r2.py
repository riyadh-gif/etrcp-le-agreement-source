#!/usr/bin/env python3
"""R2-5 / kandidat No2: replika offline SIM-SKG (Du et al., IEEE TMC 24(2), 2025) pada 11 sesi lama.

BATAS BAHASA: yang diuji adalah REIMPLEMENTASI KAMI atas spesifikasi yang dipublikasikan, pada
trace kami. Bukan sistem penulis aslinya.

Read-only terhadap IJIES/files/, ../No2/, dan No2/files/. Menulis hanya ke direktori ini (keluaran/).
Tidak menyentuh Bob, soket, atau run_pipeline_mr.py.

Tahap inti disalin dari kode hidup (md5 di asli/MD5SUMS_asli.txt):
  perturb_eq2       asli/1.noisePartubationclient.py:16-45     (Eq. 2, Pi per-blok 512 baris)
  episodes_of       asli/2.SortingSegmentation.py:51-59        (argsort, L = 5)
  matching          asli/bob_scripts/3.MatchingAndCorrectionBob.py:66-97   (Manhattan, argmin)
  aec               asli/bob_scripts/3.MatchingAndCorrectionBob.py:99-164  (Algorithm 1 Part 2) + pagar waktu
  seed_only         asli/1.noisePartubationclient.py.bak_pre_eq2_20260827:59-61 (P = N(0, 0.01), kanal dibuang)

Varian perturbasi (kolom 'mode'):
  eq2        P = (S - mean S) Pi, Pi N x N ~ U[0,1) dari seed bersama.  SETIA PAPER (hlm. 784, Eq. 2).
  none       P = S - mean S (Pi = I).  Ablasi langkah bersama; padanan "without noise perturbation"
             di paper (hlm. 789-790, Fig. 13).
  diag       P = (S - mean S) * u, u ~ U[0,1) elemen-per-elemen.  TAFSIRAN ALTERNATIF, BUKAN teks paper
             (paper menulis N x N dan O(N^2), hlm. 784, 787). Hanya uji sensitivitas.
  seed_only  kode pra-27 Agu 2026: P = rng.normal(0, 0.01, N), kanal tidak dipakai. Kontrol positif
             dengan sumber kesepakatan DIKETAHUI (seluruhnya dari langkah bersama).

Pemasangan sampel (kolom 'pair'):
  pos        baris ke-k Alice dengan baris ke-k Bob (No2/files/hcap_filtered/*_full_*.csv, input E39 & baseline).
  probe      pasangan per pertukaran probe: indoor lewat icmp.seq (IJIES/files/indoor/*), outdoor lewat
             stempel waktu dengan offset jam yang diestimasi HANYA dari stempel waktu (IJIES/files/RSSI_ITS_*_preprocessed).
             Pilihan reimplementasi; dasar: paper Sec IV-B (hlm. 783-784) mensyaratkan tiap pertukaran di dalam
             waktu koherensi sehingga s^A_i dan s^B_i adalah pengukuran pertukaran yang sama.

Pakai:
  python3 simskg_r2.py            # prasyarat + diagnostik, 11 sesi, semua varian
  python3 simskg_r2.py --sintetis # kurva sensitivitas rho (data sintetis)
  python3 simskg_r2.py --uji      # swauji
"""
import csv, math, sys, time
from datetime import datetime
from pathlib import Path
import numpy as np
from scipy.stats import poisson

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); import baselines_paths as BP
IJIES = Path(BP.IJIES)            # frozen: HERE.parents[2]
FILES = IJIES / 'files'
NO2F = Path(BP.HCAP_FILTERED)     # frozen: PTM/No2/files/hcap_filtered
OUT = HERE / 'keluaran'

SESS = ['AULIA_S1', 'AULIA_S2', 'AULIA_S3', 'MITA_S1', 'MITA_S2', 'MITA_S3', 'MITA_S4',
        'IN_LAB1', 'IN_KORIDOR', 'IN_NLOS1', 'IN_NLOS2']
OUTDOOR_FILES = {
    'AULIA_S1': ('RSSI_ITS_AULIA_preprocessed/Alice/skenario1_aul_itsjet.csv', 'RSSI_ITS_AULIA_preprocessed/Bob/skenario1_aul_its.csv'),
    'AULIA_S2': ('RSSI_ITS_AULIA_preprocessed/Alice/skenario2_aul_itsjet.csv', 'RSSI_ITS_AULIA_preprocessed/Bob/skenario2_aul_its.csv'),
    'AULIA_S3': ('RSSI_ITS_AULIA_preprocessed/Alice/skenario3_aul_itsjet.csv', 'RSSI_ITS_AULIA_preprocessed/Bob/skenario3_aul_its.csv'),
    'MITA_S1': ('RSSI_ITS_MITA_preprocessed/Alice/skenario1_mita_itsjet_fix.csv', 'RSSI_ITS_MITA_preprocessed/Bob/skenario1_mita_its_fix.csv'),
    'MITA_S2': ('RSSI_ITS_MITA_preprocessed/Alice/skenario2_mita_itsjet_fix_2.csv', 'RSSI_ITS_MITA_preprocessed/Bob/skenario2_mita_its_fix_2.csv'),
    'MITA_S3': ('RSSI_ITS_MITA_preprocessed/Alice/skenario3_mita_itsjet_fix.csv', 'RSSI_ITS_MITA_preprocessed/Bob/skenario3_mita_its_fix.csv'),
    'MITA_S4': ('RSSI_ITS_MITA_preprocessed/Alice/skenario4_mita_itsjet_fix.csv', 'RSSI_ITS_MITA_preprocessed/Bob/skenario4_mita_its_fix.csv'),
}
INDOOR_FILES = {'IN_LAB1': ('LOS_LAB1', 'LAB1'), 'IN_KORIDOR': ('LOS_Koridor', 'Koridor'),
                'IN_NLOS1': ('NLOS_1Tembok', '1Tembok'), 'IN_NLOS2': ('NLOS_2Tembok', '2Tembok')}

L = 5                  # paper hlm. 788 (1024 episode x 5); kode asli/2.SortingSegmentation.py:104
ROW_BLOCK = 512        # plafon memori kode asli, bukan parameter algoritma
SEED_PI = 20260828     # seed Pi bersama; di paper dikirim di paket probe (hlm. 784) -> publik. Sama dengan E39.
SEED_SALAH = 99991     # seed lain untuk kontrol penyerang tanpa seed (sama dengan E39)
ATT_LEVEL = -50.0      # kanal konstan penyerang (sama dengan E39)
SIGMA_PRE_T0 = 0.01    # asli/1.noisePartubationclient.py.bak_pre_eq2_20260827:10 (bukan dari paper)
TOL_PAIR = 0.010       # toleransi pasangan waktu outdoor (s); pilihan reimplementasi
AEC_CAP_S = 20.0       # pagar waktu koreksi otonom; bukan bagian spesifikasi


# ---------------------------------------------------------------- data
def _load_pos(scen):
    def rd(who):
        return np.array([float(r['wlan_radio.signal_dbm']) for r in csv.DictReader(open(NO2F / f'{scen}_full_{who}.csv'))])
    a, b = rd('alice'), rd('bob'); n = min(len(a), len(b))
    return a[:n], b[:n], {}


def _ts(s):
    d, frac = s.strip('"').rsplit(' ', 1)[0].split('.')
    return datetime.strptime(d, '%b %d, %Y %H:%M:%S').timestamp() + float('0.' + frac)


def _load_outdoor_probe(scen):
    """Pasangan per waktu. Offset jam = argmax cacah pasangan |dt|<3 ms di sekitar offset sampel-pertama.
    Hanya stempel waktu yang dipakai untuk memilih offset; nilai RSSI tidak dilihat (tidak sirkular)."""
    def rd(p):
        rows = list(csv.DictReader(open(FILES / p)))
        return (np.array([_ts(r['frame.time']) for r in rows]),
                np.array([float(r['wlan_radio.signal_dbm']) for r in rows]))
    ta, va = rd(OUTDOOR_FILES[scen][0]); tb, vb = rd(OUTDOOR_FILES[scen][1])

    def nn(off):
        tt = tb + off; j = np.clip(np.searchsorted(tt, ta), 1, len(tt) - 1)
        jj = np.where(np.abs(tt[j] - ta) < np.abs(tt[j - 1] - ta), j, j - 1)
        return ta - tt[jj], jj
    base = ta[0] - tb[0]
    grid = np.arange(base - 0.6, base + 0.6, 0.0005)
    off = grid[int(np.argmax([np.sum(np.abs(nn(o)[0]) < 0.003) for o in grid]))]
    dt, jj = nn(off)
    ok = np.abs(dt) < TOL_PAIR
    # satu-ke-satu: bila dua sampel Alice memilih sampel Bob yang sama, simpan yang |dt| terkecil
    best = {}
    for i in np.where(ok)[0]:
        k = int(jj[i])
        if k not in best or abs(dt[i]) < abs(dt[best[k]]):
            best[k] = i
    ia = np.array(sorted(best.values())); ib = jj[ia]
    info = dict(nA=len(ta), nB=len(tb), offset_rel_ms=1e3 * (off - base),
                med_abs_dt_ms=1e3 * float(np.median(np.abs(dt[ia]))))
    return va[ia], vb[ib], info


def _load_indoor_probe(scen):
    """Pasangan per icmp.seq; kemunculan pertama tiap seq (retry dibuang)."""
    d, pre = INDOOR_FILES[scen]
    def rd(p):
        out = {}
        for r in csv.DictReader(open(FILES / 'indoor' / d / p)):
            v = r['radiotap.dbm_antsignal'].strip('"'); s = r['icmp.seq'].strip('"')
            if v and s and int(s) not in out:
                out[int(s)] = float(v.split(',')[0])
        return out
    A = rd(f'Alice/{pre}_alice_sender.csv'); B = rd(f'Bob/{pre}_bob_receiver.csv')
    common = sorted(set(A) & set(B))
    return (np.array([A[k] for k in common]), np.array([B[k] for k in common]),
            dict(nA=len(A), nB=len(B)))


def load(scen, pair):
    if pair == 'pos':
        return _load_pos(scen)
    return _load_outdoor_probe(scen) if scen in OUTDOOR_FILES else _load_indoor_probe(scen)


# ---------------------------------------------------------------- SIM-SKG (salinan kode hidup)
def perturb_eq2(S, seed, row_block=ROW_BLOCK):
    N = len(S); C = S - S.mean(); rng = np.random.default_rng(seed); P = np.zeros(N)
    for i0 in range(0, N, row_block):
        blk = rng.random((min(row_block, N - i0), N)); P += C[i0:i0 + blk.shape[0]] @ blk
    return P


def perturb(S, mode, seed):
    if mode == 'eq2':
        return perturb_eq2(S, seed)
    if mode == 'none':
        return S - S.mean()
    if mode == 'diag':
        return (S - S.mean()) * np.random.default_rng(seed).random(len(S))
    if mode == 'seed_only':
        return np.random.default_rng(seed).normal(0, SIGMA_PRE_T0, len(S))
    raise ValueError(mode)


def episodes_of(P, Lx=L):
    # np.argsort default (quicksort), seperti asli/2.SortingSegmentation.py:51; frame.number = 1..N
    order = np.argsort(P) + 1; M = len(P) // Lx
    return order[:M * Lx].reshape(M, Lx), M


def matching(E_hat, E_ref):
    M, Lc = E_hat.shape; d = np.zeros((M, M), dtype=np.float32)
    for k in range(Lc):
        d += np.abs(E_hat[:, k].astype(np.float32)[:, None] - E_ref[:, k].astype(np.float32)[None, :])
    return np.argmin(d, axis=1) + 1, d


def aec(RO, d, cap=AEC_CAP_S):
    RO = RO.copy(); M = len(RO); t0 = time.time()
    for _ in range(2 * M):
        u, c = np.unique(RO, return_counts=True); rep = u[c > 1]
        if len(rep) == 0 or time.time() - t0 > cap:
            break
        for val in rep:
            pos = np.where(RO == val)[0]
            if len(pos) < 2:
                continue
            i, j = int(pos[0]), int(pos[1])
            if np.min(d[i]) < np.min(d[j]):
                RO[i] = np.argmin(d[i]) + 1; dj = d[j].copy(); dj[RO[i] - 1] = np.inf; RO[j] = np.argmin(dj) + 1
            else:
                RO[j] = np.argmin(d[j]) + 1; di = d[i].copy(); di[RO[j] - 1] = np.inf; RO[i] = np.argmin(di) + 1
    return RO, len(np.unique(RO)) == M


def kdr_bits(a, b, M):
    bpe = max(1, math.ceil(math.log2(M)))
    ba = ''.join(format(int(v) - 1, f'0{bpe}b') for v in a); bb = ''.join(format(int(v) - 1, f'0{bpe}b') for v in b)
    return 100.0 * sum(x != y for x, y in zip(ba, bb)) / len(ba)


def block_agreement(PA, PB, Lx=L):
    """Fraksi sampel yang jatuh di episode (blok rank selebar L) yang sama di kedua sisi.
    Ini besaran kanal yang langsung dibutuhkan pencocokan indeks."""
    ra = np.empty(len(PA), int); ra[np.argsort(PA)] = np.arange(len(PA))
    rb = np.empty(len(PB), int); rb[np.argsort(PB)] = np.arange(len(PB))
    return float(np.mean(ra // Lx == rb // Lx))


def score(RO, EhatA, P_other, Lx=L):
    E, M = episodes_of(P_other, Lx)
    raw, d = matching(EhatA, E); fix, full = aec(raw, d)
    return dict(benar_raw=int(np.sum(raw == RO)), benar=int(np.sum(fix == RO)), kdr=kdr_bits(RO, fix, M),
                mad=float(np.mean(np.abs(fix - RO))), cocok=bool(np.array_equal(fix, RO)), aec_penuh=full)


def run_one(SA, SB, mode, scen, Lx=L, peran=True):
    N = min(len(SA), len(SB)); SA, SB = SA[:N], SB[:N]
    PA = perturb(SA, mode, SEED_PI); EA, M = episodes_of(PA, Lx)
    RO = np.random.default_rng(1000 + sum(map(ord, scen)) % 1000).permutation(np.arange(1, M + 1))  # rahasia Alice
    Eh = EA[RO - 1]                                                                                  # satu-satunya yang publik
    PB = perturb(SB, mode, SEED_PI)
    res = dict(N=N, M=M, pearson=float(np.corrcoef(SA, SB)[0, 1]), blok_sama=block_agreement(PA, PB, Lx),
               acuan_mad=(M * M - 1) / (3 * M))
    res['bob'] = score(RO, Eh, PB, Lx)
    if not peran:
        return res
    # Komponen diagnostik 2: penyerang tanpa kanal yang memegang parameter publik (seed Pi publik, hlm. 784)
    S_const = np.full(N, ATT_LEVEL)
    S_syn = np.random.default_rng(4242).normal(SA.mean(), max(SA.std(), 1e-6), N)
    res['konstan'] = score(RO, Eh, perturb(S_const, mode, SEED_PI), Lx)
    res['imitasi_seed'] = score(RO, Eh, perturb(S_syn, mode, SEED_PI), Lx)
    res['imitasi_nonseed'] = score(RO, Eh, perturb(S_syn, mode, SEED_SALAH), Lx)
    # Komponen diagnostik 1 (ablasi langkah bersama): Bob dengan seed Pi yang BERBEDA dari Alice
    res['bob_seed_beda'] = score(RO, Eh, perturb(SB, mode, SEED_SALAH), Lx)
    # Komponen diagnostik 3 (kontrol identitas): tebakan RO' = 1..M tanpa pencocokan
    ident = np.arange(1, M + 1)
    res['identitas'] = dict(benar_raw=int(np.sum(ident == RO)), benar=int(np.sum(ident == RO)), kdr=kdr_bits(RO, ident, M),
                            mad=float(np.mean(np.abs(ident - RO))), cocok=False, aec_penuh=True)
    return res


PERAN = ['bob', 'bob_seed_beda', 'konstan', 'imitasi_seed', 'imitasi_nonseed', 'identitas']


def p_poisson(k, lam):
    """P(X >= k), X ~ Poisson(lam). Cacah titik tetap permutasi acak ~ Poisson(1) per sesi."""
    return float(poisson.sf(k - 1, lam))


# ---------------------------------------------------------------- utama
def main():
    OUT.mkdir(exist_ok=True)
    rows = []
    fh = open(OUT / 'keluaran.txt', 'w')
    def P(*a):
        print(*a); print(*a, file=fh, flush=True)
    P(f"simskg_r2 — reimplementasi kami atas [Du et al. 2025], 11 sesi. L={L} seed_Pi={SEED_PI}")
    data = {}
    for pair in ('pos', 'probe'):
        P(f"\n=== pemasangan: {pair}")
        for scen in SESS:
            SA, SB, info = load(scen, pair); data[(pair, scen)] = (SA, SB)
            P(f"  {scen:11s} N={min(len(SA), len(SB)):5d} pearson={np.corrcoef(SA[:len(SB)], SB[:len(SA)])[0, 1]:.3f} {info}")
    for pair in ('pos', 'probe'):
        for mode in ('eq2', 'none', 'diag', 'seed_only'):
            P(f"\n=== pair={pair} mode={mode}")
            P(f"{'sesi':11s}{'N':>6}{'M':>6}{'pearson':>8}{'blok=':>7}  " + ''.join(f"{r[:12]:>13}" for r in PERAN) + "   (benar pasca-AEC; kunci cocok bob)")
            for scen in SESS:
                SA, SB = data[(pair, scen)]
                t0 = time.time(); r = run_one(SA, SB, mode, scen)
                row = dict(pair=pair, mode=mode, scen=scen, N=r['N'], M=r['M'], pearson=r['pearson'],
                           blok_sama=r['blok_sama'], acuan_mad=r['acuan_mad'])
                for pr in PERAN:
                    for k, v in r[pr].items():
                        row[f'{pr}_{k}'] = v
                rows.append(row)
                P(f"{scen:11s}{r['N']:>6}{r['M']:>6}{r['pearson']:>8.3f}{r['blok_sama']:>7.3f}  " +
                  ''.join(f"{r[pr]['benar']:>13}" for pr in PERAN) + f"   {r['bob']['cocok']}  ({time.time()-t0:.0f}s)")
            for camp, sel in (('outdoor', SESS[:7]), ('indoor', SESS[7:])):
                sub = [x for x in rows if x['pair'] == pair and x['mode'] == mode and x['scen'] in sel]
                S = len(sub); tm = sum(x['M'] for x in sub)
                parts = []
                for pr in PERAN:
                    k = sum(x[f'{pr}_benar'] for x in sub)
                    parts.append(f"{pr}={k}/{tm} (p={p_poisson(k, S):.3g})")
                ks = sum(x['bob_cocok'] for x in sub)
                P(f"  [{camp}] acuan kebetulan {S} (Poisson). " + '; '.join(parts) + f"; kunci bob cocok {ks}/{S}")
    with open(OUT / 'per_sesi.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    # sapuan L pada eq2/probe (3..6 = rentang paper Fig. 12a; >6 = ekstrapolasi, pilihan reimplementasi)
    P("\n=== sapuan L, mode=eq2 & none, pair=probe (hanya bob)")
    with open(OUT / 'sapuan_L.csv', 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['mode', 'L', 'scen', 'M', 'bob_benar_raw', 'bob_benar', 'blok_sama'])
        for mode in ('eq2', 'none'):
            for Lx in (3, 4, 5, 6, 10, 25, 50):
                tot_b = tot_m = 0; S = 0
                for scen in SESS:
                    SA, SB = data[('probe', scen)]
                    r = run_one(SA, SB, mode, scen, Lx, peran=False)
                    w.writerow([mode, Lx, scen, r['M'], r['bob']['benar_raw'], r['bob']['benar'], f"{r['blok_sama']:.4f}"])
                    tot_b += r['bob']['benar']; tot_m += r['M']; S += 1
                P(f"  {mode:5s} L={Lx:>3}: bob benar {tot_b}/{tot_m}, acuan {S}, p={p_poisson(tot_b, S):.3g}")
    fh.close()


def sintetis():
    """Kurva sensitivitas: berapa rho (Pearson S^A,S^B) yang dibutuhkan pencocokan indeks?
    Kanal AR(1) phi=0.98, derau Gauss independen per pihak; opsi pembulatan ke 1 dB (RSSI integer)."""
    OUT.mkdir(exist_ok=True)
    rng = np.random.default_rng(0)
    lines = []
    for N in (1000, 5120):
        for bulat in (False, True):
            for rho in (0.9, 0.99, 0.999, 0.9999, 0.99999, 1.0):
                acc = {m: [] for m in ('eq2', 'none', 'diag')}; ba = []
                for t in range(3 if N == 1000 else 1):
                    x = np.zeros(N); e = rng.normal(size=N)
                    for i in range(1, N):
                        x[i] = 0.98 * x[i - 1] + e[i] * math.sqrt(1 - 0.98 ** 2)
                    x *= 6.0  # skala ~6 dB, sebanding sd trace outdoor
                    s = 6.0 * math.sqrt(1 / rho - 1) if rho < 1 else 0.0
                    SA = x + s * rng.normal(size=N) - 60; SB = x + s * rng.normal(size=N) - 60
                    if bulat:
                        SA, SB = np.round(SA), np.round(SB)
                    for m in acc:
                        r = run_one(SA, SB, m, f'syn{t}', peran=False)
                        acc[m].append(r['bob']['benar'] / r['M'])
                        if m == 'eq2':
                            ba.append(r['blok_sama'])
                ln = (f"N={N:5d} bulat1dB={bulat!s:5s} rho_target={rho:<8} " +
                      ' '.join(f"{m}={100*np.mean(v):6.2f}%" for m, v in acc.items()) +
                      f"  blok_sama(eq2)={np.mean(ba):.3f}  acuan={100/(N//L):.2f}%")
                print(ln); lines.append(ln)
    (OUT / 'sintetis.txt').write_text('\n'.join(lines) + '\n')


def uji():
    rng = np.random.default_rng(1); S = rng.normal(-55, 4, 700)
    full = (S - S.mean()) @ np.random.default_rng(SEED_PI).random((700, 700))
    assert np.allclose(perturb_eq2(S, SEED_PI), full)                         # salinan setia kode hidup
    r = run_one(S, S.copy(), 'eq2', 'uji', peran=False)
    assert r['bob']['cocok'] and r['blok_sama'] == 1.0                        # kanal identik -> sepakat penuh
    r = run_one(S, rng.normal(-55, 4, 700), 'seed_only', 'uji', peran=False)
    assert r['bob']['cocok']                                                  # pra-T0: sepakat tanpa kanal
    r = run_one(S, rng.normal(-55, 4, 700), 'eq2', 'uji', peran=False)
    assert r['bob']['benar'] < 10                                             # kanal independen -> kebetulan
    SA, SB, _ = load('IN_LAB1', 'probe'); assert len(SA) == len(SB) > 5800   # pasangan seq
    print('OK — 5 cek lolos')


if __name__ == '__main__':
    {'--sintetis': sintetis, '--uji': uji}.get(sys.argv[1] if len(sys.argv) > 1 else '', main)()
