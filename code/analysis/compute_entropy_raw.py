#!/usr/bin/env python3
"""Min-entropy RSSI MENTAH, sebelum H-CAP  (melengkapi R1.4).

Reviewer meminta "the actual physical source". Lapisan pasca-H-CAP adalah
subhimpunan terpilih, karena H-CAP menyaring blok. Lapisan ini mengukur aliran
RSSI apa adanya, tanpa penyaringan, langsung dari CSV tangkapan.

Keluaran: hasil/entropy_90b_raw.csv
"""
import csv, os, sys, subprocess, collections, re
import analysis_root as _AR; BASE = _AR.ROOT
sys.path.insert(0, BASE)
TOOL = os.environ.get("EA_NON_IID") or f"{BASE}/tools/SP800-90B_EntropyAssessment/cpp/ea_non_iid"  # NIST SP 800-90B tool, not shipped
OUTDIR = f"{BASE}/hasil/90b_input_raw"
LEGIT = ["AULIA_S1","AULIA_S2","AULIA_S3","MITA_S1","MITA_S2","MITA_S3","MITA_S4",
         "IN_LAB1","IN_KORIDOR","IN_NLOS1","IN_NLOS2"]


def files_for(scen):
    import run_pipeline_mr as P
    d = P.DATASETS[scen]
    return d["alice_rssi"], d["bob_rssi"].replace(P.BOB_DATA_MAIN, P.ALICE_DATA_MAIN).replace(P.BOB_DATA_HOLDOUT, P.ALICE_DATA_HOLDOUT)


def raw_values(path):
    """Persis urutan prepare_hcap_input(): baris berurutan, kolom dbm tak kosong."""
    with open(path) as f:
        rd = csv.DictReader(f)
        fl = rd.fieldnames or []
        sig = next((c for c in fl if 'signal_dbm' in c or
                    ('dbm' in c.lower() and 'signal' in c.lower())), None)
        if sig is None:
            sig = next((c for c in fl if 'dbm' in c.lower() or 'rssi' in c.lower()), fl[-1])
        out = []
        for r in rd:
            v = (r.get(sig) or '').strip().strip('"')
            if v.lower().endswith(' dbm'):
                v = v[:-4].strip()
            if v:
                try:
                    out.append(int(float(v)))
                except ValueError:
                    pass
    return out


def parse(stdout):
    """Ambil H akhir dan estimator pengikat dari keluaran ea_non_iid."""
    h = None
    m = re.search(r'min\([^)]*\)\s*[:=]\s*([0-9.]+)', stdout)
    if m:
        h = float(m.group(1))
    else:
        cand = [float(x) for x in re.findall(r'H_original:\s*([0-9.]+)', stdout)]
        h = min(cand) if cand else None
    best, bh = "", None
    for line in stdout.splitlines():
        mm = re.match(r'\s*(.+?Test.*?)\s*[:=]\s*([0-9.]+)\s*$', line)
        if mm:
            v = float(mm.group(2))
            if bh is None or v < bh:
                bh, best = v, mm.group(1).strip()
    return h, best


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    if not os.path.exists(TOOL):
        sys.exit(f"ea_non_iid tidak ada di {TOOL}")
    rows = []
    for scen in LEGIT:
        try:
            fa, fb = files_for(scen)
        except Exception as e:
            print(f"  LEWAT {scen}: {e}"); continue
        for side, path in (("alice", fa), ("bob", fb)):
            if not os.path.exists(path):
                print(f"  LEWAT {scen}/{side}: berkas hilang"); continue
            v = raw_values(path)
            if len(v) < 20:
                print(f"  LEWAT {scen}/{side}: hanya {len(v)} sampel"); continue
            alpha = sorted(set(v)); m = {x: i for i, x in enumerate(alpha)}
            if len(alpha) > 256:
                print(f"  LEWAT {scen}/{side}: alfabet {len(alpha)} > 256"); continue
            bits = max(1, (len(alpha) - 1).bit_length())
            binp = f"{OUTDIR}/{scen}_{side}_raw.bin"
            open(binp, 'wb').write(bytes(m[x] for x in v))
            r = subprocess.run([TOOL, binp, str(bits), "-i", "-a"],
                               capture_output=True, text=True, timeout=1800)
            h, est = parse(r.stdout)
            rows.append(dict(scenario=scen, scenario_class="sah", side=side,
                             layer="rssi_raw", scale="", n=len(v),
                             alphabet=len(alpha), H_min_bits_per_symbol=h,
                             binding_estimator=est))
            print(f"  {scen:<12}{side:<6} n={len(v):<6} k={len(alpha):<4} H={h}")
    if not rows:
        sys.exit("tidak ada baris")
    with open(f"{BASE}/hasil/entropy_90b_raw.csv", 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    import statistics as st
    hs = [r["H_min_bits_per_symbol"] for r in rows if r["H_min_bits_per_symbol"] is not None]
    ns = [r["n"] for r in rows]
    print(f"\nRSSI MENTAH, {len(rows)} barisan sah:")
    print(f"  n median {st.median(ns):.0f}   H median {st.median(hs):.4f}"
          f"   min {min(hs):.4f}   maks {max(hs):.4f}")
    print(f"  disimpan: hasil/entropy_90b_raw.csv")


if __name__ == "__main__":
    main()
