"""Rank GF(2) transkrip paritas Cascade (kondisi C0) untuk tujuh sesi outdoor.
Indoor dilewati: eliminasi berbasis int Python tidak selesai dalam >10 menit untuk IN_KORIDOR.
Keluaran: hasil/baseline_r2/No1/no1_transkrip_outdoor.csv"""
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import no1_replica as R  # noqa: E402
from no1_diagnostic import gf2_rank  # noqa: E402

rows = []
for s in R.SESSIONS[:7]:
    a, b = R.load(s, "full")
    res = R.mcqsg_pair(a, b)
    rec, tr = R.cascade(res["ka"], res["kb"])
    n = min(len(res["ka"]), len(res["kb"]))
    rk = gf2_rank([idx for idx, _ in tr], n)
    rows.append(dict(session=s, key_bits=n, parities=len(tr), gf2_rank=rk, residual_bits_upper=n - rk,
                     posA=len(res["posA"]), posB=len(res["posB"])))
    print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv(os.path.join(HERE, "no1_transkrip_outdoor.csv"), index=False)
