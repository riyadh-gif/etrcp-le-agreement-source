#!/usr/bin/env python3
"""
compute_yield.py, Layer-1 encapsulation round yield  (reviewer R2.3)
=====================================================================
Keberatan reviewer: "KDR = 0%" tidak berarti apa-apa tanpa survival rate
tercetak di sebelahnya. KDR hanya dihitung atas ronde yang berhasil Bob
pulihkan; kalau yang pulih 6 dari 98, angka 0% itu bersyarat dan harus
dilaporkan begitu.

DUA kuantitas berbeda, jangan dicampur:
  * H-CAP block yield   = blok lolos filter / total blok   (Tabel 8, mis. A1 17/24)
                          sumber: alice_hcap_statelog.csv
  * Layer-1 round yield = ronde dipulihkan Bob / ronde dikirim Alice
                          sumber: alice_groundtruth_PINs.csv
                                + bob_decapsulation_results.csv
Keduanya dilaporkan di kolom terpisah dan konsistensinya dicek.

Input  : hasil/harvest/<SKENARIO>/
Output : hasil/yield_stats.csv
Pakai  : python3 compute_yield.py [SKENARIO ...]     (kosong = semua di arsip)
Uji    : python3 test_harvest_analysis.py
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harvest_common as H

# Bob menulis reason ini kalau blok Alice tidak ada di sisinya: ronde begitu
# TIDAK pernah dicoba, jadi dilaporkan terpisah, bukan "gagal dekapsulasi".
UNAVAILABLE   = "BLOCK_UNAVAILABLE"
ACCEPT_STATES = ("DYNAMIC", "STATIC", "BYPASS")     # DROP = dibuang H-CAP

FIELDS = ["scenario", "hcap_blocks_total", "hcap_blocks_kept", "hcap_blocks_dropped",
          "hcap_block_yield_pct", "l1_rounds_offered", "l1_rounds_unavail",
          "l1_rounds_present", "l1_rounds_recovered", "l1_recov_direct",
          "l1_recov_safetynet", "l1_yield_pct", "l1_yield_ci95_lo_pct",
          "l1_yield_ci95_hi_pct", "l1_yield_present_pct", "kept_eq_offered"]


def compute_one(scen):
    pins = H.rows(scen, "alice_groundtruth_PINs.csv")
    H.need_cols(scen, "alice_groundtruth_PINs.csv", pins, ["block_idx"])

    dec = H.rows(scen, "bob_decapsulation_results.csv")
    H.need_cols(scen, "bob_decapsulation_results.csv", dec,
                ["block_idx", "hash_match", "status", "corrected", "reason"])

    state = H.rows(scen, "alice_hcap_statelog.csv")
    H.need_cols(scen, "alice_hcap_statelog.csv", state, ["block_idx", "state"])

    # --- H-CAP block yield (kuantitas Tabel 8) -------------------------------
    st = [r["state"].strip().upper() for r in state]
    blk_total = len(st)
    blk_kept  = sum(1 for s in st if s in ACCEPT_STATES)

    # --- Layer-1 round yield (kuantitas R2.3) --------------------------------
    offered = len(pins)                     # ronde yang Alice enkapsulasi
    unavail = sum(1 for r in dec if r["reason"].strip().startswith(UNAVAILABLE))
    present = len(dec) - unavail            # ronde yang benar-benar dicoba Bob
    succ    = [r for r in dec if r["status"].strip().upper() == "SUCCESS"]
    recov   = len(succ)
    direct  = sum(1 for r in succ if r["corrected"].strip().upper() == "NO")

    bad = [r["block_idx"] for r in succ if r["hash_match"].strip().upper() != "YES"]
    if bad:
        raise H.Missing(f"[{scen}] bob_decapsulation_results.csv tidak konsisten: "
                        f"status=SUCCESS tapi hash_match!=YES di block_idx {bad[:5]}")

    lo, hi = H.wilson(recov, offered)
    return {
        "scenario":             scen,
        "hcap_blocks_total":    blk_total,
        "hcap_blocks_kept":     blk_kept,
        "hcap_blocks_dropped":  blk_total - blk_kept,
        "hcap_block_yield_pct": round(100 * blk_kept / blk_total, 2) if blk_total else 0.0,
        "l1_rounds_offered":    offered,
        "l1_rounds_unavail":    unavail,
        "l1_rounds_present":    present,
        "l1_rounds_recovered":  recov,
        "l1_recov_direct":      direct,
        "l1_recov_safetynet":   recov - direct,
        "l1_yield_pct":         round(100 * recov / offered, 2) if offered else 0.0,
        "l1_yield_ci95_lo_pct": round(100 * lo, 2),
        "l1_yield_ci95_hi_pct": round(100 * hi, 2),
        "l1_yield_present_pct": round(100 * recov / present, 2) if present else 0.0,
        "kept_eq_offered":      blk_kept == offered,
    }


def main():
    ok, skipped = H.run(compute_one, "compute_yield")
    if ok:
        H.write_csv(f"{H.OUT}/yield_stats.csv", ok, FIELDS)
        print("\n=== Layer-1 round yield (R2.3) ===")
        print(f"{'skenario':<18}{'H-CAP blok':>13}{'L1 ronde':>13}"
              f"{'L1 yield (CI95)':>26}   langsung/safety-net")
        for r in ok:
            print(f"{r['scenario']:<18}"
                  f"{r['hcap_blocks_kept']:>6}/{r['hcap_blocks_total']:<6}"
                  f"{r['l1_rounds_recovered']:>6}/{r['l1_rounds_offered']:<6}"
                  f"{r['l1_yield_pct']:>10.2f}%"
                  f"  [{r['l1_yield_ci95_lo_pct']:5.2f},{r['l1_yield_ci95_hi_pct']:5.2f}]"
                  f"   {r['l1_recov_direct']}/{r['l1_recov_safetynet']}")
        bad = [r["scenario"] for r in ok if not r["kept_eq_offered"]]
        if bad:
            print(f"\n  CATATAN: blok-lolos != ronde-dikirim di {bad}, "
                  f"pemetaan blok->ronde bukan 1:1, periksa sebelum dikutip.")
        print("\n  Untuk paper: KDR dihitung atas l1_rounds_recovered ronde, "
              "bukan atas l1_rounds_offered. Cetak kedua angka berdampingan.")
    return 1 if skipped else 0


if __name__ == "__main__":
    sys.exit(main())
