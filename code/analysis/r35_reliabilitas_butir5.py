#!/usr/bin/env python3
"""R35 — Butir 5 Reviewer 2 (OJCOMS): reliabilitas end-to-end atas SELURUH
ronde announced, bukan hanya yang diterima.

Reviewer: "The reported 0% KDR ... excludes all rejected rounds; only 136 of 514
announced rounds are admitted ... the paper must report abort probability,
false-accept probability, and confidence intervals over all announced rounds."

Definisi LAPISAN "announced" (lihat dokumen/temuan/R2-3_forensik_yield.md):
  Tiga lapisan yield berbeda, JANGAN dicampur:
    (i)   blok H-CAP        alice_hcap_statelog.csv         (Tabel 8)
    (ii)  ronde Layer-1     alice_groundtruth_PINs.csv  <-- "announced" di sini
    (iii) blok decap Bob    bob_decapsulation_results.csv
  "Announced round" = satu baris di alice_groundtruth_PINs.csv = satu ronde
  enkapsulasi Layer-1 yang Alice umumkan (commit c=Ascon-Hash(PIN) + payload
  publik). Bukti lapisan ini yang benar: jumlah baris alice_groundtruth atas 11
  sesi sah = 514, dan baris Bob SUCCESS+hash_match=YES = 136 -> persis angka
  reviewer. Lapisan (i) dan (iii) TIDAK menghasilkan 514/136.

  "Admitted" = ronde dengan status SUCCESS DAN hash_match YES di
  bob_decapsulation_results.csv (komitmen Ascon terverifikasi).
  "Abort" = announced - admitted. Dua sebab abort dipecah:
     - BLOCK_UNAVAILABLE : blok Alice tak ada di sisi Bob, ronde tak pernah dicoba
     - decap gagal       : FAIL/EXHAUSTED (hash_match NO)

Wilson 95% score interval diimplementasi sendiri (tanpa scipy).

READ-ONLY. Tidak menyentuh files/, tidak menyentuh kode pipeline.
Jalankan:  python3 analisis/r35_reliabilitas_butir5.py
"""

import csv
import math
import os

import analysis_root as _AR; BASE = _AR.ROOT
HARVEST = f"{BASE}/hasil/harvest.prev"

LEGIT = ["AULIA_S1", "AULIA_S2", "AULIA_S3",
         "MITA_S1", "MITA_S2", "MITA_S3", "MITA_S4",
         "IN_LAB1", "IN_KORIDOR", "IN_NLOS1", "IN_NLOS2"]
EVE = ["AULIA_EVE_S1", "AULIA_EVE_S2", "AULIA_EVE_S3",
       "MITA_EVE_S1", "MITA_EVE_S2", "MITA_EVE_S3", "MITA_EVE_S4",
       "IN_EVE_LAB1", "IN_EVE_KORIDOR", "IN_EVE_NLOS1", "IN_EVE_NLOS2"]
# pasangan legit<->eve untuk uji kesamaan kunci akhir
PAIRS = [("AULIA_S1", "AULIA_EVE_S1"), ("AULIA_S2", "AULIA_EVE_S2"),
         ("AULIA_S3", "AULIA_EVE_S3"), ("MITA_S1", "MITA_EVE_S1"),
         ("MITA_S2", "MITA_EVE_S2"), ("MITA_S3", "MITA_EVE_S3"),
         ("MITA_S4", "MITA_EVE_S4"), ("IN_LAB1", "IN_EVE_LAB1"),
         ("IN_KORIDOR", "IN_EVE_KORIDOR"), ("IN_NLOS1", "IN_EVE_NLOS1"),
         ("IN_NLOS2", "IN_EVE_NLOS2")]


def wilson(k, n, z=1.96):
    """Wilson score interval untuk proporsi p=k/n. Kembalikan (p, lo, hi) persen.
    Manual, tak butuh scipy. z=1.96 -> 95%."""
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    z2 = z * z
    denom = 1 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    half = (z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))) / denom
    return 100 * p, 100 * max(0.0, center - half), 100 * min(1.0, center + half)


def count_announced(scen):
    with open(f"{HARVEST}/{scen}/alice_groundtruth_PINs.csv", newline="") as f:
        return sum(1 for _ in csv.DictReader(f))


def bob_breakdown(scen):
    """(admitted, unavailable, decap_fail). admitted = SUCCESS & hash_match YES."""
    adm = unavail = fail = 0
    with open(f"{HARVEST}/{scen}/bob_decapsulation_results.csv", newline="") as f:
        for r in csv.DictReader(f):
            if r["status"].strip() == "SUCCESS" and r["hash_match"].strip() == "YES":
                adm += 1
            elif r["reason"].strip() == "BLOCK_UNAVAILABLE":
                unavail += 1
            else:
                fail += 1
    return adm, unavail, fail


def key_hex(scen):
    import json
    with open(f"{HARVEST}/{scen}/bob_mr_result.json") as f:
        return json.load(f)["key_hex"]


def main():
    print("=" * 92)
    print("R35 BUTIR 5 — RELIABILITAS ATAS SELURUH RONDE ANNOUNCED (Layer-1)")
    print("sumber: hasil/harvest.prev/  (sweep BERSIH 26 Agu)")
    print("=" * 92)

    # ---- sesi sah -----------------------------------------------------------
    print("\n[A] SESI SAH — abort probability + Wilson 95% CI\n")
    hdr = f"{'sesi':<12}{'announced':>10}{'admitted':>10}{'abort':>7}{'unavail':>8}{'decapX':>7}{'abort%':>9}{'  Wilson95% abort':>22}"
    print(hdr)
    print("-" * len(hdr))
    tot_ann = tot_adm = tot_un = tot_fail = 0
    for s in LEGIT:
        ann = count_announced(s)
        adm, un, fail = bob_breakdown(s)
        abort = ann - adm
        tot_ann += ann; tot_adm += adm; tot_un += un; tot_fail += fail
        ap, lo, hi = wilson(abort, ann)
        print(f"{s:<12}{ann:>10}{adm:>10}{abort:>7}{un:>8}{fail:>7}{ap:>8.1f}%   [{lo:5.1f}, {hi:5.1f}]")
    ap, lo, hi = wilson(tot_ann - tot_adm, tot_ann)
    sp, slo, shi = wilson(tot_adm, tot_ann)
    print("-" * len(hdr))
    print(f"{'GABUNGAN':<12}{tot_ann:>10}{tot_adm:>10}{tot_ann-tot_adm:>7}{tot_un:>8}{tot_fail:>7}{ap:>8.1f}%   [{lo:5.1f}, {hi:5.1f}]")
    print(f"\n  abort  gabungan = {tot_ann-tot_adm}/{tot_ann} = {ap:.2f}%  Wilson95% [{lo:.2f}, {hi:.2f}]")
    print(f"  admit  gabungan = {tot_adm}/{tot_ann} = {sp:.2f}%  Wilson95% [{slo:.2f}, {shi:.2f}]")
    print(f"  pecahan abort: {tot_un} BLOCK_UNAVAILABLE (tak pernah dicoba) + {tot_fail} decap gagal")

    assert tot_ann == 514, f"announced {tot_ann} != 514"
    assert tot_adm == 136, f"admitted {tot_adm} != 136"

    # ---- false-accept empiris (sesi EVE) ------------------------------------
    print("\n[B] FALSE-ACCEPT EMPIRIS — sesi EVE (kedua sisi = trace Eve sendiri)\n")
    print("    'gate pass' = ronde EVE dgn SUCCESS & hash_match YES (Eve lolos komitmen)")
    hdr2 = f"{'sesi':<16}{'announced':>10}{'gatepass':>10}{'FA%':>9}{'  Wilson95% FA':>22}"
    print(hdr2)
    print("-" * len(hdr2))
    e_ann = e_pass = 0
    for s in EVE:
        ann = count_announced(s)
        adm, _un, _f = bob_breakdown(s)
        e_ann += ann; e_pass += adm
        fap, lo, hi = wilson(adm, ann)
        print(f"{s:<16}{ann:>10}{adm:>10}{fap:>8.2f}%   [{lo:5.2f}, {hi:5.2f}]")
    fap, lo, hi = wilson(e_pass, e_ann)
    print("-" * len(hdr2))
    print(f"{'GABUNGAN':<16}{e_ann:>10}{e_pass:>10}{fap:>8.2f}%   [{lo:5.2f}, {hi:5.2f}]")
    print(f"\n  EVE gate-pass gabungan = {e_pass}/{e_ann} = {fap:.2f}%  Wilson95% [{lo:.2f}, {hi:.2f}]")

    # ---- kunci akhir Eve vs sah ---------------------------------------------
    print("\n[C] KUNCI AKHIR EVE vs SAH (apakah Eve dapat kunci yang SAMA?)\n")
    same = 0
    for lg, ev in PAIRS:
        kl, ke = key_hex(lg), key_hex(ev)
        eq = kl == ke
        same += eq
        print(f"  {lg:<12} {kl[:16]}...  vs  {ev:<16} {ke[:16]}...  {'SAMA!' if eq else 'beda'}")
    print(f"\n  kunci EVE identik dgn sah: {same}/{len(PAIRS)}")

    print("\n" + "=" * 92)
    print("Crypto false-accept (bound teoretis): komitmen Ascon-Hash 256-bit,")
    print("tabrakan preimage kedua ~ 2^-128 (birthday). Bukan diukur, sifatnya bound.")
    print("=" * 92)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
