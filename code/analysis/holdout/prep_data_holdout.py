#!/usr/bin/env python3
"""Siapkan data_holdout/ dari revisi/skenariorevisi/ (READ-ONLY terhadap sumber dan files/).

Tata letak meniru files/indoor/<SKENARIO>/{Alice,Bob,Eve}/:
  Alice/<id>_alice_sender.csv    salinan byte-identik
  Bob/<id>_bob_receiver.csv      salinan byte-identik
  Eve/<id>_charlie_sniffer.csv   salinan byte-identik
  Eve/<id>_eve_alice.csv         baris sniffer dengan ip.src == 10.10.0.1 (arah Alice)
  Eve/<id>_eve_bob.csv           baris sniffer dengan ip.src == 10.10.0.2 (arah Bob)
Aturan pemecahan Eve = aturan yang mereproduksi BYTE-IDENTIK kedelapan berkas
files/indoor/*/Eve/*_eve_{alice,bob}.csv dari *_charlie_sniffer.csv (diverifikasi di
self-check di bawah): filter ip.src saja, csv.writer bawaan (tanpa kutip, CRLF), header utuh.
Tidak ada baris lain yang dibuang atau diubah (retry, IP asing, RSSI kosong tetap ada),
supaya jalur primer = pipeline apa adanya (CONFIG_FROZEN §2).
Menulis MANIFEST.csv (sha256 sumber dan keluaran).
"""
import csv, hashlib, io, os, shutil, sys
import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
ROOT = _AR.ROOT
SRC = f'{ROOT}/revisi/skenariorevisi'
DST = f'{ROOT}/data_holdout_rebuilt'   # frozen: {ROOT}/data_holdout; compare with data/holdout/
SESS = {
    'HO_LAB1':    'LAB1-LOS-Statis-H1-26Sep',
    'HO_KORIDOR': 'Koridor-LOS-AliceMobile-H1-26Sep',
    'HO_NLOS1':   '1Tembok-NLOS-AliceMobile-H1-26Sep',
    'HO_A1': 'Outdoor-A-DualMobile-28Sep/A1-Outdoor-DualMobile-10m-H1-28Sep',
    'HO_A2': 'Outdoor-A-DualMobile-28Sep/A2-Outdoor-DualMobile-15m-H1-28Sep',
    'HO_A3': 'Outdoor-A-DualMobile-28Sep/A3-Outdoor-DualMobile-Perimeter-H1-28Sep',
    'HO_B1': 'Outdoor-B-MobileStatic-27Sep/B1-Outdoor-MobileStatic-10m-H1-28Sep',
    'HO_B2': 'Outdoor-B-MobileStatic-27Sep/B2-Outdoor-MobileStatic-20m-H1-28Sep',
    'HO_B3': 'Outdoor-B-MobileStatic-27Sep/B3-Outdoor-MobileStatic-30m-H1-28Sep',
    'HO_B4': 'Outdoor-B-MobileStatic-27Sep/B4-Outdoor-MobileStatic-40m-H1-28Sep',
}
IP = {'alice': '10.10.0.1', 'bob': '10.10.0.2'}

def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()

def split(sniffer, ip):
    rows = list(csv.reader(open(sniffer, newline='')))
    i = rows[0].index('ip.src')
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(rows[0]); w.writerows(r for r in rows[1:] if r[i] == ip)
    return buf.getvalue().encode()

def selfcheck():
    ind = f'{ROOT}/files/indoor'
    for sc, pre in [('LOS_LAB1','LAB1'),('LOS_Koridor','Koridor'),('NLOS_1Tembok','1Tembok'),('NLOS_2Tembok','2Tembok')]:
        for who in ('alice', 'bob'):
            got = split(f'{ind}/{sc}/Eve/{pre}_charlie_sniffer.csv', IP[who])
            assert got == open(f'{ind}/{sc}/Eve/{pre}_eve_{who}.csv', 'rb').read(), (sc, who)
    print('selfcheck: aturan pemecahan mereproduksi 8/8 berkas Eve lama byte-identik')

if __name__ == '__main__':
    selfcheck()
    man = [('sesi', 'peran', 'keluaran', 'sumber', 'sha256_sumber', 'sha256_keluaran', 'baris_data')]
    for key, rel in SESS.items():
        rid = os.path.basename(rel); s = f'{SRC}/{rel}'
        for sub in ('Alice', 'Bob', 'Eve'): os.makedirs(f'{DST}/{key}/{sub}', exist_ok=True)
        for role, sub, suf in (('alice', 'Alice', 'alice_sender'), ('bob', 'Bob', 'bob_receiver'), ('charlie', 'Eve', 'charlie_sniffer')):
            src = f'{s}/{rid}_{suf}.csv'; out = f'{DST}/{key}/{sub}/{rid}_{suf}.csv'
            shutil.copyfile(src, out)
            assert sha(src) == sha(out)
            man.append((key, role, os.path.relpath(out, ROOT), os.path.relpath(src, ROOT), sha(src), sha(out), sum(1 for _ in open(out)) - 1))
        sn = f'{s}/{rid}_charlie_sniffer.csv'
        for who in ('alice', 'bob'):
            out = f'{DST}/{key}/Eve/{rid}_eve_{who}.csv'
            open(out, 'wb').write(split(sn, IP[who]))
            man.append((key, f'eve_{who}(ip.src={IP[who]})', os.path.relpath(out, ROOT), os.path.relpath(sn, ROOT), sha(sn), sha(out), sum(1 for _ in open(out)) - 1))
    with open(f'{DST}/MANIFEST.csv', 'w', newline='') as f: csv.writer(f).writerows(man)
    for r in man[1:]: print(*r[:3], r[6])
