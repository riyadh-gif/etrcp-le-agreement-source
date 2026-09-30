"""
no4_diagnostic.py -- uji sumber-kesepakatan (naskah Sec. 7) pada reimplementasi Kalman+TRCP+BCH (No4, [7])
=========================================================================================================

GERBANG (lebih dulu; kriteria ditetapkan sebelum probe dibaca): kondisi D0 harus mereproduksi
hasil/baseline_paramiko.csv (No4, full) di KESEBELAS sesi: panjang kunci mentah sama dan KDR pra-BCH
sama (|selisih| < 1e-9 %), plus kunci pasca-BCH Bob = kunci Alice (live: keys_match=True).

Kondisi:
  D0 live       Kalman (lokal) + TRCP (ambang lokal) + pertukaran indeks publik + BCH(31,6,7)
  D1 kalman_off Kalman dimatikan di kedua sisi ([7] tidak memuat Kalman)
Tidak ada langkah bersama sebelum kuantisasi yang bisa diablasi: Kalman dan ambang mu+-k*sigma
dihitung tiap node dari jejaknya sendiri. BCH diablasi dengan membaca kesepakatan PRA- dan PASCA-BCH.

Peran (pra-BCH: dibandingkan dengan kunci mentah Alice; pasca-BCH: kunci akhir = kunci Alice):
  bob       jejak sendiri, prosedur Bob, daftar indeks cocok publik
  const_L   TANPA kanal: konstanta L dBm lewat prosedur yang sama (TRCP pada konstanta tidak
            menghasilkan ekskursi berpanjang <= l_max, jadi kunci mentahnya kosong)
  modal     TANPA kanal: pada tiap indeks cocok publik mengajukan simbol 5-bit paling sering di
            spesifikasi (R1=0, panjang L_min=2 -> '01100') -- padanan "rank string paling sering"
            di naskah P131                                                    [PILIHAN KAMI]
  shuffle   lantai peluang: jejak Bob diacak (20 permutasi, seed tetap = PILIHAN KAMI)
  eve       jejak Eve sendiri (eve_alice, konvensi pipeline utama, dipotong per indeks)
Pasca-BCH: setiap peran menerapkan dekode Bob terhadap paritas publik Alice pada kunci mentahnya
sendiri (kunci kosong -> dipad nol). Peran yang cocok pasca-BCH tanpa kanal membuktikan kesepakatan
akhir berasal dari transkrip, bukan dari kanal.

Keluaran: hasil/baseline_r2/No4/{no4_gerbang.csv, no4_per_sesi.csv}
Pakai:    python3 hasil/baseline_r2/No4/no4_diagnostic.py
"""
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import no4_replica as R  # noqa: E402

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
N_SHUF = 20
MODAL = "0" + R.map_Q1[R.L_min]   # '01100'


def eve_trace(s, n):
    df = pd.read_csv(os.path.join(FILES, EVE[s]))
    col = "wlan_radio.signal_dbm" if "wlan_radio.signal_dbm" in df else "radiotap.dbm_antsignal"
    return pd.to_numeric(df[col], errors="coerce").dropna().values.astype(float)[:n]


def kdr_ref(ref, x):
    """KDR terhadap kunci acuan, definisi driver hidup (selisih panjang dihitung salah)."""
    if not x:
        return float("nan")
    return R.kdr_live(ref, x)


def main():
    live = pd.read_csv(LIVE_CSV)
    live = live[(live.baseline == "No4") & (live.condition == "full")].set_index("scenario")
    gate, rows = [], []
    for s in R.SESSIONS:
        a, b = R.load(s, "full")
        n = len(a)
        for cname, use_k in (("D0_live", True), ("D1_kalman_off", False)):
            res = R.session(a, b, use_kalman=use_k)
            ka, kb, matched = res["ka"], res["kb"], res["matched"]
            parity, _ = R.bch_encode_all(R.pad6(ka))
            kb_post = R.bch_decode_with_parity(kb, parity, 5 * len(matched))
            if cname == "D0_live":
                L = live.loc[s]
                g = dict(session=s, live_bits=int(L.key_bits_pre_ec), rep_bits=len(ka),
                         live_kdr_pre=L.kdr_pre_pct, rep_kdr_pre=R.kdr_live(ka, kb),
                         live_match=bool(L.keys_match), rep_match_post=(kb_post == ka),
                         parity_bits_public=len(parity))
                g["gate_pass"] = bool(g["live_bits"] == g["rep_bits"]
                                      and abs(g["live_kdr_pre"] - g["rep_kdr_pre"]) < 1e-9
                                      and g["live_match"] == g["rep_match_post"])
                gate.append(g)
            keys = {"bob": kb}
            for Lv in R.LEVELS:
                keys[f"const_{Lv}"] = R.role_key(np.full(n, float(Lv)), matched, use_k)
            keys["modal"] = MODAL * len(matched)
            keys["eve"] = R.role_key(eve_trace(s, n), matched, use_k)
            rng = np.random.default_rng(12345)                       # [PILIHAN KAMI]
            shuf_keys = [R.role_key(rng.permutation(b), matched, use_k) for _ in range(N_SHUF)]
            shuf = [kdr_ref(ka, k) for k in shuf_keys]
            shuf_post = [R.bch_decode_with_parity(k, parity, 5 * len(matched)) == ka for k in shuf_keys]
            base = dict(session=s, condition=cname, alice_bits=len(ka), matched=len(matched),
                        parity_bits_public=len(parity),
                        shuffle_kdr_mean=float(np.nanmean(shuf)), shuffle_kdr_min=float(np.nanmin(shuf)),
                        shuffle_post_match_frac=float(np.mean(shuf_post)))
            for role, k in keys.items():
                rows.append(dict(base, role=role, own_bits=len(k), kdr_pre=kdr_ref(ka, k),
                                 post_bch_match=(R.bch_decode_with_parity(k, parity, 5 * len(matched)) == ka)))
        print(s, flush=True)
    gate, per = pd.DataFrame(gate), pd.DataFrame(rows)
    gate.to_csv(os.path.join(HERE, "no4_gerbang.csv"), index=False)
    per.to_csv(os.path.join(HERE, "no4_per_sesi.csv"), index=False)
    pd.set_option("display.width", 250)
    print("\nGERBANG\n" + gate.to_string(index=False))
    if not gate.gate_pass.all():
        print("\n!! GERBANG GAGAL -- probe di bawah TIDAK boleh dibaca")
    print("\nKDR pra-BCH vs kunci mentah Alice (%)\n" +
          per.pivot_table(index=["condition", "role"], columns="session", values="kdr_pre").round(1).to_string())
    print("\nCocok pasca-BCH (1 = kunci Alice diperoleh)\n" +
          per.pivot_table(index=["condition", "role"], columns="session", values="post_bch_match").to_string())
    print("\nLantai peluang (min KDR 20 permutasi, %)\n" +
          per.drop_duplicates(["condition", "session"]).pivot_table(
              index="condition", columns="session", values="shuffle_kdr_min").round(1).to_string())


if __name__ == "__main__":
    main()
