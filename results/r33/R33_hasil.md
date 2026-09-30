# R33 — pengukuran entropi efektif gerbang rank-order, 78 ronde

Dihasilkan otomatis oleh `parse_r33.py` dari `enumerate` (C, OpenSSL SHAKE +
Ascon-Hash tulis-tangan, byte-identik pipeline). Luring penuh, nol Bob.

Gerbang kebenaran: tiap PIN yang dipulihkan dicocokkan ground truth; 
ronde salah-pulih = **0** (harus 0).

## Ringkas

- Ronde diuji: **78**
- Dipulihkan dalam anggaran (100,000,000 kandidat ~ 2^26.6): **57** (73.1%)
- Kena batas anggaran (ekor mahal, >=2^26.6): **21**
- Kandidat sampai pulih: min 1 (2^0.0), median 862,964 (2^19.7), maks 95,413,445 (2^26.5)

## Sebaran menurut jarak Cayley RO1-RO2 sebenarnya

| d | ronde | dipulihkan | median kandidat | median log2 |
|---|---|---|---|---|
| 0 | 14 | 14/14 | 11,770 | 2^13.5 |
| 1 | 19 | 19/19 | 522,155 | 2^19.0 |
| 2 | 14 | 14/14 | 2,778,982 | 2^21.4 |
| 3 | 7 | 7/7 | 37,578,245 | 2^25.2 |
| 4 | 6 | 3/6 | 93,402,916 | 2^26.5 |
| 5 | 7 | 0/7 | 0 | - |
| 6 | 7 | 0/7 | 0 | - |
| 7 | 4 | 0/4 | 0 | - |

## Entropi efektif kumulatif (fraksi ronde jatuh di bawah ambang)

| ambang | ronde jatuh <= ambang | fraksi |
|---|---|---|
| 2^15 | 12 | 15.4% |
| 2^18 | 18 | 23.1% |
| 2^21 | 39 | 50.0% |
| 2^24 | 48 | 61.5% |
| 2^27 | 57 | 73.1% |
| 2^30 | 57 | 73.1% |
| 2^31 | 57 | 73.1% |

Bound reviewer (butir 1): (8!)^2 = 2^30.6 per ronde. Pengukuran ini
menunjukkan mayoritas ronde jatuh **jauh di bawah** itu -- konsekuensi
korelasi RO1/RO2 (Cayley rerata 2.53 lawan 6.0 acak, R31).

## Tabel penuh per ronde

| sesi | blok | d | dipulihkan | kandidat | log2 | detik | gerbang |
|---|---|---|---|---|---|---|---|
| AULIA_S1 | 10 | 0 | ya | 16,834 | 2^14.0 | 1.1 | OK |
| AULIA_S2 | 5 | 1 | ya | 190,049 | 2^17.5 | 16.9 | OK |
| AULIA_S2 | 11 | 3 | ya | 49,597,231 | 2^25.6 | 3486.7 | OK |
| AULIA_S2 | 17 | 5 | >=anggaran | 100,000,000 | 2^26.6 | 7275.7 | - |
| AULIA_S3 | 8 | 2 | ya | 1,289,721 | 2^20.3 | 91.5 | OK |
| AULIA_S3 | 14 | 2 | ya | 3,611,103 | 2^21.8 | 256.0 | OK |
| IN_KORIDOR | 8 | 3 | ya | 92,649,141 | 2^26.5 | 6464.7 | OK |
| IN_KORIDOR | 18 | 0 | ya | 23,586 | 2^14.5 | 1.8 | OK |
| IN_KORIDOR | 27 | 2 | ya | 4,996,897 | 2^22.3 | 365.9 | OK |
| IN_KORIDOR | 34 | 0 | ya | 34,464 | 2^15.1 | 2.8 | OK |
| IN_KORIDOR | 42 | 2 | ya | 4,970,347 | 2^22.2 | 349.1 | OK |
| IN_KORIDOR | 51 | 0 | ya | 10,099 | 2^13.3 | 0.7 | OK |
| IN_KORIDOR | 57 | 1 | ya | 325,298 | 2^18.3 | 23.0 | OK |
| IN_KORIDOR | 64 | 2 | ya | 4,215,597 | 2^22.0 | 285.7 | OK |
| IN_KORIDOR | 72 | 2 | ya | 1,447,534 | 2^20.5 | 107.5 | OK |
| IN_KORIDOR | 81 | 1 | ya | 43,719 | 2^15.4 | 2.0 | OK |
| IN_KORIDOR | 90 | 2 | ya | 2,489,200 | 2^21.2 | 158.7 | OK |
| IN_KORIDOR | 97 | 1 | ya | 1,149,640 | 2^20.1 | 81.4 | OK |
| IN_KORIDOR | 103 | 1 | ya | 510,862 | 2^19.0 | 38.3 | OK |
| IN_KORIDOR | 113 | 3 | ya | 36,562,989 | 2^25.1 | 2615.4 | OK |
| IN_KORIDOR | 120 | 1 | ya | 471,206 | 2^18.8 | 33.4 | OK |
| IN_LAB1 | 13 | 2 | ya | 1,173,148 | 2^20.2 | 87.5 | OK |
| IN_LAB1 | 19 | 6 | >=anggaran | 100,000,000 | 2^26.6 | 7167.5 | - |
| IN_LAB1 | 25 | 0 | ya | 1 | 2^0.0 | 0.0 | OK |
| IN_LAB1 | 31 | 7 | >=anggaran | 100,000,000 | 2^26.6 | 7245.5 | - |
| IN_LAB1 | 37 | 7 | >=anggaran | 100,000,000 | 2^26.6 | 7106.1 | - |
| IN_LAB1 | 51 | 0 | ya | 17,731 | 2^14.1 | 1.4 | OK |
| IN_LAB1 | 57 | 4 | ya | 93,398,109 | 2^26.5 | 6511.9 | OK |
| IN_LAB1 | 63 | 3 | ya | 37,578,245 | 2^25.2 | 2786.3 | OK |
| IN_LAB1 | 74 | 4 | >=anggaran | 100,000,000 | 2^26.6 | 6531.0 | - |
| IN_LAB1 | 80 | 4 | >=anggaran | 100,000,000 | 2^26.6 | 6532.2 | - |
| IN_LAB1 | 89 | 2 | ya | 1,177,021 | 2^20.2 | 82.7 | OK |
| IN_LAB1 | 98 | 0 | ya | 13,441 | 2^13.7 | 0.5 | OK |
| IN_LAB1 | 107 | 6 | >=anggaran | 100,000,000 | 2^26.6 | 6486.4 | - |
| IN_LAB1 | 113 | 5 | >=anggaran | 100,000,000 | 2^26.6 | 6721.8 | - |
| IN_LAB1 | 119 | 0 | ya | 1 | 2^0.0 | 0.0 | OK |
| IN_NLOS1 | 8 | 2 | ya | 3,068,764 | 2^21.5 | 213.0 | OK |
| IN_NLOS1 | 16 | 1 | ya | 702,654 | 2^19.4 | 47.6 | OK |
| IN_NLOS1 | 33 | 0 | ya | 40,054 | 2^15.3 | 3.0 | OK |
| IN_NLOS1 | 41 | 5 | >=anggaran | 100,000,000 | 2^26.6 | 6540.1 | - |
| IN_NLOS1 | 53 | 0 | ya | 16,473 | 2^14.0 | 0.7 | OK |
| IN_NLOS1 | 60 | 1 | ya | 936,517 | 2^19.8 | 62.8 | OK |
| IN_NLOS1 | 68 | 1 | ya | 617,047 | 2^19.2 | 36.6 | OK |
| IN_NLOS1 | 76 | 1 | ya | 851,370 | 2^19.7 | 58.4 | OK |
| IN_NLOS1 | 84 | 4 | >=anggaran | 100,000,000 | 2^26.6 | 6598.8 | - |
| IN_NLOS1 | 90 | 1 | ya | 522,155 | 2^19.0 | 27.2 | OK |
| IN_NLOS1 | 99 | 5 | >=anggaran | 100,000,000 | 2^26.6 | 6428.0 | - |
| IN_NLOS1 | 107 | 2 | ya | 6,691,942 | 2^22.7 | 406.8 | OK |
| IN_NLOS1 | 115 | 1 | ya | 121,328 | 2^16.9 | 6.4 | OK |
| IN_NLOS2 | 15 | 1 | ya | 1,148,498 | 2^20.1 | 69.0 | OK |
| IN_NLOS2 | 23 | 7 | >=anggaran | 100,000,000 | 2^26.6 | 6366.1 | - |
| IN_NLOS2 | 29 | 0 | ya | 1 | 2^0.0 | 0.0 | OK |
| IN_NLOS2 | 41 | 5 | >=anggaran | 100,000,000 | 2^26.6 | 6365.2 | - |
| IN_NLOS2 | 47 | 5 | >=anggaran | 100,000,000 | 2^26.6 | 6461.8 | - |
| IN_NLOS2 | 56 | 2 | ya | 6,316,240 | 2^22.6 | 399.6 | OK |
| IN_NLOS2 | 62 | 0 | ya | 1 | 2^0.0 | 0.0 | OK |
| IN_NLOS2 | 68 | 6 | >=anggaran | 100,000,000 | 2^26.6 | 6242.5 | - |
| IN_NLOS2 | 74 | 4 | ya | 95,413,445 | 2^26.5 | 5962.4 | OK |
| IN_NLOS2 | 80 | 6 | >=anggaran | 100,000,000 | 2^26.6 | 6465.6 | - |
| IN_NLOS2 | 86 | 6 | >=anggaran | 100,000,000 | 2^26.6 | 6377.2 | - |
| IN_NLOS2 | 92 | 0 | ya | 1 | 2^0.0 | 0.0 | OK |
| IN_NLOS2 | 98 | 4 | ya | 93,402,916 | 2^26.5 | 5599.6 | OK |
| IN_NLOS2 | 104 | 2 | ya | 1,170,248 | 2^20.2 | 72.6 | OK |
| IN_NLOS2 | 110 | 6 | >=anggaran | 100,000,000 | 2^26.6 | 5839.9 | - |
| IN_NLOS2 | 116 | 2 | ya | 1,246,602 | 2^20.2 | 83.7 | OK |
| IN_NLOS2 | 122 | 5 | >=anggaran | 100,000,000 | 2^26.6 | 5383.6 | - |
| IN_NLOS2 | 128 | 3 | ya | 14,215,069 | 2^23.8 | 901.2 | OK |
| IN_NLOS2 | 134 | 7 | >=anggaran | 100,000,000 | 2^26.6 | 5396.3 | - |
| IN_NLOS2 | 140 | 6 | >=anggaran | 100,000,000 | 2^26.6 | 5059.0 | - |
| MITA_S1 | 7 | 1 | ya | 359,074 | 2^18.5 | 24.3 | OK |
| MITA_S1 | 17 | 1 | ya | 132,752 | 2^17.0 | 9.6 | OK |
| MITA_S1 | 24 | 0 | ya | 19 | 2^4.2 | 0.0 | OK |
| MITA_S2 | 10 | 1 | ya | 1,085,963 | 2^20.1 | 79.2 | OK |
| MITA_S2 | 21 | 1 | ya | 862,964 | 2^19.7 | 50.4 | OK |
| MITA_S3 | 9 | 3 | ya | 19,389,505 | 2^24.2 | 1218.0 | OK |
| MITA_S3 | 22 | 3 | ya | 62,881,891 | 2^25.9 | 3302.2 | OK |
| MITA_S4 | 6 | 1 | ya | 608,686 | 2^19.2 | 41.4 | OK |
| MITA_S4 | 16 | 1 | ya | 352,356 | 2^18.4 | 23.1 | OK |

## Gerbang: semua pemulihan cocok ground truth. Kripto C terverifikasi.
