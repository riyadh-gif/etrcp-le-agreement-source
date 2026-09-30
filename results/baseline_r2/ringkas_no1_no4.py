"""Ringkasan sadar-klaster (unit = sesi) untuk No1 dan No4 dari keluaran diagnostik.
Per kondisi: cacah sesi di mana KDR Bob < pembanding, uji tanda eksak dua sisi atas sesi (seri dibuang),
dan median selisih (Bob - pembanding) dengan CI 95% bootstrap atas sesi (10.000 ulangan, seed tetap).
Keluaran: hasil/baseline_r2/ringkas_no1_no4.csv dan cetakan ke stdout."""
import os

import numpy as np
import pandas as pd
from scipy.stats import binomtest

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = ["AULIA_S1", "AULIA_S2", "AULIA_S3", "MITA_S1", "MITA_S2", "MITA_S3", "MITA_S4"]
IN = ["IN_LAB1", "IN_KORIDOR", "IN_NLOS1", "IN_NLOS2"]


def boot_ci(x, rng, B=10000):
    x = np.asarray(x)
    meds = np.median(rng.choice(x, size=(B, len(x)), replace=True), axis=1)
    return np.percentile(meds, [2.5, 97.5])


def summarize(per, kcol, comparators, scheme):
    rng = np.random.default_rng(2026)
    rows = []
    for cond, d in per.groupby("condition"):
        bob = d[d.role == "bob"].set_index("session")[kcol]
        for cname, series in comparators(d).items():
            for camp, ss in (("semua", OUT + IN), ("outdoor", OUT), ("indoor", IN)):
                diff = (bob.loc[ss] - series.loc[ss]).dropna()
                win, lose = int((diff < 0).sum()), int((diff > 0).sum())
                p = binomtest(win, win + lose, 0.5).pvalue if win + lose else float("nan")
                lo, hi = boot_ci(diff.values, rng) if len(diff) > 1 else (np.nan, np.nan)
                rows.append(dict(skema=scheme, kondisi=cond, pembanding=cname, kampanye=camp,
                                 sesi=len(diff), bob_lebih_baik=win, bob_lebih_buruk=lose,
                                 p_tanda=p, median_selisih=float(np.median(diff)) if len(diff) else np.nan,
                                 ci95_lo=lo, ci95_hi=hi))
    return pd.DataFrame(rows)


def comp_no1(d):
    g = lambda r: d[d.role == r].set_index("session")["kdr_vs_alice"]
    const = d[d.role.str.startswith("const_")].groupby("session")["kdr_vs_alice"].min()
    floor = d.drop_duplicates("session").set_index("session")["shuffle_kdr_min"]
    return {"lantai_permutasi_min": floor, "modal_010": g("modal"),
            "konstanta_terbaik_grid": const, "eve": g("eve")}


def comp_no4(d):
    g = lambda r: d[d.role == r].set_index("session")["kdr_pre"]
    floor = d.drop_duplicates("session").set_index("session")["shuffle_kdr_min"]
    return {"lantai_permutasi_min": floor, "modal_01100": g("modal")}


if __name__ == "__main__":
    n1 = pd.read_csv(os.path.join(HERE, "No1", "no1_per_sesi.csv"))
    n4 = pd.read_csv(os.path.join(HERE, "No4", "no4_per_sesi.csv"))
    res = pd.concat([summarize(n1, "kdr_vs_alice", comp_no1, "No1 MCQSG+Cascade"),
                     summarize(n4, "kdr_pre", comp_no4, "No4 Kalman+TRCP+BCH")])
    res.to_csv(os.path.join(HERE, "ringkas_no1_no4.csv"), index=False)
    pd.set_option("display.width", 250)
    print(res.round(3).to_string(index=False))
    post = n4.groupby(["condition", "role"])["post_bch_match"].agg(["sum", "count"])
    print("\nNo4 pasca-BCH: sesi dengan kunci Alice diperoleh\n" + post.to_string())
