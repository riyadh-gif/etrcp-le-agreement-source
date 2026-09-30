"""ringkas_no3.py -- ringkasan per sesi dan sadar-klaster (unit = sesi) dari no3_per_kunci_p*.csv.
Menulis no3_gerbang.csv, no3_per_sesi.csv, no3_klaster.csv, no3_konstanta_per_level.csv, no3_mekanisme.csv.
Pakai: python3 ringkas_no3.py
"""
import glob
import os

import numpy as np
import pandas as pd
from scipy.stats import binom

import keycome_no3 as K

HERE = os.path.dirname(os.path.abspath(__file__))
df = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(os.path.join(HERE, "no3_per_kunci_p*.csv")))])
df["ber"] = df.pre_err / df.n_info
df["ber_eff"] = np.minimum(df.ber, 1 - df.ber)   # penyerang boleh membalik semua bit


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


# 1. gerbang reproduksi (RE0, peran bob) terhadap log hidup; kriteria ditetapkan sebelum membaca hasil penyerang
g = []
for s in K.SESSIONS:
    pre_l, unc_l, m_l, rho_l, corr_l = K.live_values(s)
    d = df[(df.chain == "RE") & (df.variant == "RE0_seperti_hidup") & (df.role == "bob") & (df.session == s)]
    med = float(d.pre_err.median())
    a, b = K.load(s)
    SA, SB = K.adjust(a), K.adjust(b)             # deterministik: bandingkan dgn 'Korelasi S_A<->S_B' log (04 Bob)
    corr_rep = float(np.corrcoef(SA, SB)[0, 1])
    bmr0 = int(np.sum((SA >= np.median(SA)) != (SB >= np.median(SB))))
    import re
    bmr_l = int(re.search(r"BMR Awal \(median\).*?\((\d+)/", open(os.path.join(K.LOGDIR, f"No3_{s}_full.log")).read()).group(1))
    g.append(dict(session=s, live_corr_SA_SB=corr_l, rep_corr_SA_SB=round(corr_rep, 6),
                  live_bmr_awal_bits=bmr_l, rep_bmr_awal_bits=bmr0,
                  live_pre_err=pre_l, live_uncertain=unc_l, live_match=m_l,
                  rep_pre_err_median=med, rep_pre_err_max=int(d.pre_err.max()),
                  rep_uncertain_median=float(d.uncertain.median()),
                  rep_match=f"{int(d.match.sum())}/{len(d)}", rep_match_preIR=f"{int(d.match_preIR.sum())}/{len(d)}",
                  gate_pass=bool(d.match.all() and m_l and abs(med - pre_l) <= 2 and abs(corr_rep - corr_l) < 1e-6 and bmr0 == bmr_l)))
gate = pd.DataFrame(g)
gate.to_csv(os.path.join(HERE, "no3_gerbang.csv"), index=False)
print("GERBANG (RE0, bob)\n" + gate.to_string(index=False))

# 2. per sesi
per = df.groupby(["chain", "variant", "session", "role_grp"]).agg(
    n_kunci=("match", "size"), match_frac=("match", "mean"), ber_mean=("ber", "mean"), ber_eff_mean=("ber_eff", "mean"),
    ber_min=("ber", "min")).reset_index()
per.to_csv(os.path.join(HERE, "no3_per_sesi.csv"), index=False)
print("\nFRAKSI KUNCI COCOK per sesi")
print(per.pivot_table(index=["chain", "variant", "role_grp"], columns="session", values="match_frac").round(2).to_string())
print("\nBER pra-BCH rerata per sesi")
print(per.pivot_table(index=["chain", "variant", "role_grp"], columns="session", values="ber_mean").round(3).to_string())

# 3. sadar-klaster: unit = sesi
rng = np.random.default_rng(0)
rows = []
for (c, v, r), grp in per.groupby(["chain", "variant", "role_grp"]):
    n = len(grp)
    k_any = int((grp.match_frac > 0).sum())
    k_maj = int((grp.match_frac >= 0.5).sum())
    b = grp.ber_mean.values
    boots = [rng.choice(b, n, replace=True).mean() for _ in range(5000)]
    lo, hi = wilson(k_maj, n)
    rows.append(dict(chain=c, variant=v, role=r, n_sesi=n, sesi_match_ge50=k_maj, wilson95_lo=round(lo, 3),
                     wilson95_hi=round(hi, 3), sesi_match_any=k_any, ber_mean_sesi=round(b.mean(), 4),
                     ber_boot95_lo=round(np.percentile(boots, 2.5), 4), ber_boot95_hi=round(np.percentile(boots, 97.5), 4),
                     sesi_ber_lt_0p5=int((b < 0.5).sum())))
kl = pd.DataFrame(rows)
kl.to_csv(os.path.join(HERE, "no3_klaster.csv"), index=False)
print("\nSADAR-KLASTER (unit = sesi)\n" + kl.to_string(index=False))

# 4. konstanta per level (rantai RE)
t =df[(df.chain == "RE") & df.role.str.startswith("const_")].groupby(["variant", "role", "session"]).match.mean().reset_index()
cl = t.groupby(["variant", "role"]).agg(sesi_match_ge50=("match", lambda m: int((m >= 0.5).sum())),
                                         match_frac_mean=("match", "mean")).reset_index()
cl.to_csv(os.path.join(HERE, "no3_konstanta_per_level.csv"), index=False)
print("\nKONSTANTA per level (RE)\n" + cl.to_string(index=False))

# 5. mekanisme: porsi bentuk bersama (tepi pad-nol MA) dalam jejak Alice terproses
m = []
for s in K.SESSIONS:
    a, b = K.load(s)
    for mode, ma in (("same", 150), ("valid", 150), ("same", 1)):
        ha = K.smooth(a, ma, mode); ha = ha - ha.mean()
        hb = K.smooth(b, ma, mode); hb = hb - hb.mean()
        hc = K.smooth(np.full(len(a), -50.0), ma, mode); hc = hc - hc.mean()
        cos2 = float((ha @ hc / np.linalg.norm(ha) / np.linalg.norm(hc)) ** 2) if np.linalg.norm(hc) > 0 else 0.0
        m.append(dict(session=s, ma=ma, mode=mode, corr_hA_hB=round(float(np.corrcoef(ha, hb)[0, 1]), 4),
                      porsi_bentuk_konstanta_cos2=round(cos2, 4)))
mech = pd.DataFrame(m)
mech.to_csv(os.path.join(HERE, "no3_mekanisme.csv"), index=False)
print("\nMEKANISME\n" + mech.pivot_table(index="session", columns=["ma", "mode"],
                                          values=["corr_hA_hB", "porsi_bentuk_konstanta_cos2"]).to_string())

# 6. peluang: P(satu blok BCH(63,30) pulih | BER p) dan P(kunci 9 blok pulih)
print("\nPELUANG: P(blok pulih)=Binom(<=6;63,p), P(kunci)=P(blok)^9")
for p in (0.5, 0.4, 0.3, 0.2, 0.1, 0.05, 0.02):
    pb = binom.cdf(6, 63, p)
    print(f"  p={p:4.2f}  P(blok)={pb:.3e}  P(kunci)={pb**9:.3e}")
