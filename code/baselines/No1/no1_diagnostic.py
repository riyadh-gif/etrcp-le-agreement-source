"""
no1_diagnostic.py -- uji sumber-kesepakatan (naskah Sec. 7) pada reimplementasi MCQSG+Cascade [1]
===============================================================================================

GERBANG (lebih dulu, kriteria ditetapkan sebelum membaca probe): kondisi C0 harus mereproduksi
hasil/baseline_paramiko.csv (No1, kondisi full) pada KESEBELAS sesi: KDR awal sama persis
(|selisih| < 1e-9 %), panjang kunci sama, kecocokan kunci pasca-Cascade sama.

Kondisi (ablasi):
  C0 live         wavelet lokal + pertukaran koreksi MCQSG (posA/LA, posB/LB) + Cascade
  C1 exch_off     pertukaran koreksi MCQSG dimatikan di kedua sisi (satu-satunya langkah pra-
                  kuantisasi yang memindahkan informasi antar-node; ia publik)
  C2 wav_off      wavelet dimatikan di kedua sisi (ablasi paper [1] Sec. 5.2.1, Fig. 13)
  C3 both_off
Peran (semua dibandingkan dengan kunci awal Alice, dan dengan kunci Bob = kunci akhir):
  bob        jejak Bob sendiri, prosedur Bob
  const_L    TANPA sampel kanal: jejak diganti konstanta L dBm (grid naskah), memegang posA/LA
             publik, menjalankan prosedur Bob (koreksi + ambang lokal + Gray)
  ident      konstanta TANPA koreksi publik -> semua sampel satu interval. Catatan: konstanta jatuh
             ke kode '101' (tanpa wavelet) atau ke kode acak akibat riak numerik rekonstruksi wavelet
             (~1e-14 dB), jadi peran ini BUKAN kontrol yang stabil; dilaporkan apa adanya.
  modal      kontrol identitas yang dipakai: setiap simbol = '010' (interval tengah mean+-alpha*std,
             interval yang paling berpenghuni menurut konstruksi). Padanan "rank string paling
             sering" naskah P131. Tanpa kanal, tanpa transkrip.            [PILIHAN KAMI]
  shuffle    lantai peluang: jejak Bob diacak urutannya (20 permutasi, seed tetap = PILIHAN KAMI),
             sebaran marginal tetap, keselarasan waktu dengan kanal Alice hilang
  eve        jejak Eve sendiri (berkas eve_alice, konvensi pipeline utama, dipotong per indeks),
             prosedur Bob. Tafsir dibatasi seperti naskah P174.
Unit = sesi. "Di atas peluang" per sesi: KDR Bob < minimum KDR 20 permutasi (p empiris < 1/21).

Keluaran: hasil/baseline_r2/No1/{no1_gerbang.csv, no1_per_sesi.csv, no1_transkrip.csv}
Pakai:    python3 hasil/baseline_r2/No1/no1_diagnostic.py [--sessions ...] [--no-rank]
"""
import argparse
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import no1_replica as R  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import baselines_paths as BP
IJIES = BP.IJIES   # frozen: the IJIES project directory
LIVE_CSV = os.path.join(IJIES, "hasil", "baseline_paramiko.csv")
FILES = os.path.join(IJIES, "files")
EVE = {
    "AULIA_S1": "RSSI_EVE/AULIA/Alice/skenario1_aul_eve_alice.csv",
    "AULIA_S2": "RSSI_EVE/AULIA/Alice/skenario2_aul_eve_alice.csv",
    "AULIA_S3": "RSSI_EVE/AULIA/Alice/skenario3_aul_eve_alice.csv",
    "MITA_S1": "RSSI_EVE/MITA/Alice/skenario1_mita_eve_alice.csv",
    "MITA_S2": "RSSI_EVE/MITA/Alice/skenario2_mita_eve_alice.csv",
    "MITA_S3": "RSSI_EVE/MITA/Alice/skenario3_mita_eve_alice.csv",
    "MITA_S4": "RSSI_EVE/MITA/Alice/skenario4_mita_eve_alice.csv",
    "IN_LAB1": "indoor/LOS_LAB1/Eve/LAB1_eve_alice.csv",
    "IN_KORIDOR": "indoor/LOS_Koridor/Eve/Koridor_eve_alice.csv",
    "IN_NLOS1": "indoor/NLOS_1Tembok/Eve/1Tembok_eve_alice.csv",
    "IN_NLOS2": "indoor/NLOS_2Tembok/Eve/2Tembok_eve_alice.csv",
}
CONDS = {"C0_live": (True, True), "C1_exch_off": (True, False),
         "C2_wav_off": (False, True), "C3_both_off": (False, False)}
N_SHUF = 20


def eve_trace(s, n):
    df = pd.read_csv(os.path.join(FILES, EVE[s]))
    col = "wlan_radio.signal_dbm" if "wlan_radio.signal_dbm" in df else "radiotap.dbm_antsignal"
    x = pd.to_numeric(df[col], errors="coerce").dropna().values.astype(float)
    return x[:n]


def gf2_rank(rows, n):
    """Rank GF(2) persamaan paritas (baris = himpunan indeks) lewat basis ber-pivot bit terendah."""
    basis = {}
    for idx in rows:
        v = 0
        for i in idx:
            v ^= 1 << i
        while v:
            p = v & -v
            if p in basis:
                v ^= basis[p]
            else:
                basis[p] = v
                break
    return len(basis)


def role_key(trace, posA, LA, use_wav, use_exch):
    h = R.wavelet(trace) if use_wav else np.asarray(trace, float)
    kb, _, _ = R.bob_side(h, posA if use_exch else [], LA if use_exch else [], use_exch)
    return kb


def run(sessions, do_rank):
    live = pd.read_csv(LIVE_CSV)
    live = live[(live.baseline == "No1") & (live.condition == "full")].set_index("scenario")
    gate, rows, trans = [], [], []
    for s in sessions:
        t0 = time.time()
        a, b = R.load(s, "full")
        n = len(a)
        for cname, (uw, ux) in CONDS.items():
            res = R.mcqsg_pair(a, b, uw, ux)
            ka, kb = res["ka"], res["kb"]
            rec, tr = R.cascade(ka, kb)
            post = R.kdr(rec, kb)
            if cname == "C0_live":
                L = live.loc[s]
                gate.append(dict(session=s, live_kdr_pre=L.kdr_pre_pct, rep_kdr_pre=R.kdr(ka, kb),
                                 live_bits=int(L.key_bits_pre_ec), rep_bits=min(len(ka), len(kb)),
                                 live_match=bool(L.keys_match), rep_match=(post == 0.0),
                                 live_kdr_post=L.kdr_post_pct, rep_kdr_post=post))
                gate[-1]["gate_pass"] = bool(abs(gate[-1]["live_kdr_pre"] - gate[-1]["rep_kdr_pre"]) < 1e-9
                                             and gate[-1]["live_bits"] == gate[-1]["rep_bits"]
                                             and gate[-1]["live_match"] == gate[-1]["rep_match"])
                if do_rank:
                    rk = gf2_rank([idx for idx, _ in tr], len(kb))
                    trans.append(dict(session=s, key_bits=len(kb), parities=len(tr), gf2_rank=rk,
                                      residual_bits_upper=len(kb) - rk,
                                      posA=len(res["posA"]), posB=len(res["posB"])))
            keys = {"bob": kb}
            for Lv in R.LEVELS:
                keys[f"const_{Lv}"] = role_key(np.full(n, float(Lv)), res["posA"], res["LA"], uw, ux)
            keys["ident"] = role_key(np.full(n, -50.0), [], [], uw, False)
            keys["eve"] = role_key(eve_trace(s, n), res["posA"], res["LA"], uw, ux)
            keys["modal"] = "010" * (len(ka) // 3)   # interval tengah (mean +- alpha*std), tanpa kanal/transkrip
            sym = [ka[i:i + 3] for i in range(0, len(ka), 3)]
            top_sym_share = max(sym.count(c) for c in set(sym)) / len(sym)
            rng = np.random.default_rng(12345)                           # [PILIHAN KAMI]
            shuf = [R.kdr(ka, role_key(rng.permutation(b), res["posA"], res["LA"], uw, ux))
                    for _ in range(N_SHUF)]
            base = dict(session=s, condition=cname, bits=min(len(ka), len(kb)),
                        cascade_kdr_post=post, cascade_match=(post == 0.0),
                        shuffle_kdr_mean=float(np.mean(shuf)), shuffle_kdr_min=float(np.min(shuf)),
                        shuffle_kdr_max=float(np.max(shuf)), alice_top_symbol_share=top_sym_share)
            for role, k in keys.items():
                rows.append(dict(base, role=role, kdr_vs_alice=R.kdr(ka, k), kdr_vs_bobkey=R.kdr(kb, k)))
        print(f"{s:11s} {time.time()-t0:6.1f}s", flush=True)
    return pd.DataFrame(gate), pd.DataFrame(rows), pd.DataFrame(trans)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", default=",".join(R.SESSIONS))
    ap.add_argument("--no-rank", action="store_true")
    args = ap.parse_args()
    gate, per, trans = run(args.sessions.split(","), not args.no_rank)
    gate.to_csv(os.path.join(HERE, "no1_gerbang.csv"), index=False)
    per.to_csv(os.path.join(HERE, "no1_per_sesi.csv"), index=False)
    if len(trans):
        trans.to_csv(os.path.join(HERE, "no1_transkrip.csv"), index=False)
    pd.set_option("display.width", 250)
    print("\nGERBANG\n" + gate.to_string(index=False))
    if not gate.gate_pass.all():
        print("\n!! GERBANG GAGAL -- probe di bawah TIDAK boleh dibaca")
    piv = per.pivot_table(index=["condition", "role"], columns="session", values="kdr_vs_alice")
    print("\nKDR vs kunci awal Alice (%)\n" + piv.round(1).to_string())
    sh = per.drop_duplicates(["condition", "session"]).pivot_table(
        index="condition", columns="session", values="shuffle_kdr_min")
    print("\nLantai peluang: KDR minimum 20 permutasi (%)\n" + sh.round(1).to_string())
    if len(trans):
        print("\nTRANSKRIP CASCADE (C0)\n" + trans.to_string(index=False))


if __name__ == "__main__":
    main()
