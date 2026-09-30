#!/usr/bin/env python3
"""R33 — siapkan berkas target untuk pencacah C.

Memakai primitif TEPERCAYA dari attack_poc.py (byte-identik dengan pipeline hidup)
untuk menghitung payload publik dan komitmen c tiap ronde sah, lalu menuliskannya
ke berkas datar yang dibaca enumerate.c. RO/PIN sebenarnya ikut ditulis HANYA untuk
gerbang kebenaran di sisi C; pencacah tidak boleh membacanya sebelum menemukan.

Luring penuh. Tidak menyentuh Bob, tidak menyentuh files/.
"""
import csv, glob, hashlib, sys, ascon

L = 256


def seedb(a, b):
    return ascon.hash((','.join(map(str, a)) + '|' + ','.join(map(str, b))).encode(),
                      variant='Ascon-Hash', hashlength=32)


def pat(s, n):
    st = hashlib.shake_256(s).digest(16 * n)
    p = list(range(n))
    for i in range(n - 1, 0, -1):
        j = int.from_bytes(st[16 * i:16 * i + 16], 'big') % (i + 1)
        p[i], p[j] = p[j], p[i]
    return p


def mask(s, n):
    st = hashlib.shake_256(s + b'|PINMASK|v1').digest((n + 7) // 8)
    return ''.join(format(x, '08b') for x in st)[:n]


def xo(a, b):
    return ''.join('1' if x != y else '0' for x, y in zip(a, b))


def publish(pin, a, b):
    s = seedb(a, b)
    p = pat(s, L)
    sh = [''] * L
    for i, q in enumerate(p):
        sh[i] = pin[q]
    return xo(''.join(sh), mask(s, L)), \
        ascon.hash(pin.encode(), variant='Ascon-Hash', hashlength=32).hex()


def cay(a, b):
    n = len(a)
    pos = {v: i for i, v in enumerate(b)}
    pm = [pos[x] for x in a]
    sn = [False] * n
    c = 0
    for i in range(n):
        if not sn[i]:
            c += 1
            j = i
            while not sn[j]:
                sn[j] = True
                j = pm[j]
    return n - c


def main(out):
    rows = []
    for f in sorted(glob.glob('hasil/harvest/*/alice_groundtruth_PINs.csv')):
        if 'EVE' in f:
            continue
        sess = f.split('/')[2]
        for r in csv.DictReader(open(f)):
            a = [int(x) for x in r['RO1'].split(',')]
            b = [int(x) for x in r['RO2'].split(',')]
            if len(a) != 8 or len(b) != 8:
                continue  # pencacah 8! hanya untuk M=8
            pin = r['original_PIN_binary']
            payload, c = publish(pin, a, b)
            rows.append((sess, r['block_idx'], cay(a, b), payload, c,
                         ','.join(map(str, a)), ','.join(map(str, b)), pin))
    with open(out, 'w') as fh:
        fh.write(f"{len(rows)}\n")
        for sess, bi, d, payload, c, a, b, pin in rows:
            fh.write(f"{sess}\t{bi}\t{d}\t{payload}\t{c}\t{a}\t{b}\t{pin}\n")
    dist = {}
    for r in rows:
        dist[r[2]] = dist.get(r[2], 0) + 1
    print(f"{len(rows)} ronde M=8 ditulis ke {out}")
    print("sebaran jarak Cayley RO1-RO2:",
          {k: dist[k] for k in sorted(dist)})


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'targets.tsv')
