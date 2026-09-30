# Skenario 2 (hold-out revisi): 1Tembok, NLOS, Alice bergerak

- Nama folder / tag run : `1Tembok-NLOS-AliceMobile-H1-26Sep`
- Tanggal               : 2026-09-26 (sesi hold-out, hari berbeda dari sesi 23 Agu 2026)
- Mengulang             : skenario E naskah (1 tembok), data lama di `skenarioNLOSS\1Tembok`
- Pengaturan analisis   : sama dengan skenario Koridor, lihat `PENJELASAN_PENGATURAN.md` di folder ini

## Peran dan gerak
| Node | Perangkat | Status |
|---|---|---|
| Alice (pengirim) | Raspberry Pi 4, AR9271 | BERGERAK di koridor, maju-mundur antara titik terjauh (4,92 m = 8 ubin dari Eve) dan dekat Eve, jalan santai, Pi dipegang |
| Bob (penerima) | Raspberry Pi 5, AR9271 | DIAM di Room B, di balik 1 tembok |
| Eve / Charlie (penyadap pasif) | VM Ubuntu di laptop, AR9271 passthrough | DIAM di koridor, di depan Room B |

## Geometri (dari `New folder\5.png`, ubin 61,5 cm)
- Alice ke Bob di titik terjauh : 6,25 m, melewati 1 tembok
- Alice ke Eve di titik terjauh : 4,92 m (8 ubin); lintasan Alice sekitar 5 m ke arah Eve
- Eve ke Bob                    : 3,86 m, melewati tembok; saat Alice dekat Eve, jarak Alice-Bob sekitar 3,9 m
- Posisi node sama dengan 23 Agu
- Pintu Room B: TERTUTUP saat sesi ini (kondisi 23 Agu tidak tercatat). Room B ruangan kedap suara.

## Protokol ukur
Sama dengan Koridor: IBSS `asmodeus` kanal 11, ICMP 10 pps, 6000 paket, sekitar 604 s, CSV 14 kolom, pairing per `icmp.seq`.

## Uji sebelum run
- Smoke 60 paket (19:49) dan tes 300 paket (19:55), Alice diam: Alice/Bob 99,7%, loss 0,33%,
  RSSI Alice/Bob sekitar -64 dBm (23 Agu sekitar -52 s.d. -56 dBm, turun 8 s.d. 12 dB).
- Cakupan Eve hanya 65 s.d. 67% per arah (23 Agu sekitar 81 s.d. 83%), padahal RSSI Eve kuat (A-E -42 dBm)
  dan dumpcap 0 drop. Dugaan: kanal 11 sangat ramai malam ini, Eve pasif tidak bisa meminta kirim ulang.
  Diputuskan lanjut dan dicatat sebagai keterbatasan.
- Data uji ada di `holdout\1TembokSmoke` dan `holdout\1TembokEveTest`, bukan bagian hold-out.
