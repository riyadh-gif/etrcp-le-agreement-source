# README FINAL: 1Tembok NLOS, Alice bergerak (sesi hold-out revisi, 26 Sep 2026)

Status: **SELESAI, QC LULUS**. Data lama 23 Agu (`skenarioNLOSS\1Tembok`) tidak disentuh.
Apa yang dilakukan dan pengaturan yang diuji (tanpa angka, untuk revisi naskah): `PENJELASAN_PENGATURAN.md`.

## 1. Ringkasan
Sesi ini mengulang skenario E naskah (1 tembok, Alice bergerak) di hari yang berbeda, dengan protokol ukur
yang sama, sebagai data baru dan independen untuk menguji konfigurasi analisis Sec. 7.7 (mean/bin-32).
Bersama sesi Koridor hari yang sama, hold-out indoor mencakup satu kondisi LOS dan satu NLOS.

## 2. Usaha untuk menjawab reviewer, dibanding data sebelumnya
| Permintaan reviewer | Data 23 Agu | Sesi ini (26 Sep) |
|---|---|---|
| **R1-3, R2-2**: konfigurasi dibekukan lalu diuji di data indoor BARU | Dipakai untuk memilih dan menilai konfigurasi | Data baru, direkam setelah konfigurasi tertulis di naskah |
| **R2-4**: sesi independen lintas hari, penempatan, kondisi kanal | Satu sesi | Hari berbeda, unit dongle Bob berbeda, kondisi kanal berbeda (pintu Room B tertutup, kanal 11 jauh lebih ramai). Penempatan SAMA |
| **R1-2, R2-7**: pairing tingkat paket, retry, jalur capture sama | Sudah ada | Dipertahankan: `icmp.seq`, retry, TA/RA, ekspor 14 kolom identik, `probe-scenario.sh` identik di 3 node |
| **R1-2**: jam sinkron | Tidak diverifikasi | Jam ketiga node diverifikasi sinkron NTP |
| **R1-7**: artefak | Log per node | Log per node + `run_log.txt` + `gate_report.json` + `STATUS.md` |
| Dokumentasi mobilitas | Gerak Alice tidak tercatat | Protokol gerak tertulis (bagian 3) |

## 3. Apa yang SAMA dengan data 23 Agu
- Skenario fisik: Bob diam di Room B di balik 1 tembok, Eve diam di koridor, Alice bergerak linear di koridor.
- Posisi node dan lintasan: sama dengan 23 Agu. Ubin 61,5 cm.
- Geometri: Alice-Bob 6,25 m di titik terjauh (lewat tembok), Alice-Eve 4,92 m (8 ubin), Eve-Bob 3,86 m.
- Perangkat: Alice Pi 4, Bob Pi 5, Eve VM + USB passthrough, AR9271 di ketiganya.
- Link dan probing: IBSS `asmodeus` kanal 11, 20 MHz, TX 20 dBm, ICMP 10 pps, 6000 paket, sekitar 604 s.
- Format data: pcapng, CSV 14 kolom, summary, ping.txt, dumpcap.log per node.

## 4. Apa yang BERBEDA
| Hal | 23 Agu | 26 Sep |
|---|---|---|
| Tanggal dan jam | 23 Agu 2026 | 26 Sep 2026, capture 20:01:01 s.d. sekitar 20:11 WIB |
| Pintu Room B (ruang kedap suara) | Tidak tercatat | Tertutup |
| Dongle Bob | MAC `c4:e9:84:0f:1d:16` | Unit lain, MAC `60:e3:27:0d:b1:e6` |
| Jaringan manajemen | Hotspot A55 | Router Huawei B313 |
| Kepadatan kanal 11 | Lebih sepi | Jauh lebih ramai (pcap 143 s.d. 214 MB per node, 405 ribu s.d. 573 ribu frame) |
| Protokol gerak Alice | Tidak terdokumentasi | Maju-mundur antara titik terjauh (4,92 m dari Eve) dan dekat Eve, jalan santai, Pi dipegang |
| Jumlah paket | 6000 | 6000 (sama) |

## 5. Hasil sesi ini dibanding 23 Agu (statistik sinyal, BUKAN hasil kunci)
| Metrik | 23 Agu | 26 Sep |
|---|---|---|
| Packet loss (ping Alice) | 0,27% | 2,05% |
| Sampel RSSI Alice / Bob (unik per `icmp.seq`) | 5881 / 5887 | 5791 / 5831 |
| Pairing Alice-Bob per `icmp.seq` | 98,0% | 96,5% |
| rho_AB (Pearson, per `icmp.seq`) | 0,919 | 0,961 |
| Selisih rata-rata abs Alice-Bob | 3,83 dB | 1,01 dB (81,5% dalam 1 dB) |
| sd RSSI Alice / Bob | sekitar 5,6 dB | 5,97 / 6,06 dB |
| RSSI rata-rata Alice / Bob | -55,5 / -52,0 dBm | -58,9 / -58,7 dBm |
| Sampel Eve arah A-E / B-E | 4861 / 4681 (83% / 80%) | 4589 / 4569 (76,5% / 76,2%) |
| RSSI Eve A-E / B-E | -38,4 / -48,9 dBm | -40,8 / -56,3 dBm |
| Gate G3 / G6 | PASS / PASS | PASS / PASS |

Kesimpulan statistik: kanal tetap sangat resiprokal (rho 0,961, lebih tinggi dari 23 Agu) dan gerak Alice
cukup (sd sekitar 6 dB). RSSI Alice/Bob sekitar 3 s.d. 7 dB lebih lemah dari 23 Agu, kemungkinan karena pintu
Room B tertutup. Loss 2,05% lebih tinggi dari 23 Agu, masih di bawah ambang QC 5%. Cakupan Eve 76%, lebih
baik dari uji awal (65 s.d. 67%) tetapi di bawah 23 Agu (sekitar 81%); dugaan penyebab: kanal ramai, Eve
pasif tidak bisa meminta kirim ulang.

## 6. Yang BELUM dicakup (jangan diklaim)
- Hold-out indoor hari ini: 2 sesi (Koridor LOS, 1Tembok NLOS), keduanya Alice bergerak. Belum ada hold-out
  kondisi statis (LAB1 atau 2Tembok).
- Outdoor (inti R1-2, R1-3, R2-7) belum diukur ulang.
- Variasi perangkat dan penempatan (R2-4) belum.
- Analisis kunci belum dijalankan. Lengkapi freeze dulu (lihat `PENJELASAN_PENGATURAN.md` bagian 6).

## 7. Catatan proses
- Uji sebelum run: smoke 60 paket (19:49) dan tes 300 paket (19:55), data di `holdout\1TembokSmoke` dan
  `holdout\1TembokEveTest`, bukan bagian hold-out.
- Run utama tanpa kendala: ketiga node 5/5 file terambil otomatis, tidak ada file tertinggal.
- Perbaikan alat sejak sesi Koridor: beep berhenti tepat saat capture selesai, pengambilan file mencoba ulang
  sebelum melewati file.

## 8. Catatan lapangan
- Ubin 61,5 cm, posisi semua node sama dengan 23 Agu.
- Pintu Room B tertutup.
- Lintasan Alice: dari titik terjauh (4,92 m dari Eve, 6,25 m dari Bob) sampai dekat Eve (jarak ke Bob sekitar 3,9 m).
- Orang di area: hanya pembawa Alice.

## 9. File
- Data per node: `1Tembok-NLOS-AliceMobile-H1-26Sep_{alice_sender,bob_receiver,charlie_sniffer}.{csv,pcapng,summary.txt,ping.txt,dumpcap.log}`
- `gate_report.json` (QC LULUS), `run_log.txt`, `STATUS.md`, `README_SKENARIO.md`, `README_FINAL.md` (file ini)
- `PENJELASAN_PENGATURAN.md`: apa yang dilakukan, pengaturan yang diuji, dan bahan untuk naskah
