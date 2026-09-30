"""
keycome_no3.py -- uji sumber-kesepakatan (naskah Sec. 7) pada KeyCome [5] (Du dkk., IEEE TMC 23(12), 2024)
=====================================================================================================

Luring saja: tanpa soket, tanpa SSH, tanpa tulisan di luar hasil/baseline_r2/No3/.
Masukan (dibaca saja): PTM/No3/files/hcap_filtered/<S>_full_{alice,bob}.csv = jejak yang dijalankan
run hidup hasil/logs/baseline_paramiko/No3_<S>_full.log (asal: tools/make_hcap_filtered_inputs.py,
disalin dari IJIES/files/, label peran tertukar terhadap pipeline utama; simetris, tak berpengaruh).

Dibangun di atas serah terima hasil/baseline_r2/keycome_replica.py (agen No1/No4, 29 Sep 2026).
Perbedaan terhadap replika itu: rho ADMM direkonstruksi persis (lihat rho_auto), rekonsiliasi
paper Sec. IV-G ditambahkan, dan rantai setia-paper (PF) ditambahkan.

Dua rantai pemrosesan
---------------------
RE  = reimplementasi seperti dijalankan hidup (salinan_No3/: skg_preprocessing, 01, 02, 03, 06):
      MA(150,'same') -> centering -> S = h_c @ Pi(seed 42, N x N) -> equilibrasi FFT (medfilt 7 +
      mean 7 pada |eig| urutan frekuensi) -> K 256 bit, BCH(63,30) x 9 blok, interleave, pad ke 2N
      -> b = row (*) x (konvolusi sirkular). N = panjang jejak penuh (1071..6959).
      Sisi Bob (04/05/06 hanya ada di mesin Bob, tidak dibaca): ADMM box-LS domain FFT, rho dari
      catatan_pengembangan.txt:39 (terverifikasi ke log hidup, galat 0), bulatkan, BCH decode, IR.
PF  = setia paper sejauh RSSI memungkinkan: tanpa MA (paper tidak memuat smoothing), N diikat ke
      panjang kode seperti paper Sec. IV-B ("encodes ... into a 2N-length binary sequence"):
      2N = 568 (567 bit kode + 1 pad) -> N = 284, jendela jejak tak tumpang tindih; equilibrasi SVD
      dengan nilai singular TERURUT, median maju w=7 dan rerata Eq. (7) harfiah (jendela N, pad nol);
      QP Eq. (10) diselesaikan eksak (scipy lsq_linear, bounds [0,1]) = titik optimum yang dituju ADMM/OSQP.

Peran penerima (semua memakai dekapsulasi Bob yang sama)
--------------------------------------------------------
bob       jejak Bob sendiri
const_L   TANPA sampel kanal: memegang Pi, b_A, spesifikasi; jejak diganti konstanta L dBm,
          L di grid naskah {-16,-30,-40,-50,-60,-75}
imit      penyerang imitasi paper [5] Sec. III-C/V-K-1: deret sintetis N(mu_B, sd_B) dibulatkan ke dBm
          bulat [parameter distribusi: PILIHAN KAMI], lewat pemrosesan yang sama, memegang Pi
lain      jejak RSSI NYATA dari sesi lain (kanal lain, statistik nyata), dipotong ke N  [PILIHAN KAMI]
ident     kontrol identitas: P~ := c*I (tanpa kanal, tanpa Pi, tanpa bentuk bersama); c dipilih
          ORAKEL dari 25 nilai log-spasi (menguntungkan kontrol)  [PILIHAN KAMI]

Pakai:  python3 keycome_no3.py [--R 20] [--sessions ...] [--chain RE,PF]
Uji:    python3 keycome_no3.py --selftest
"""
import argparse
import os
import re
import time

import galois
import numpy as np
import pandas as pd
from scipy.ndimage import uniform_filter1d
from scipy.optimize import lsq_linear
from scipy.signal import medfilt

HERE = os.path.dirname(os.path.abspath(__file__))
import sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import baselines_paths as BP
INPUT_DIR = BP.HCAP_FILTERED   # frozen: PTM/No3/files/hcap_filtered
LOGDIR = BP.LOGDIR             # frozen: PTM/IJIES/hasil/logs/baseline_paramiko

SESSIONS = ["AULIA_S1", "AULIA_S2", "AULIA_S3", "MITA_S1", "MITA_S2", "MITA_S3", "MITA_S4",
            "IN_LAB1", "IN_KORIDOR", "IN_NLOS1", "IN_NLOS2"]
LEVELS = [-16, -30, -40, -50, -60, -75]          # grid dBm naskah P205 / analisis/e35_penentu_ro.py

MA_WINDOW = 150            # [PILIHAN KAMI, skg_preprocessing.py:14] paper tidak memuat smoothing
PI_SEED = 42               # [PILIHAN KAMI, 01:34] paper: seed acak dibagi lewat probe packet (Sec. IV-D)
MED_W = 7                  # paper Eq. (7): "w ... set to 7 by default"
MEAN_W_RE = 7              # [PILIHAN KAMI, 02:9] Eq. (7) tercetak: jendela rerata = N
BCH_N, BCH_K = 63, 30      # paper Sec. V-D-2
KEY_BITS = 256             # paper Sec. V-C/V-D
L_BLK = 9                  # [PILIHAN KAMI, 03:75] ceil(256/30); paper: 8 blok x 32 (tak konsisten dgn k=30)
EPS = 0.05                 # paper Sec. IV-G
ADMM_MAXIT, ADMM_CHECK, ADMM_TOL = 200, 50, 1e-5   # 200 dan cek per 50 dari log hidup; tol [REKONSTRUKSI]
N_PF = 284                 # [PILIHAN KAMI] 2N = 568 >= 567 bit kode, analog paper 2N = L*63
ID_SCALES = np.logspace(-2, 6, 33)

_BCH = galois.BCH(BCH_N, BCH_K)
_PI = {}


# ------------------------------------------------------------------ data
def load(s):
    rd = lambda who: pd.read_csv(f"{INPUT_DIR}/{s}_full_{who}.csv")["wlan_radio.signal_dbm"].values.astype(float)
    return rd("alice"), rd("bob")


def pi_matrix(n, seed):
    if (n, seed) not in _PI:
        if len(_PI) > 3:
            _PI.clear()
        np.random.seed(seed)                       # persis 01:34-35 (RNG global numpy)
        _PI[(n, seed)] = np.random.normal(0, 1, (n, n))
    return _PI[(n, seed)]


# ------------------------------------------------------------------ rantai RE (seperti dijalankan)
def smooth(h, ma, mode):
    if ma <= 1:
        return np.asarray(h, float)
    return np.convolve(np.asarray(h, float), np.ones(ma) / ma, mode=mode)


def adjust(h, ma=MA_WINDOW, mode="same", use_pi=True, seed=PI_SEED):
    hc = smooth(h, ma, mode)
    hc = hc - hc.mean()
    return hc @ pi_matrix(len(hc), seed) if use_pi else hc


def equil_fft(s):
    """02:38-56 baris demi baris. Mengembalikan kernel konvolusi (baris pertama tersimpan)."""
    first_col = np.concatenate(([s[0]], s[-1:0:-1]))
    eig = np.fft.fft(first_col)
    sv = uniform_filter1d(medfilt(np.abs(eig), kernel_size=MED_W), size=MEAN_W_RE, mode="constant", cval=0.0)
    fct = np.real(np.fft.ifft(sv * np.exp(1j * np.angle(eig))))
    return np.concatenate(([fct[0]], fct[-1:0:-1]))


def conv(row, x):
    return np.real(np.fft.ifft(np.fft.fft(row) * np.fft.fft(x)))


def rho_auto(row, br, bi):
    """catatan_pengembangan.txt:39 'rho = Pt_b_norm / np.sqrt(2 * N)', Pt_b = P~_B^T [b_r; b_i].
    Terverifikasi: 50052610.9444 pada artefak run hidup terakhir (No3/output, IN_NLOS2_hcap)."""
    R = np.conj(np.fft.fft(row))
    pr = np.real(np.fft.ifft(R * np.fft.fft(br)))
    pi_ = np.real(np.fft.ifft(R * np.fft.fft(bi)))
    return float(np.sqrt(pr @ pr + pi_ @ pi_) / np.sqrt(2 * len(row)))


def admm_fft(row, b, rho):
    """min ||C x - b||^2, 0<=x<=1 (paper Eq. 11-16), C sirkulan dgn kernel row, domain FFT."""
    R = np.fft.fft(row)
    Ctb = np.conj(R) * np.fft.fft(b)
    den = np.abs(R) ** 2 + rho
    n = len(b)
    x = np.zeros(n); z = np.zeros(n); u = np.zeros(n)
    for it in range(1, ADMM_MAXIT + 1):
        x = np.real(np.fft.ifft((Ctb + rho * np.fft.fft(z - u)) / den))
        z = np.clip(x + u, 0.0, 1.0)
        u = u + x - z
        if it % ADMM_CHECK == 0 and np.linalg.norm(x - z) / np.sqrt(n) < ADMM_TOL:
            break
    return x, z, it


# ------------------------------------------------------------------ rantai PF (setia paper)
def equil_svd_paper(s):
    """Paper Eq. (4) + Sec. IV-E: P kolom pertama = S, SVD, sigma terurut, median maju m(s_n..s_{n+w})
    dan rerata Eq. (7) harfiah (jendela N), pad nol di batas. Mengembalikan P~ padat."""
    n = len(s)
    P = np.stack([np.roll(s, j) for j in range(n)], axis=1)      # P[i,j] = s[(i-j) mod n]
    U, sig, Vt = np.linalg.svd(P)
    pad = np.concatenate([sig, np.zeros(MED_W)])
    med = np.array([np.median(pad[i:i + MED_W + 1]) for i in range(n)])
    padm = np.concatenate([med, np.zeros(n)])
    cs = np.concatenate([[0.0], np.cumsum(padm)])
    mean = (cs[n:2 * n] - cs[0:n]) / n                               # sum_{i=0}^{N-1} med_{n+i} / N
    return (U * mean) @ Vt


def adjust_pf(h, use_pi=True, seed=0):
    hc = np.asarray(h, float) - np.mean(h)
    return hc @ pi_matrix(len(hc), 1000 + seed) if use_pi else hc   # seed per jendela [PILIHAN KAMI]


def solve_box(P, b):
    if not np.any(P):                      # penerima merosot (P~ = 0): tak ada informasi
        return np.zeros(len(b))
    return lsq_linear(P, b, bounds=(0.0, 1.0), method="bvls", tol=1e-10).x


# ------------------------------------------------------------------ kode kunci (03, identik kedua rantai)
def encode_key(rng, n):
    K = rng.integers(0, 2, KEY_BITS)
    blocks = []
    for i in range(L_BLK):
        blk = K[i * BCH_K:(i + 1) * BCH_K]
        blk = np.concatenate([blk, np.zeros(BCH_K - len(blk), dtype=int)])
        blocks.append(np.array(_BCH.encode(galois.GF2(blk)), dtype=int))
    inter = np.concatenate(blocks).reshape(L_BLK, BCH_N).T.flatten()     # 03:117-118
    bits = np.zeros(2 * n, dtype=int)
    bits[:len(inter)] = inter
    return K, bits[:n], bits[n:], len(inter)


def bch_decode(bits):
    """De-interleave lalu BCH decode semua blok sekaligus (galois batch; blok gagal dibiarkan apa adanya)."""
    blocks = np.asarray(bits, dtype=int).reshape(BCH_N, L_BLK).T
    return np.array(_BCH.decode(galois.GF2(blocks)), dtype=int).reshape(-1)[:KEY_BITS]


def blocks_failed(hat, true):
    """Cacah blok BCH yang TIDAK terpulihkan. BCH(63,30) t=6 adalah dekoder jarak-terbatas dan d_min=13:
    blok pulih tepat bila galatnya <= 6 (lebih dari itu: gagal atau salah-koreksi ke codeword lain).
    Karena codeword benar diketahui, ini setara dengan decode+banding tetapi ~1000x lebih cepat.
    Kesetaraannya diuji di selftest terhadap galois.decode."""
    e = (np.asarray(hat) != np.asarray(true)).astype(int).reshape(BCH_N, L_BLK).sum(axis=0)
    return int(np.sum(e > 6))


# ------------------------------------------------------------------ satu kunci, satu penerima
def receive(chain, Prx, br, bi, PA, xr, xi, n_info, K):
    """Dekapsulasi + IR paper Sec. IV-G (sub-matriks prinsipal pada indeks tak-pasti, 06:75-92)."""
    n = len(br)
    if chain == "RE":
        rho = rho_auto(Prx, br, bi)
        if rho <= 0:
            est = np.zeros(2 * n); unc_idx = np.arange(0)
        else:
            x1, _, _ = admm_fft(Prx, br, rho)
            x2, _, _ = admm_fft(Prx, bi, rho)
            est = np.concatenate([x1, x2])
        dense = lambda row, idx: row[(idx[:, None] - idx[None, :]) % n]   # kernel -> sub-matriks
    else:
        est = np.concatenate([solve_box(Prx, br), solve_box(Prx, bi)])
        dense = lambda P, idx: P[np.ix_(idx, idx)]
    xtrue = np.concatenate([xr, xi])
    hard = np.rint(np.clip(est, 0, 1)).astype(int)
    pre = int(np.sum(hard[:n_info] != xtrue[:n_info]))
    unc = np.where(np.abs(est[:n_info] - 0.5) < EPS)[0]
    fail = blocks_failed(hard[:n_info], xtrue[:n_info])
    match_pre = fail == 0
    if len(unc) and not match_pre:
        # IR: indeks < n_info; di RE semua < n (567 < N) -> bagian real; di PF bisa melewati n
        fixed = hard.copy()
        for part, xp, bp in ((0, xr, br), (1, xi, bi)):
            idx = unc[(unc >= part * n) & (unc < (part + 1) * n)] - part * n
            if len(idx) == 0:
                continue
            bsub = dense(PA, idx) @ xp[idx]
            Psub = dense(Prx, idx)
            xs = lsq_linear(Psub, bsub, bounds=(0.0, 1.0), method="bvls").x if np.any(Psub) else np.zeros(len(idx))
            fixed[idx + part * n] = np.rint(xs).astype(int)
        fail = blocks_failed(fixed[:n_info], xtrue[:n_info])
    return dict(pre_err=pre, n_info=n_info, uncertain=int(len(unc)), blk_fail=fail,
                match=fail == 0, match_preIR=match_pre)


def ident_control(br, xr, xi, n_info, K):
    """P~ := c*I. Estimasi x = clip(b/c); c orakel (galat pra-BCH minimum)."""
    xtrue = np.concatenate([xr, xi])
    best = None
    for c in ID_SCALES:
        est = np.rint(np.clip(np.concatenate([br, np.zeros_like(br)]) / c, 0, 1)).astype(int)
        e = int(np.sum(est[:n_info] != xtrue[:n_info]))
        if best is None or e < best[0]:
            best = (e, est)
    fail = blocks_failed(best[1][:n_info], xtrue[:n_info])
    return dict(pre_err=best[0], n_info=n_info, uncertain=-1, blk_fail=fail,
                match=fail == 0, match_preIR=fail == 0)


# ------------------------------------------------------------------ varian
RE_VARIANTS = {
    "RE0_seperti_hidup": dict(ma=150, mode="same", use_pi=True),
    "RE1_pi_off":        dict(ma=150, mode="same", use_pi=False),   # ablasi paper Sec. V-D-3
    "RE2_tepi_off":      dict(ma=150, mode="valid", use_pi=True),   # ablasi tepi pad-nol MA
    "RE3_tanpa_ma":      dict(ma=1, mode="same", use_pi=True),
}
PF_VARIANTS = {
    "PF0_setia_paper": dict(use_pi=True),
    "PF1_pi_off":      dict(use_pi=False),                          # ablasi paper Sec. V-D-3
}


def donors(s, n, traces):
    """Jejak Alice dari sesi LAIN yang cukup panjang, dipotong ke n."""
    return {f"lain_{d}": traces[d][0][:n] for d in SESSIONS if d != s and len(traces[d][0]) >= n}


def run_RE(sessions, R, traces):
    rows = []
    for s in sessions:
        a, b = traces[s]
        for vn, v in RE_VARIANTS.items():
            t0 = time.time()
            proc = lambda h: equil_fft(adjust(h, v["ma"], v["mode"], v["use_pi"]))
            rowA = proc(a)
            n = len(rowA)
            n_raw = len(a)
            rx = {"bob": proc(b)}
            for L in LEVELS:
                rx[f"const_{L}"] = proc(np.full(n_raw, float(L)))
            for dn, dt in list(donors(s, n_raw, traces).items())[:4]:
                rx[dn] = proc(dt)
            mu, sd = float(np.mean(b)), float(np.std(b))
            for r in range(R):
                rng = np.random.default_rng(10007 * r + 7)              # [PILIHAN KAMI]
                K, xr, xi, n_info = encode_key(rng, n)
                br, bi = conv(rowA, xr.astype(float)), conv(rowA, xi.astype(float))
                rx_r = dict(rx)
                if r < 5:                                                 # imitasi: 5 deret per sesi
                    rx_r["imit"] = proc(np.rint(np.random.default_rng(99 + r).normal(mu, sd, n_raw)))
                for role, Prx in rx_r.items():
                    d = receive("RE", Prx, br, bi, rowA, xr, xi, n_info, K)
                    rows.append(dict(chain="RE", session=s, variant=vn, window=0, key=r, role=role, N=n, **d))
                rows.append(dict(chain="RE", session=s, variant=vn, window=0, key=r, role="ident", N=n,
                                 **ident_control(br, xr, xi, n_info, K)))
            print(f"RE {s:11s} {vn:18s} N={n:5d} {time.time()-t0:6.1f}s", flush=True)
    return rows


def run_PF(sessions, R, traces, max_windows):
    rows = []
    for s in sessions:
        a, b = traces[s]
        nw = min(len(a) // N_PF, max_windows)
        for vn, v in PF_VARIANTS.items():
            t0 = time.time()
            for w in range(nw):
                sl = slice(w * N_PF, (w + 1) * N_PF)
                proc = lambda h: equil_svd_paper(adjust_pf(h, v["use_pi"], seed=w))
                PA = proc(a[sl])
                rx = {"bob": proc(b[sl])}
                for L in LEVELS[:1]:                     # konstanta -> nol setelah centering; satu cukup
                    rx[f"const_{L}"] = np.zeros((N_PF, N_PF))
                mu, sd = float(np.mean(b[sl])), float(np.std(b[sl]))
                rx["imit"] = proc(np.rint(np.random.default_rng(99 + w).normal(mu, sd, N_PF)))
                o = [d for d in SESSIONS if d != s][w % 10]
                rx[f"lain_{o}"] = proc(traces[o][0][:N_PF])
                for r in range(R):
                    rng = np.random.default_rng(10007 * r + 31 * w + 7)
                    K, xr, xi, n_info = encode_key(rng, N_PF)
                    br, bi = PA @ xr, PA @ xi
                    for role, Prx in rx.items():
                        role_g = "lain" if role.startswith("lain_") else role
                        d = receive("PF", Prx, br, bi, PA, xr, xi, n_info, K)
                        rows.append(dict(chain="PF", session=s, variant=vn, window=w, key=r, role=role_g, N=N_PF, **d))
                    rows.append(dict(chain="PF", session=s, variant=vn, window=w, key=r, role="ident", N=N_PF,
                                     **ident_control(br, xr, xi, n_info, K)))
            print(f"PF {s:11s} {vn:16s} jendela={nw:3d} {time.time()-t0:6.1f}s", flush=True)
    return rows


# ------------------------------------------------------------------ gerbang hidup
def live_values(s):
    t = open(os.path.join(LOGDIR, f"No3_{s}_full.log")).read()
    pre = int(re.search(r"BMR Pre-BCH \(x.*?Total Kesalahan\s*:\s*(\d+)", t, re.S).group(1))
    unc = int(re.search(r"Bit uncertain.*?:\s*(\d+)/", t).group(1))
    rho = float(re.search(r"rho otomatis = ([0-9.]+)", t).group(1))
    corr = float(re.search(r"Korelasi S_A.S_B\s*:\s*([0-9.]+)", t).group(1))
    return pre, unc, "[SEMPURNA]" in t, rho, corr


def selftest():
    """Satu pemeriksaan: artefak run hidup terakhir (No3/output, IN_NLOS2_hcap) direproduksi byte demi byte
    dan rho log direproduksi; lalu dekapsulasi pada b_A hidup memulihkan kunci hidup."""
    O = BP.NO3_OUTPUT + "/"    # frozen: PTM/No3/output/ (one live No3 run; not shipped)
    a = pd.read_csv(f"{INPUT_DIR}/IN_NLOS2_hcap_alice.csv")["wlan_radio.signal_dbm"].values.astype(float)
    b = pd.read_csv(f"{INPUT_DIR}/IN_NLOS2_hcap_bob.csv")["wlan_radio.signal_dbm"].values.astype(float)
    SA = pd.read_csv(O + "01_Alice_Adjusted_RSSI.csv")["adjusted_rssi"].values
    SB = pd.read_csv(O + "EVAL_04_Bob_Adjusted_RSSI.csv")["adjusted_rssi"].values
    rowA_live = pd.read_csv(O + "02_Alice_Equilibrated_Matrix.csv")["first_row"].values
    assert np.abs(adjust(a) - SA).max() < 1e-8 and np.abs(adjust(b) - SB).max() < 1e-8
    assert np.abs(equil_fft(SA) - rowA_live).max() < 1e-8
    bA = pd.read_csv(O + "03_Alice_Encapsulated_Package_b_A.csv")
    xe = pd.read_csv(O + "03_Alice_Secret_Encoded_Key.csv")
    Ko = pd.read_csv(O + "03_Alice_Secret_Original_Key.csv")
    assert np.abs(conv(rowA_live, xe.Real.values.astype(float)) - bA.Real.values).max() < 1e-6
    rowB = equil_fft(SB)
    rho = rho_auto(rowB, bA.Real.values, bA.Imag.values)
    assert abs(rho - 50052610.9444) < 1e-3, rho
    K = np.concatenate([Ko.Real.values, Ko.Imag.values]).astype(int)
    d = receive("RE", rowB, bA.Real.values, bA.Imag.values, rowA_live, xe.Real.values.astype(int),
                xe.Imag.values.astype(int), 567, K)
    assert d["match"] and d["pre_err"] == 0, d
    # PF: tanpa derau, penerima dengan P~ identik harus pulih sempurna
    rng = np.random.default_rng(1)
    PA = equil_svd_paper(adjust_pf(a[:N_PF]))
    K2, xr, xi, n_info = encode_key(rng, N_PF)
    d2 = receive("PF", PA, PA @ xr, PA @ xi, PA, xr, xi, n_info, K2)
    assert d2["match"] and d2["pre_err"] == 0, d2
    # blocks_failed == decode+banding galois, pada 0..9 galat per blok
    for e in range(10):
        K3, xr3, xi3, n3 = encode_key(rng, N_PF)
        tr = np.concatenate([xr3, xi3])[:n3]
        hat = tr.copy().reshape(BCH_N, L_BLK)
        for j in range(L_BLK):
            hat[rng.choice(BCH_N, e, replace=False), j] ^= 1
        hat = hat.reshape(-1)
        assert (blocks_failed(hat, tr) == 0) == np.array_equal(bch_decode(hat), K3), e
    print("selftest OK: S_A,S_B,row,b_A byte-identik; rho log tereproduksi; kunci hidup pulih; PF tanpa derau pulih")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--R", type=int, default=20)
    ap.add_argument("--Rpf", type=int, default=3)
    ap.add_argument("--max_windows", type=int, default=24)
    ap.add_argument("--sessions", default=",".join(SESSIONS))
    ap.add_argument("--chain", default="RE,PF")
    ap.add_argument("--tag", default="")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    sessions = args.sessions.split(",")
    traces = {s: load(s) for s in SESSIONS}
    rows = []
    if "RE" in args.chain:
        rows += run_RE(sessions, args.R, traces)
    if "PF" in args.chain:
        rows += run_PF(sessions, args.Rpf, traces, args.max_windows)
    df = pd.DataFrame(rows)
    df["role_grp"] = df.role.where(~df.role.str.startswith("const_"), "const").where(
        ~df.role.str.startswith("lain_"), "lain")
    df.to_csv(os.path.join(HERE, f"no3_per_kunci{args.tag}.csv"), index=False)
    print("tersimpan", os.path.join(HERE, f"no3_per_kunci{args.tag}.csv"))


if __name__ == "__main__":
    main()
