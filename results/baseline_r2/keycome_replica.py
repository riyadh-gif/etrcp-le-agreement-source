"""
keycome_replica.py -- replika luring reimplementasi KeyCome [5] (Du dkk., IEEE TMC 2024)
=========================================================================================

Tujuan: menjalankan uji sumber-kesepakatan naskah (Sec. 7) pada baseline pihak ketiga.
Tidak ada soket, tidak ada SSH, tidak ada tulisan di luar hasil/baseline_r2/.

Asal tiap tahap
---------------
Sisi Alice, DISALIN dari arsip/baselines/keycome_du2024 (identik dengan ../No3/, yang
dijalankan pada run hidup hasil/baseline_paramiko.csv):
  skg_preprocessing.py:17-40      MA(150), np.convolve(..., mode='same')      [PILIHAN KAMI]
  01_Alice_Distribution_Adjustment.py:28-41   centering, Pi = seed(42) N(0,1)^{NxN}, S = Hc @ Pi
  02_Alice_CSI_Obfuscation_Matrix.py:36-60    equilibrasi via FFT: medfilt 7 + mean 7 pada |eig|
  03_Alice_Key_Encoding_and_Encapsulation.py:88-150  K_A 256 bit, BCH(63,30) blok, interleave,
                                                   pad ke 2N, b = ifft(fft(row) * fft(x)).real
Sisi Bob (04_Bob_Preparation.py, 05_Bob_Key_Deobfuscation.py) HANYA ada di mesin Bob dan
tidak dibaca (larangan SSH). Disusun ulang dari paper [5] Sec. IV-F (box-constrained least
squares, ADMM, pembulatan, BCH decode) dan dari keluaran log hidup
(hasil/logs/baseline_paramiko/No3_*_full.log: "rho otomatis", "Bit uncertain (|x-0.5|<0.05)").
Kecocokannya dengan run hidup diuji oleh gerbang (keycome_gate.py), bukan diasumsikan.

Pilihan kami yang bukan dari paper ditandai [PILIHAN KAMI] di bawah.
"""
import os
import numpy as np
import pandas as pd
import galois
from scipy.signal import medfilt
from scipy.ndimage import uniform_filter1d

PTM = "<ALICE_HOME>/secret-key-generation-collection/magisterSeries/2026/PTM"
INPUT_DIR = f"{PTM}/No3/files/hcap_filtered"      # masukan run hidup (dibaca saja)

MA_WINDOW = 150            # [PILIHAN KAMI] paper [5] tidak memuat smoothing
PI_SEED = 42               # [PILIHAN KAMI] paper: "a random seed" dibagi lewat probe packet
MEDIAN_WINDOW = 7          # paper Sec. IV-E: "w ... set to 7 by default"
MEAN_WINDOW = 7            # [PILIHAN KAMI] paper tidak menyebut lebar filter rerata
BCH_N, BCH_K = 63, 30      # paper Sec. V-D-2: BCH(63, 30), key 256, block 32
KEY_M = 128                # 2M = 256 bit (paper Sec. V-C)
EPS_UNCERTAIN = 0.05       # paper Sec. IV-G: epsilon = 0.05
ADMM_MAXIT = 200           # dari log hidup ("Iterasi 50/200")
ADMM_TOL = 1e-5            # [PILIHAN KAMI]

SESSIONS = ["AULIA_S1", "AULIA_S2", "AULIA_S3", "MITA_S1", "MITA_S2", "MITA_S3",
            "MITA_S4", "IN_LAB1", "IN_KORIDOR", "IN_NLOS1", "IN_NLOS2"]
LEVELS = [-16, -30, -40, -50, -60, -75]   # grid dBm yang sama dengan naskah P205

_BCH = galois.BCH(BCH_N, BCH_K)
_PI_CACHE = {}


def load(session, cond="full"):
    a = pd.read_csv(f"{INPUT_DIR}/{session}_{cond}_alice.csv")["wlan_radio.signal_dbm"].values
    b = pd.read_csv(f"{INPUT_DIR}/{session}_{cond}_bob.csv")["wlan_radio.signal_dbm"].values
    return a, b


def pi_matrix(n, seed=PI_SEED):
    """Pi persis seperti 01_Alice_Distribution_Adjustment.py:39-40 (RNG global numpy)."""
    key = (n, seed)
    if key not in _PI_CACHE:
        _PI_CACHE.clear()
        np.random.seed(seed)
        _PI_CACHE[key] = np.random.normal(0, 1, (n, n))
    return _PI_CACHE[key]


def smooth(h, ma=MA_WINDOW, mode="same"):
    """skg_preprocessing.preprocess_rssi; mode='valid' dan ma=1 adalah varian ablasi."""
    h = np.asarray(h, dtype=float)
    if ma <= 1:
        return h
    k = np.ones(ma) / ma
    return np.convolve(h, k, mode=mode)


def adjusted(h, ma=MA_WINDOW, mode="same", use_pi=True, n_out=None):
    """Tahap 01 (Distribution Adjustment). use_pi=False = ablasi paper Sec. V-D-3 (Pi := I)."""
    hs = smooth(h, ma, mode)
    if n_out is not None:
        hs = hs[:n_out]
    hc = hs - hs.mean()
    if not use_pi:
        return hc
    return hc @ pi_matrix(len(hc))


def equilibrated_row(s):
    """Tahap 02, disalin baris demi baris."""
    first_col = np.concatenate(([s[0]], s[-1:0:-1]))
    eig = np.fft.fft(first_col)
    sv_tilde = uniform_filter1d(medfilt(np.abs(eig), kernel_size=MEDIAN_WINDOW),
                                size=MEAN_WINDOW, mode="constant", cval=0.0)
    fct = np.real(np.fft.ifft(sv_tilde * np.exp(1j * np.angle(eig))))
    return np.concatenate(([fct[0]], fct[-1:0:-1]))


def encode_key(n, rng):
    """Tahap 03 langkah 2: K_A, BCH, interleave, pad. Mengembalikan (K_A, bits_real, bits_imag)."""
    K = np.concatenate([rng.integers(0, 2, KEY_M), rng.integers(0, 2, KEY_M)])
    L = int(np.ceil(2 * KEY_M / BCH_K))
    blocks = []
    for i in range(L):
        blk = K[i * BCH_K:(i + 1) * BCH_K]
        if len(blk) < BCH_K:
            blk = np.concatenate([blk, np.zeros(BCH_K - len(blk), dtype=int)])
        blocks.append(np.array(_BCH.encode(galois.GF2(blk)), dtype=int))
    inter = np.concatenate(blocks).reshape(L, BCH_N).T.flatten()
    bits = np.zeros(2 * n, dtype=int)
    bits[:len(inter)] = inter
    return K, bits[:n], bits[n:], len(inter), L


def encapsulate(row, xr, xi):
    """Tahap 03 langkah 3: b = P~ x via konvolusi sirkular FFT (real dan imag terpisah)."""
    R = np.fft.fft(row)
    br = np.real(np.fft.ifft(R * np.fft.fft(xr.astype(float))))
    bi = np.real(np.fft.ifft(R * np.fft.fft(xi.astype(float))))
    return br, bi


def rho_auto(row):
    """[REKONSTRUKSI] rho otomatis. Rumus dipilih yang mereproduksi angka log hidup; lihat gerbang."""
    return float(np.mean(np.abs(np.fft.fft(row)) ** 2))


def admm_box_ls(row, b, rho=None):
    """min ||C x - b||^2  s.t. 0 <= x <= 1, C circulant (paper Eq. 11-16), domain FFT."""
    R = np.fft.fft(row)
    if rho is None:
        rho = rho_auto(row)
    Ctb = np.conj(R) * np.fft.fft(b)
    den = np.abs(R) ** 2 + rho
    z = np.full(len(b), 0.5)
    u = np.zeros(len(b))
    it = 0
    for it in range(1, ADMM_MAXIT + 1):
        x = np.real(np.fft.ifft((Ctb + rho * np.fft.fft(z - u)) / den))
        z_new = np.clip(x + u, 0.0, 1.0)
        u = u + x - z_new
        r = np.linalg.norm(x - z_new) / np.sqrt(len(x))
        s = np.linalg.norm(z_new - z) / np.sqrt(len(x))
        z = z_new
        if r < ADMM_TOL and s < ADMM_TOL:
            break
    return x, z, it


def bch_decode(bits567, L):
    """De-interleave lalu BCH decode per blok (kebalikan tahap 03)."""
    blocks = np.asarray(bits567, dtype=int).reshape(BCH_N, L).T
    out, ok = [], True
    for blk in blocks:
        try:
            m = _BCH.decode(galois.GF2(blk))
        except Exception:
            m, ok = galois.GF2(blk[:BCH_K]), False
        out.append(np.array(m, dtype=int)[:BCH_K])
    return np.concatenate(out)[:2 * KEY_M], ok


def decapsulate(row_rx, br, bi, n_info, L):
    """Tahap 05 (rekonstruksi): ADMM per bagian real/imag, pembulatan, BCH decode."""
    xr, zr, it_r = admm_box_ls(row_rx, br)
    xi, zi, it_i = admm_box_ls(row_rx, bi)
    est = np.concatenate([np.rint(zr), np.rint(zi)]).astype(int)
    unc = int(np.sum(np.abs(zr[:n_info] - 0.5) < EPS_UNCERTAIN))
    K_hat, ok = bch_decode(est[:n_info], L)
    return est, K_hat, unc, max(it_r, it_i)


def run_round(row_A, row_rx, rng):
    """Satu sesi kunci: Alice mengenkapsulasi kunci acak, penerima (siapa pun) membuka."""
    n = len(row_A)
    K, xr, xi, n_info, L = encode_key(n, rng)
    br, bi = encapsulate(row_A, xr, xi)
    est, K_hat, unc, it = decapsulate(row_rx, br, bi, n_info, L)
    pre = int(np.sum(est[:n_info] != xr[:n_info]))
    return dict(pre_err=pre, n_info=n_info, uncertain=unc, key_err=int(np.sum(K_hat != K)),
                match=bool(np.array_equal(K_hat, K)), iters=it)
