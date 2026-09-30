#!/usr/bin/env python3
"""R44 — false-accept dan reliabilitas end-to-end atas SELURUH ronde announced.

Menutup celah yang R35 akui sendiri ("Yang TIDAK saya periksa" butir 1): R35
hanya menghitung admit/abort dari bendera status+hash_match dan mengambil klaim
KDR 0% apa adanya. Skrip ini membandingkan PIN ronde admitted terhadap ground
truth Alice, baris demi baris.

JEBAKAN KOLOM: yang sebanding dengan `original_PIN_binary` Alice adalah
`bob_raw_PIN_binary`, BUKAN `bob_unshuffled_PIN_binary` (yang masih terpermutasi).
Penamaan ini terbalik dari intuisi dan pernah jadi akar bug KDR.

Read-only. Jalankan: python3 analisis/r44_falseaccept_butir5.py
"""
import csv, os, math, sys

import analysis_root as _AR
BASE = os.path.join(_AR.ROOT,
                    "hasil", "harvest.prev")


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h) * 100, min(1.0, c + h) * 100)


def cp_upper_zero(n, alpha=0.05):
    """Batas atas Clopper-Pearson eksak untuk 0 kejadian dari n percobaan."""
    return (1 - alpha ** (1 / n)) * 100


def scan():
    sessions = [d for d in sorted(os.listdir(BASE)) if "_EVE_" not in d]
    out = []
    for s in sessions:
        alice = {r['block_idx']: r['original_PIN_binary']
                 for r in csv.DictReader(open(f"{BASE}/{s}/alice_groundtruth_PINs.csv"))}
        adm = match = mismatch = bits = bitdiff = corrected = 0
        for r in csv.DictReader(open(f"{BASE}/{s}/bob_decapsulation_results.csv")):
            if r.get('status') != 'SUCCESS' or r.get('hash_match') != 'YES':
                continue
            adm += 1
            if r.get('corrected') == 'YES':
                corrected += 1
            pa = alice.get(r['block_idx'], '')
            pb = r.get('bob_raw_PIN_binary', '')
            if pa and pa == pb:
                match += 1
            else:
                mismatch += 1
            n = min(len(pa), len(pb))
            bits += n
            bitdiff += sum(1 for i in range(n) if pa[i] != pb[i])
        out.append(dict(sess=s, announced=len(alice), admitted=adm, match=match,
                        mismatch=mismatch, bits=bits, bitdiff=bitdiff,
                        corrected=corrected))
    return out


rows = scan()
OUT = {k: sum(r[k] for r in rows)
       for k in ('announced', 'admitted', 'match', 'mismatch', 'bits', 'bitdiff', 'corrected')}
OUTDOOR = [r for r in rows if not r['sess'].startswith('IN_')]
INDOOR = [r for r in rows if r['sess'].startswith('IN_')]

print("=" * 74)
print("R44 — false-accept dan abort atas seluruh ronde announced")
print("=" * 74)
print(f"\n{'sesi':<12} {'ann':>4} {'adm':>4} {'PIN cocok':>9} {'beda':>5} "
      f"{'swap':>5} {'bit L1':>7} {'bit beda':>8}")
for r in rows:
    print(f"{r['sess']:<12} {r['announced']:>4} {r['admitted']:>4} {r['match']:>9} "
          f"{r['mismatch']:>5} {r['corrected']:>5} {r['bits']:>7} {r['bitdiff']:>8}")
print("-" * 74)
print(f"{'TOTAL':<12} {OUT['announced']:>4} {OUT['admitted']:>4} {OUT['match']:>9} "
      f"{OUT['mismatch']:>5} {OUT['corrected']:>5} {OUT['bits']:>7} {OUT['bitdiff']:>8}")

print("\n[A] Abort probability atas SELURUH ronde announced (Wilson 95%)")
for name, grp in (("outdoor, tujuh sesi", OUTDOOR), ("indoor, empat sesi", INDOOR),
                  ("sebelas sesi", rows)):
    n = sum(r['announced'] for r in grp)
    adm = sum(r['admitted'] for r in grp)
    lo, hi = wilson(n - adm, n)
    print(f"  {name:<22} {n - adm:>3}/{n:<4} = {100*(n-adm)/n:6.2f}%  [{lo:5.2f}, {hi:5.2f}]")
n, adm = OUT['announced'], OUT['admitted']
lo, hi = wilson(adm, n)
print(f"  {'admit rate':<22} {adm:>3}/{n:<4} = {100*adm/n:6.2f}%  [{lo:5.2f}, {hi:5.2f}]")

print("\n[B] False-accept: ronde admitted yang PIN-nya BEDA dari ground truth Alice")
print(f"  teramati: {OUT['mismatch']} dari {OUT['admitted']} ronde admitted")
print(f"  bit Layer-1 dibandingkan {OUT['bits']}, beda {OUT['bitdiff']}")
if OUT['mismatch'] == 0:
    print(f"  batas atas 95% Clopper-Pearson, {OUT['admitted']} percobaan : "
          f"{cp_upper_zero(OUT['admitted']):.3f}%")
    print(f"  batas atas 95% Clopper-Pearson, {OUT['announced']} percobaan : "
          f"{cp_upper_zero(OUT['announced']):.3f}%")
    print(f"  bound kripto komitmen Ascon-Hash 256-bit          : ~2^-128 = {2**-128:.2e}")
else:
    print("  ADA FALSE-ACCEPT — periksa sebelum memakai angka mana pun.")
    sys.exit(1)

print(f"\n[C] Dari {OUT['admitted']} ronde admitted, {OUT['corrected']} lewat swap search, "
      f"{OUT['admitted'] - OUT['corrected']} inversi langsung.")
