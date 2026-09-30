"""pf_sapuan_korelasi.py -- eksperimen diagnosis kegagalan rantai setia-paper (PF).

Pertanyaan: berapa korelasi Alice-Bob per jendela (N=284) yang dibutuhkan dekapsulasi KeyCome agar
kunci pulih, dan berapa korelasi yang benar-benar dimiliki jejak RSSI kita?
Bob sintetis: h_B = rho*h_A + sqrt(1-rho^2)*sd_A*z, z~N(0,1) (varian sama dengan Alice), jendela Alice NYATA.
Keluaran: pf_sapuan_korelasi.csv (rho, BER, fraksi kunci cocok) dan pf_korelasi_jendela.csv (rho nyata per jendela).
"""
import os

import numpy as np
import pandas as pd

import keycome_no3 as K

HERE = os.path.dirname(os.path.abspath(__file__))
RHOS = [0.5, 0.8, 0.9, 0.95, 0.98, 0.99, 0.995, 0.999]
rng = np.random.default_rng(2026)
rows = []
for s in ["AULIA_S2", "MITA_S2", "IN_LAB1", "IN_KORIDOR"]:
    a, _ = K.load(s)
    for w in range(3):
        ha = a[w * K.N_PF:(w + 1) * K.N_PF]
        PA = K.equil_svd_paper(K.adjust_pf(ha, True, seed=w))
        for rho in RHOS:
            hb = rho * (ha - ha.mean()) + np.sqrt(1 - rho ** 2) * ha.std() * rng.standard_normal(K.N_PF)
            PB = K.equil_svd_paper(K.adjust_pf(hb, True, seed=w))
            for r in range(2):
                Kk, xr, xi, n = K.encode_key(rng, K.N_PF)
                d = K.receive("PF", PB, PA @ xr, PA @ xi, PA, xr, xi, n, Kk)
                rows.append(dict(session=s, window=w, rho=rho, ber=d["pre_err"] / n, match=d["match"]))
    print(s, flush=True)
out = pd.DataFrame(rows)
out.to_csv(os.path.join(HERE, "pf_sapuan_korelasi.csv"), index=False)
print(out.groupby("rho").agg(ber=("ber", "mean"), match=("match", "mean"), n=("match", "size")).round(3).to_string())

real = []
for s in K.SESSIONS:
    a, b = K.load(s)
    for w in range(len(a) // K.N_PF):
        sl = slice(w * K.N_PF, (w + 1) * K.N_PF)
        if np.std(a[sl]) > 0 and np.std(b[sl]) > 0:
            real.append(dict(session=s, window=w, rho=float(np.corrcoef(a[sl], b[sl])[0, 1])))
real = pd.DataFrame(real)
real.to_csv(os.path.join(HERE, "pf_korelasi_jendela.csv"), index=False)
print(real.groupby("session").rho.describe()[["count", "min", "50%", "max"]].round(3).to_string())
print("jendela dengan rho >= 0.99:", int((real.rho >= 0.99).sum()), "dari", len(real))
