"""
no1_replica.py -- replika luring reimplementasi MCQSG + Cascade (Lin dkk. 2020, ref. [1] naskah)
===============================================================================================

Kode algoritma TIDAK disalin ulang: kelas asli diimpor apa adanya dari ../No1 (dibaca saja):
  wavelet_shrinkage.Lin2020WaveletShrinkage      (sym4, rigrsure, soft)       No1 mtime 2026-03-28
  mcqsg_alice.MCQSG_Processor  (N=2, alpha=0.5, sigma=0.9)                     No1 mtime 2026-03-28
  mcqsg_bob.MCQSG_Processor    (salinan lokal skrip yang dijalankan di Bob)    No1 mtime 2026-03-28
  cascade_alice.CascadeAlice   (8 lintasan, blok 4..512, seed 42+pass)         No1 mtime 2026-02-22
Yang ditulis di sini hanya "lem" yang menggantikan soket:
  - urutan panggilan mengikuti mcqsg_alice.py:__main__ dan mcqsg_bob.py:__main__ baris demi baris;
  - FakeConn menggantikan soket Cascade: menjawab paritas dari kunci awal Bob, seperti
    cascade_bob.py (hanya ada di mesin Bob; yang diketahui dari driver: "cascade_bob.py TIDAK
    mengubah kunci Bob", tools/rerun_baselines_hcap.py). Setiap (indeks, paritas) dicatat
    sebagai transkrip publik.
Kecocokan dengan run hidup diuji oleh gerbang (no1_diagnostic.py), bukan diasumsikan.
"""
import importlib.util
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import baselines_paths as BP
NO1 = BP.NO1_ORIG              # frozen: PTM/No1 (the four imported modules are shipped in No1/orig/)
INPUT_DIR = BP.HCAP_FILTERED   # frozen: PTM/No1/files/hcap_filtered

SESSIONS = ["AULIA_S1", "AULIA_S2", "AULIA_S3", "MITA_S1", "MITA_S2", "MITA_S3",
            "MITA_S4", "IN_LAB1", "IN_KORIDOR", "IN_NLOS1", "IN_NLOS2"]
LEVELS = [-16, -30, -40, -50, -60, -75]      # grid naskah P205


def _load(name):
    spec = importlib.util.spec_from_file_location(f"no1_{name}", f"{NO1}/{name}.py")
    mod = importlib.util.module_from_spec(spec)
    cwd = os.getcwd()
    os.chdir(NO1)               # load_dotenv() di modul membaca .env relatif cwd; tanpa efek lain
    try:
        spec.loader.exec_module(mod)
    finally:
        os.chdir(cwd)
    return mod


W = _load("wavelet_shrinkage")
MA = _load("mcqsg_alice")
MB = _load("mcqsg_bob")
CA = _load("cascade_alice")


def load(session, cond="full"):
    a = pd.read_csv(f"{INPUT_DIR}/{session}_{cond}_alice.csv")["wlan_radio.signal_dbm"].values
    b = pd.read_csv(f"{INPUT_DIR}/{session}_{cond}_bob.csv")["wlan_radio.signal_dbm"].values
    return a.astype(float), b.astype(float)


def wavelet(x):
    """wavelet_shrinkage.py __main__: proses, lalu tulis CSV -> dibaca ulang (header=None)."""
    y = W.Lin2020WaveletShrinkage("sym4").process_signal(np.asarray(x, dtype=float))
    # Round-trip teks CSV seperti run hidup (to_csv -> read_csv), agar bit-identik.
    return pd.read_csv(pd.io.common.StringIO(pd.DataFrame(y).to_csv(index=False, header=False)),
                       header=None).iloc[:, 0].values.astype(float)


def alice_phase1(ha, use_exchange=True):
    """mcqsg_alice.py:__main__ bagian sebelum soket. Mengembalikan (proc, posA, LA)."""
    p = MA.MCQSG_Processor(N=2, alpha=0.5, sigma=0.9)
    p.step1_divide_intervals(ha)
    p.step2_calculate_guard_bands(ha)
    posA, LA = p.step3_generate_correction_info(ha)
    if not use_exchange:
        posA, LA = [], []
    return p, posA, LA


def bob_side(hb, posA, LA, use_exchange=True):
    """mcqsg_bob.py:__main__: koreksi dengan (posA, LA), hitung ulang, kirim (posB, LB), kuantisasi."""
    p = MB.MCQSG_Processor(N=2, alpha=0.5, sigma=0.9)
    corrected = p.apply_remote_correction(hb, posA, LA)
    p.step1_divide_intervals(corrected)
    p.step2_calculate_guard_bands(corrected)
    posB, LB = p.step3_generate_correction_info(corrected)
    if not use_exchange:
        posB, LB = [], []
    return "".join(p.step4_quantize_gray(corrected)), posB, LB


def alice_phase2(p, ha, posB, LB):
    corrected = p.apply_remote_correction(ha, posB, LB)
    p.step1_divide_intervals(corrected)
    p.step2_calculate_guard_bands(corrected)
    return "".join(p.step4_quantize_gray(corrected))


def mcqsg_pair(a_raw, b_raw, use_wavelet=True, use_exchange=True):
    ha = wavelet(a_raw) if use_wavelet else np.asarray(a_raw, float)
    hb = wavelet(b_raw) if use_wavelet else np.asarray(b_raw, float)
    p, posA, LA = alice_phase1(ha, use_exchange)
    kb, posB, LB = bob_side(hb, posA, LA, use_exchange)
    ka = alice_phase2(p, ha, posB, LB)
    return dict(ha=ha, hb=hb, ka=ka, kb=kb, posA=posA, LA=LA, posB=posB, LB=LB)


class FakeConn:
    """Pengganti soket untuk CascadeAlice: menjawab paritas dari kunci Bob dan mencatat transkrip."""

    def __init__(self, bob_key):
        self.kb = np.array([int(c) for c in bob_key], dtype=np.int8)
        self.out = b""
        self.transcript = []

    def sendall(self, data):
        req = json.loads(data.decode())
        if req.get("type") == "parity_check":
            par = int(self.kb[req["indices"]].sum() % 2)
            self.transcript.append((req["indices"], par))
            self.out = json.dumps({"parity": par}).encode()

    def recv(self, n):
        chunk, self.out = self.out[:n], self.out[n:]
        return chunk


PASSES = [(4, "Pass 1"), (8, "Pass 2"), (16, "Pass 3"), (32, "Pass 4"),
          (64, "Pass 5"), (128, "Pass 6"), (256, "Pass 7"), (512, "Pass 8")]  # cascade_alice.py:98


def cascade(ka, kb):
    """cascade_alice.py:__main__ dengan FakeConn. Mengembalikan (kunci Alice terekonsiliasi, transkrip)."""
    n = min(len(ka), len(kb))
    alice = CA.CascadeAlice(ka[:n])
    conn = FakeConn(kb[:n])
    for i, (bsz, _) in enumerate(PASSES):
        alice.reconcile(conn, bsz, i + 1)
    return "".join(map(str, alice.key)), conn.transcript


def kdr(x, y):
    n = min(len(x), len(y))
    if n == 0:
        return float("nan")
    return 100.0 * sum(c != d for c, d in zip(x[:n], y[:n])) / n
