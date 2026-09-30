#!/usr/bin/env python3
"""Compare Bob's per-round decapsulation records between a reference harvest and a new run.

    compare_rounds.py REF_HARVEST NEW_HARVEST [SCENARIO ...]

Each harvest holds one directory per scenario with bob_decapsulation_results.csv. Scenario
directories (either side) may be named <S>, <S>_<HHMMSS> (results/bagian4/harvest_mean32x) or harvest_<S>.
Only the columns that do not depend on the fresh CSPRNG PIN are compared; the PIN and payload
columns differ on every run by design. Exit status 0 only if every scenario is identical.
"""
import csv, glob, os, sys

COLS = ['block_idx', 'block_range', 'accumulated_bins', 'hash_match', 'status', 'corrected',
        'recovery_attempts', 'reason', 'ro_digest_hex']
CSV = 'bob_decapsulation_results.csv'


def ref_dir(root, s):
    hits = [d for d in [os.path.join(root, s), os.path.join(root, 'harvest_' + s)] if os.path.isdir(d)]
    hits += [d for d in glob.glob(os.path.join(root, s + '_*')) if d[len(root) + len(s) + 2:].isdigit()]
    return hits[0] if len(hits) == 1 else None


def rows(path):
    with open(path, newline='') as f:
        return [tuple(r[c] for c in COLS) for r in csv.DictReader(f)]


def main(ref, new, scenarios):
    scenarios = scenarios or sorted(d for d in os.listdir(new) if os.path.isdir(os.path.join(new, d)))
    ok_all, total = True, 0
    for s in scenarios:
        rd, nd = ref_dir(ref, s), ref_dir(new, s)
        if rd is None or nd is None or not os.path.exists(os.path.join(rd, CSV)) or not os.path.exists(os.path.join(nd, CSV)):
            print(f"{s:16s} MISSING (ref={rd}, new={nd})"); ok_all = False; continue
        a, b = rows(os.path.join(rd, CSV)), rows(os.path.join(nd, CSV))
        total += len(a)
        if a == b:
            print(f"{s:16s} IDENTICAL {len(a):4d} rounds"); continue
        ok_all = False
        print(f"{s:16s} DIFFERENT ref={len(a)} rounds new={len(b)} rounds")
        for i, (x, y) in enumerate(zip(a, b)):
            for c, u, v in zip(COLS, x, y):
                if u != v:
                    print(f"    row {i} {c}: ref={u[:40]} new={v[:40]}")
    print(f"{'ALL IDENTICAL' if ok_all else 'NOT IDENTICAL'}: {len(scenarios)} scenarios, {total} reference rounds")
    return 0 if ok_all else 1


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3:]))
