# Skenario 3 (hold-out revisi): LAB1, LOS, semua node STATIS

- Nama folder / tag run : `LAB1-LOS-Statis-H1-26Sep`
- Tanggal               : 2026-09-26 malam (hari berbeda dari sesi 23 Agu 2026)
- Mengulang             : skenario C naskah (laboratorium, LOS, statis), data lama di `skenarioLOSLab\LAB1`
- Pengaturan analisis   : sama dengan Koridor dan 1Tembok, lihat
  `..\1Tembok-NLOS-AliceMobile-H1-26Sep\PENJELASAN_PENGATURAN.md`

## Rencana yang ditetapkan SEBELUM run (pra-deklarasi)
Ditulis sebelum data apa pun direkam. Semua run di bawah dilaporkan apa pun hasilnya; tidak ada run yang
dibuang karena hasilnya jelek.

| Run | Tag | Yang diubah | Tujuan |
|---|---|---|---|
| 1 (wajib) | `LAB1-LOS-Statis-H1-26Sep` | Tidak ada, posisi sama persis dengan 23 Agu | Hold-out kondisi statis (R1-3, R2-2), pembanding langsung sesi 23 Agu, menguji klaim Sec. 7.7.3 (indoor fails open) pada data baru |
| 2 (bila dilanjutkan) | `LAB1-LOS-Statis-EveGeser-H1-26Sep` | Hanya Eve, dipindah sekitar 2 ubin (1,23 m) ke samping dari Alice, tidak di garis Alice-Bob | Penempatan baru (R2-4) dan posisi Eve di luar jarak sangat dekat (kualifikasi Sec. 6.1.1) |

**Keputusan (diambil saat Run 1 berjalan, sebelum hasil Run 1 dilihat): Run 2 TIDAK dilaksanakan.**
Alasan: reviewer tidak meminta Eve dipindah secara spesifik; R2-4 hanya menyebut "placements" secara umum,
yang dicakup oleh empat geometri berbeda pada data 23 Agu. Revisi berpatokan pada permintaan reviewer.

Satu variabel per run. Tukar dongle dan tukar posisi Pi sengaja TIDAK dilakukan (radio sama model, tidak
menambah variasi perangkat yang bermakna).

## Peran (semua DIAM)
| Node | Perangkat | Posisi |
|---|---|---|
| Alice (pengirim) | Raspberry Pi 4, AR9271 | posisi 23 Agu |
| Bob (penerima) | Raspberry Pi 5, AR9271 | posisi 23 Agu, 9 ubin (5,5 m) dari Alice, LOS |
| Eve / Charlie | VM Ubuntu di laptop, AR9271 passthrough | Run 1: 19 cm dari Alice (seperti 23 Agu) |

## Geometri (dari `New folder\3.png` dan `footagelokasi\informasitataletaklab.txt`)
- Ruang laboratorium sekitar 12 x 12 ubin (ubin 61,5 cm)
- Alice ke Bob 9 ubin; AP TP-Link lab sekitar 1,55 m dari Bob (tidak dipakai untuk pengukuran)
- Kondisi statis alami: tidak ada node yang sengaja digerakkan. Orang yang lewat dicatat.

## Protokol ukur
Sama dengan sesi lain: IBSS `asmodeus` kanal 11, ICMP 10 pps, 6000 paket, sekitar 604 s, CSV 14 kolom,
pairing per `icmp.seq`. QC TANPA syarat ayunan RSSI (statis, sd rendah memang wajar).

## Catatan lapangan
- Tidak ada node, laptop, atau benda yang dipindah antara smoke test (20:34) dan run (20:37)
- Tidak ada orang bergerak di ruangan selama run
- Pintu lab tertutup; AC dan AP TP-Link dalam keadaan sama seperti sebelumnya (tidak diubah)
