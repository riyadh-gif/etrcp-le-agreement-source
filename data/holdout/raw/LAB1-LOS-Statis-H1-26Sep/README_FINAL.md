# README FINAL: LAB1 LOS, semua node statis (sesi hold-out revisi, 26 Sep 2026)

Status: **SELESAI, QC LULUS**. Data lama 23 Agu (`skenarioLOSLab\LAB1`) tidak disentuh.
Apa yang dilakukan dan pengaturan yang diuji (tanpa angka, untuk revisi naskah): `PENJELASAN_PENGATURAN.md`.

## 1. Ringkasan
Sesi ini mengulang skenario C naskah (laboratorium, LOS, semua node diam) di hari yang berbeda, dengan posisi
dan protokol yang sama, sebagai hold-out untuk kondisi STATIS. Ini satu-satunya hold-out statis: kondisi yang
menjadi dasar klaim Sec. 7.7.3 (konfigurasi gagal terbuka di indoor karena urutan RSSI ditentukan noise).

## 2. Usaha untuk menjawab reviewer, dibanding data sebelumnya
| Permintaan reviewer | Data 23 Agu | Sesi ini (26 Sep) |
|---|---|---|
| **R1-3, R2-2**: konfigurasi dibekukan lalu diuji di data indoor BARU | Dipakai untuk memilih dan menilai konfigurasi | Data baru, direkam setelah konfigurasi tertulis di naskah |
| **R2-4**: sesi independen lintas hari dan kondisi kanal | Satu sesi | Hari berbeda, unit dongle Bob berbeda, kanal 11 lebih ramai. Penempatan SAMA |
| **R1-2, R2-7**: pairing tingkat paket | Sudah ada | Dipertahankan, identik di 3 node |
| **R1-2**: jam sinkron | Tidak diverifikasi | Diverifikasi sinkron NTP |
| **R1-7**: artefak | Log per node | Log per node + `run_log.txt` + `gate_report.json` + `STATUS.md` |
| Pra-deklarasi rencana | Tidak ada | Rencana run ditulis di `README_SKENARIO.md` sebelum data direkam; keputusan tidak menjalankan Run 2 dicatat sebelum hasil Run 1 dilihat |

## 3. Apa yang SAMA dengan data 23 Agu
- Skenario: laboratorium, LOS, Alice-Bob 9 ubin (5,5 m), Eve 19 cm dari Alice, semua node diam.
- Posisi node sama, ubin 61,5 cm.
- Perangkat: Alice Pi 4, Bob Pi 5, Eve VM + USB passthrough, AR9271 di ketiganya.
- Link dan probing: IBSS `asmodeus` kanal 11, 20 MHz, TX 20 dBm, ICMP 10 pps, 6000 paket, sekitar 604 s.
- Format data sama.

## 4. Apa yang BERBEDA
| Hal | 23 Agu | 26 Sep |
|---|---|---|
| Tanggal dan jam | 23 Agu 2026, siang | 26 Sep 2026, capture 20:37:04 s.d. sekitar 20:47 WIB (malam) |
| Orang di ruangan | Sekitar satu orang lewat tiap 2 menit | Tidak ada orang bergerak |
| Pintu lab | Tidak tercatat | Tertutup |
| Dongle Bob | MAC `c4:e9:84:0f:1d:16` | Unit lain, MAC `60:e3:27:0d:b1:e6` |
| Jaringan manajemen | Hotspot A55 | Router Huawei B313 |
| Kepadatan kanal 11 | Lebih sepi | Lebih ramai |

## 5. Hasil sesi ini dibanding 23 Agu (statistik sinyal, BUKAN hasil kunci)
| Metrik | 23 Agu | 26 Sep |
|---|---|---|
| Packet loss (ping Alice) | 1,07% | 0,05% |
| Sampel RSSI Alice / Bob (unik per `icmp.seq`) | 5924 / 5921 | 5889 / 5888 |
| Pairing Alice-Bob per `icmp.seq` | sekitar 98,7% | 98,1% |
| rho_AB (Pearson, per `icmp.seq`) | 0,763 | 0,935 |
| Selisih rata-rata abs Alice-Bob | 1,95 dB | 0,79 dB (87,3% dalam 1 dB) |
| sd RSSI Alice / Bob | 1,40 / 1,82 dB | 2,90 / 2,93 dB |
| Nilai RSSI unik Alice / Bob | 16 / 25 | 23 / 24 |
| RSSI rata-rata Alice / Bob | -50,2 / -48,3 dBm | -56,5 / -55,9 dBm |
| Sampel Eve A-E / B-E | 5641 / 5593 (sekitar 95%) | 4901 / 4973 (81,7% / 82,9%) |
| RSSI Eve A-E / B-E | -16,0 / -39,3 dBm | -18,5 / -46,6 dBm |
| Gate G3 / G6 | PASS / PASS | PASS / PASS |

## 6. Pengamatan yang dicatat apa adanya (penyebab belum diketahui)
- Smoke test (20:34, 60 paket) mencatat RSSI Alice/Bob sekitar -43 dBm. Run penuh (mulai 20:37) berada di
  sekitar -53 s.d. -59 dBm, sekitar 12 dB lebih rendah.
- Sekitar 20:37 s.d. 20:41 RSSI berfluktuasi (sd per 30 detik sampai sekitar 5 dB), lalu tenang setelah
  sekitar 20:44 (sd per 30 detik sekitar 0,7 dB).
- Menurut catatan lapangan tidak ada node atau benda yang dipindah dan tidak ada orang bergerak, pintu tertutup,
  AC dan AP tidak diubah. Penyebab penurunan dan fluktuasi belum diketahui.
- Data dipakai apa adanya dan TIDAK diulang karena angkanya berbeda (mengulang karena hasil berarti memilih data).
- Akibatnya sesi ini sedikit lebih dinamis dari sesi 23 Agu (sd lebih besar), walaupun tidak ada gerakan yang disengaja.

## 7. Yang BELUM dicakup (jangan diklaim)
- Hold-out indoor total: 3 sesi (Koridor LOS bergerak, 1Tembok NLOS bergerak, LAB1 LOS statis). Belum ada
  hold-out NLOS statis (2Tembok), sengaja tidak diulang (risiko sinyal di ambang sensitivitas).
- Outdoor belum diukur ulang. Variasi perangkat dan penempatan belum.
- Run 2 LAB1 (Eve dipindah) tidak dilaksanakan, sesuai keputusan di `README_SKENARIO.md`.
- Analisis kunci belum dijalankan. Lengkapi freeze dulu (`PENJELASAN_PENGATURAN.md` bagian 5).

## 8. Catatan lapangan
- Posisi semua node sama dengan 23 Agu, ubin 61,5 cm.
- Tidak ada benda dipindah antara smoke test dan run; tidak ada orang bergerak selama run.
- Pintu lab tertutup; AC dan AP TP-Link tidak diubah.

## 9. File
- Data per node: `LAB1-LOS-Statis-H1-26Sep_{alice_sender,bob_receiver,charlie_sniffer}.{csv,pcapng,summary.txt,ping.txt,dumpcap.log}`
- `gate_report.json` (QC LULUS), `run_log.txt`, `STATUS.md`, `README_SKENARIO.md` (termasuk pra-deklarasi), `README_FINAL.md` (file ini)
- `PENJELASAN_PENGATURAN.md`: apa yang dilakukan, pengaturan yang diuji, dan bahan untuk naskah
- Smoke test: `holdout\LAB1Smoke` (bukan bagian hold-out)
