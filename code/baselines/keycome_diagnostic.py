"""
keycome_diagnostic.py -- uji sumber-kesepakatan (naskah Sec. 7) pada reimplementasi KeyCome [5]
===============================================================================================

Urutan kerja (gerbang dulu, baru hasil):
  1. GERBANG: kondisi V0 (reimplementasi seperti dijalankan hidup) harus mereproduksi run hidup
     per sesi (hasil/logs/baseline_paramiko/No3_<S>_full.log). Kriteria ditetapkan sebelum hasil
     penyerang dibaca: pada tiap sesi, Bob-replika cocok kunci pada SEMUA R kunci, dan median
     galat pra-BCH berselisih <= 2 bit dari angka log hidup.
  2. Tiga probe pada lima kondisi:
       V0 live       : MA(150,'same') + Pi                     (reimplementasi seperti dijalankan)
       V1 Pi off     : MA(150,'same'), Pi := I                 (ablasi paper [5] Sec. V-D-3)
       V2 edge off   : MA(150,'valid') + Pi                    (ablasi tepi zero-padding MA)
       V3 no MA      : tanpa MA + Pi                           (sesuai spesifikasi paper [5])
       V4 edge+Pi off: MA(150,'valid'), Pi := I
     Peran:
       bob     : jejak Bob sendiri
       const_L : TANPA sampel kanal; memegang Pi, b_A, spesifikasi; mengganti jejak dengan
                 konstanta L dBm, L di grid naskah {-16,-30,-40,-50,-60,-75}, menjalankan
                 dekapsulasi Bob apa adanya
       imit    : penyerang imitasi paper [5] Sec. V-K-1: deret sintetis Gauss i.i.d. dengan
                 rerata/simpangan jejak Bob, lewat pemrosesan yang sama        [parameter: PILIHAN KAMI]
       ident   : kontrol identitas: P~ := c*I (tanpa kanal, tanpa Pi), skala c dipilih
                 ORAKEL dari 25 nilai log-spasi (menguntungkan kontrol)       [PILIHAN KAMI]
  Unit = sesi. R kunci acak per sesi (seed tetap, PILIHAN KAMI) hanya untuk rerata dalam sesi.

Keluaran: hasil/baseline_r2/keycome_per_kunci.csv, keycome_per_sesi.csv, keycome_gerbang.csv,
          keycome_mekanisme.csv
Pakai:    python3 hasil/baseline_r2/keycome_diagnostic.py [--R 10] [--sessions AULIA_S1,...]
"""
import argparse
import os
import re
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import keycome_replica as K  # noqa: E402

import baselines_paths as BP
LOGDIR = BP.LOGDIR   # frozen: hasil/logs/baseline_paramiko

VARIANTS = {
    "V0_live":        dict(ma=150, mode="same",  use_pi=True),
    "V1_pi_off":      dict(ma=150, mode="same",  use_pi=False),
    "V2_edge_off":    dict(ma=150, mode="valid", use_pi=True),
    "V3_no_ma":       dict(ma=1,   mode="same",  use_pi=True),
    "V4_edge_pi_off": dict(ma=150, mode="valid", use_pi=False),
}
ID_SCALES = np.logspace(0, 6, 25)


def live_gate_values(session):
    t = open(os.path.join(LOGDIR, f"No3_{session}_full.log")).read()
    pre = int(re.search(r"BMR Pre-BCH \(x.*?Total Kesalahan\s*:\s*(\d+)", t, re.S).group(1))
    unc = int(re.search(r"Bit uncertain.*?:\s*(\d+)/", t).group(1))
    match = "[SEMPURNA]" in t
    return pre, unc, match


def identity_control(br, bi, xr, K_true, n_info, L):
    best = None
    for c in ID_SCALES:
        est = np.rint(np.clip(br / c, 0, 1)).astype(int)
        err = int(np.sum(est[:n_info] != xr[:n_info]))
        if best is None or err < best[0]:
            best = (err, est)
    K_hat, _ = K.bch_decode(best[1][:n_info], L)
    return dict(pre_err=best[0], n_info=n_info, uncertain=-1,
                key_err=int(np.sum(K_hat != K_true)), match=bool(np.array_equal(K_hat, K_true)),
                iters=0)


def shared_share(a, v):
    """Porsi (cos^2) jejak Alice-terproses yang dijelaskan bentuk bersama dari masukan konstan."""
    ha = K.smooth(a, v["ma"], v["mode"]); ha = ha - ha.mean()
    hc = K.smooth(np.full(len(a), -50.0), v["ma"], v["mode"]); hc = hc - hc.mean()
    if np.linalg.norm(hc) == 0:
        return 0.0
    return float((ha @ hc / np.linalg.norm(ha) / np.linalg.norm(hc)) ** 2)


def run(sessions, R):
    rows, mech = [], []
    for s in sessions:
        a, b = K.load(s, "full")
        n0 = len(a)
        mu_b, sd_b = float(np.mean(b)), float(np.std(b))
        for vname, v in VARIANTS.items():
            t0 = time.time()
            proc = lambda h: K.adjusted(h, v["ma"], v["mode"], v["use_pi"])
            rowA = K.equilibrated_row(proc(a))
            rx = {"bob": K.equilibrated_row(proc(b))}
            for L in K.LEVELS:
                rx[f"const_{L}"] = K.equilibrated_row(proc(np.full(n0, float(L))))
            ha = K.smooth(a, v["ma"], v["mode"]); hb = K.smooth(b, v["ma"], v["mode"])
            mech.append(dict(session=s, variant=vname, N=len(rowA),
                             corr_h_AB=float(np.corrcoef(ha, hb)[0, 1]),
                             shared_share_A=shared_share(a, v)))
            for r in range(R):
                rng = np.random.default_rng(1000 * r + 7)          # [PILIHAN KAMI]
                Kt, xr, xi, n_info, L = K.encode_key(len(rowA), rng)
                br, bi = K.encapsulate(rowA, xr, xi)
                imit = np.rint(np.random.default_rng(99 + r).normal(mu_b, sd_b, n0))
                rx_r = dict(rx)
                rx_r["imit"] = K.equilibrated_row(proc(imit))
                for role, row in rx_r.items():
                    est, K_hat, unc, it = K.decapsulate(row, br, bi, n_info, L)
                    rows.append(dict(session=s, variant=vname, key=r, role=role,
                                     pre_err=int(np.sum(est[:n_info] != xr[:n_info])),
                                     n_info=n_info, uncertain=unc,
                                     key_err=int(np.sum(K_hat != Kt)),
                                     match=bool(np.array_equal(K_hat, Kt)), iters=it))
                d = identity_control(br, bi, xr, Kt, n_info, L)
                rows.append(dict(session=s, variant=vname, key=r, role="ident", **d))
            print(f"{s:11s} {vname:15s} N={len(rowA):5d}  {time.time()-t0:5.1f}s", flush=True)
    return pd.DataFrame(rows), pd.DataFrame(mech)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--R", type=int, default=10)
    ap.add_argument("--sessions", default=",".join(K.SESSIONS))
    ap.add_argument("--tag", default="")
    args = ap.parse_args()
    sessions = args.sessions.split(",")
    df, mech = run(sessions, args.R)
    tag = args.tag
    df.to_csv(os.path.join(HERE, f"keycome_per_kunci{tag}.csv"), index=False)
    mech.to_csv(os.path.join(HERE, f"keycome_mekanisme{tag}.csv"), index=False)

    # --- gerbang (V0, peran bob) ---
    g = []
    for s in sessions:
        pre_l, unc_l, m_l = live_gate_values(s)
        d = df[(df.session == s) & (df.variant == "V0_live") & (df.role == "bob")]
        med = float(d.pre_err.median())
        ok = bool(d.match.all() and m_l and abs(med - pre_l) <= 2)
        g.append(dict(session=s, live_pre_err=pre_l, live_uncertain=unc_l, live_match=m_l,
                      rep_pre_err_median=med, rep_pre_err_max=int(d.pre_err.max()),
                      rep_uncertain_median=float(d.uncertain.median()),
                      rep_match=f"{int(d.match.sum())}/{len(d)}", gate_pass=ok))
    gate = pd.DataFrame(g)
    gate.to_csv(os.path.join(HERE, f"keycome_gerbang{tag}.csv"), index=False)
    print("\nGERBANG\n" + gate.to_string(index=False))

    # --- ringkasan per sesi ---
    df["bit_err_rate"] = df.pre_err / df.n_info
    df["role_grp"] = df.role.where(~df.role.str.startswith("const_"), "const")
    per = df.groupby(["variant", "session", "role"]).agg(
        match_frac=("match", "mean"), pre_ber=("bit_err_rate", "mean")).reset_index()
    per.to_csv(os.path.join(HERE, f"keycome_per_sesi{tag}.csv"), index=False)
    print("\nRINGKASAN: fraksi kunci cocok, rerata per sesi")
    piv = per.pivot_table(index=["variant", "role"], columns="session", values="match_frac")
    print(piv.round(2).to_string())


if __name__ == "__main__":
    main()
