#!/usr/bin/env python3
"""
harvest_common.py, loader bersama untuk arsip hasil/harvest/
==============================================================
Dipakai compute_yield.py, compute_hcap_agreement.py, compute_entropy.py,
compute_transcript.py.

Tata letak arsip (DATAR, satu direktori per skenario):
    hasil/harvest/<SKENARIO>/<sisi>_<isi>.<ext>
mis. alice_hcap_statelog.csv, bob_decapsulation_results.csv,
     alice_ro_symbols_scale64.csv, perf_log.csv (dua sisi, kolom `side`).

Aturan kejujuran: input hilang -> skenario DILEWATI dan dicatat namanya.
Tidak pernah ada angka dari data sebagian. Exit code 1 kalau ada yang dilewati.
"""

import csv, glob, json, os, re, sys

import analysis_root as _AR; BASE = _AR.ROOT  # project-shaped root, see analysis_root.py
HARVEST = os.environ.get("HARVEST_DIR", f"{BASE}/hasil/harvest")
OUT     = f"{BASE}/hasil"


class Missing(Exception):
    """Input tidak ada / tak terpakai. Pesan WAJIB menyebut skenario + nama berkas."""


def scenarios(argv=None):
    argv = [a for a in (argv if argv is not None else sys.argv[1:])
            if not a.startswith("-")]
    if argv:
        return argv
    if not os.path.isdir(HARVEST):
        sys.exit(f"FATAL: {HARVEST} belum ada. Jalankan sweep dulu "
                 f"(python3 run_pipeline_mr.py ALL) atau set HARVEST_DIR=<dir>.")
    return sorted(d for d in os.listdir(HARVEST)
                  if os.path.isdir(f"{HARVEST}/{d}"))


def fpath(scen, name):
    p = f"{HARVEST}/{scen}/{name}"
    if not os.path.isfile(p):
        raise Missing(f"[{scen}] berkas hilang: {name}")
    return p


def rows(scen, name):
    with open(fpath(scen, name), newline="") as f:
        r = list(csv.DictReader(f))
    if not r:
        raise Missing(f"[{scen}] berkas kosong (0 baris data): {name}")
    return r


def load_json(scen, name):
    with open(fpath(scen, name)) as f:
        return json.load(f)


def need_cols(scen, name, r, cols):
    have = set(r[0].keys())
    lack = [c for c in cols if c not in have]
    if lack:
        raise Missing(f"[{scen}] {name} kurang kolom {lack}; "
                      f"kolom yang ada: {sorted(have)}")


def ro_scales(scen, side):
    """Skala apa adanya dari nama berkas, profil aulia 8/16/32/64,
    mita 8/32/64/128, jadi jangan pernah di-hardcode."""
    pat = f"{HARVEST}/{scen}/{side}_ro_symbols_scale*.csv"
    out = {}
    for p in sorted(glob.glob(pat)):
        m = re.search(r"scale(\d+)\.csv$", p)
        if m:
            out[int(m.group(1))] = p
    if not out:
        raise Missing(f"[{scen}] tidak ada {side}_ro_symbols_scale<N>.csv "
                      f"(dump simbol rank-order pra-HKDF belum ditulis pipeline)")
    return dict(sorted(out.items()))


def wilson(k, n, z=1.96):
    """CI 95% proporsi (Wilson), tetap benar saat k=0, yang sering terjadi di sini."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return ((c - h) / d, (c + h) / d)


def write_csv(path, rows_, fields):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows_)
    print(f"Saved: {path}")


def run(compute_one, label, scens=None):
    """Loop skenario baku. compute_one(scen) -> dict|list[dict], boleh raise Missing."""
    ok, skipped = [], []
    for scen in (scens if scens is not None else scenarios()):
        try:
            r = compute_one(scen)
            ok.extend(r if isinstance(r, list) else [r])
        except Missing as e:
            skipped.append(str(e))
    if skipped:
        print(f"\n!!! {label}: {len(skipped)} skenario DILEWATI, "
              f"tidak ada satu angka pun dikeluarkan untuk skenario ini:")
        for s in skipped:
            print(f"    {s}")
    return ok, skipped
