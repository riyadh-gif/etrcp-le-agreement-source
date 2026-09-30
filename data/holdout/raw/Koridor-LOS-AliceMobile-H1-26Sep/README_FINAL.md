# README FINAL: Koridor LOS, Alice bergerak (sesi hold-out revisi, 26 Sep 2026)

Status: **SELESAI, QC LULUS**. Data lama 23 Agu (`skenarioLOSLab\Koridor`) tidak disentuh.

## 1. Ringkasan
Sesi ini mengulang skenario D naskah (Koridor LOS, Alice bergerak) di hari yang berbeda, dengan protokol
ukur yang sama, sebagai data **baru dan independen** untuk menguji konfigurasi analisis Sec. 7.7
(mean/bin-32) yang sudah tertulis di naskah sebelum data ini ada.

## 2. Usaha untuk menjawab reviewer, dibanding data sebelumnya

| Permintaan reviewer | Data 23 Agu | Sesi ini (26 Sep) |
|---|---|---|
| **R1-3, R2-2**: konfigurasi dibekukan lalu diuji di data indoor BARU | Data yang sama dipakai untuk memilih dan menilai konfigurasi | Data baru, direkam setelah konfigurasi tertulis di naskah. Pengaturan dicatat di `README_SKENARIO.md`, wajib dipakai apa adanya |
| **R2-4**: sesi independen lintas hari dan penempatan | Satu sesi per skenario, satu hari | Hari berbeda (34 hari kemudian), unit dongle Bob berbeda. Penempatan SAMA (tidak divariasikan) |
| **R1-2, R2-7**: pairing tingkat paket, retry, jalur capture sama | Sudah ada di indoor | Dipertahankan: `icmp.seq`, `wlan.fc.retry`, TA/RA, ekspor 14 kolom identik di 3 node. Skrip `probe-scenario.sh` identik (MD5 `b2d6caa7...`) di Alice, Bob, Charlie |
| **R1-2**: jam tersinkron atau tervalidasi silang | Tidak diverifikasi | Jam ketiga node diverifikasi sinkron NTP sebelum run (jam Alice sempat mundur 34 hari, sudah diperbaiki) |
| **R1-7**: artefak reproducibility | Log per node | Log per node + `run_log.txt` orkestrator + `gate_report.json` + verifikasi MD5 file Alice |
| Dokumentasi mobilitas (temuan sendiri, Sec. 4.1 tidak menyebutnya) | Gerak Alice tidak tercatat | Protokol gerak tertulis: bolak-balik mendekat dan menjauh dari Bob, jalan santai sekitar 1 ubin/detik, Pi dipegang |
| Pemeriksaan kualitas di lapangan | Manual | QC otomatis (`automation\gate_g3_g6.py`): sampel, pairing, loss, dua arah Eve, ayunan RSSI |

## 3. Apa yang SAMA dengan data 23 Agu
- Skenario fisik: koridor LOS, Bob diam di ujung, Eve diam di sisi lintasan, Alice bergerak linear sepanjang 19 ubin (11,68 m).
- Perangkat: Alice Raspberry Pi 4, Bob Raspberry Pi 5, Eve VM Ubuntu dengan USB passthrough, radio AR9271 (ath9k_htc, firmware 1.3) di ketiganya.
- Link: IBSS `asmodeus`, BSSID `02:12:34:56:78:9a`, kanal 11 (2462 MHz), 20 MHz no HT, TX 20 dBm, power save off.
- Probing: ICMP 10 pps, 6000 paket, payload 56 B, sekitar 604 s.
- Format data: pcapng, CSV 14 kolom, summary, ping.txt, dumpcap.log per node.

## 4. Apa yang BERBEDA
| Hal | 23 Agu | 26 Sep |
|---|---|---|
| Tanggal | 23 Agu 2026 | 26 Sep 2026, capture 19:12:53 s.d. sekitar 19:23 WIB |
| Dongle Bob | AR9271, MAC `c4:e9:84:0f:1d:16` | AR9271 unit lain, MAC `60:e3:27:0d:b1:e6` |
| Jaringan manajemen (SSH/unduh file) | Hotspot A55 | Router Huawei B313 (`<LAB_NET>`) |
| Posisi | Titik 23 Agu | **Sama** dengan 23 Agu (tidak digeser) |
| Kepadatan kanal 11 | Lebih sepi (pcap sekitar 25 MB per node) | Jauh lebih ramai (pcap 103 s.d. 130 MB per node). Tidak memengaruhi data ICMP |
| Protokol gerak Alice | Tidak terdokumentasi | Terdokumentasi (lihat bagian 2) |

## 5. Hasil sesi ini dibanding 23 Agu (statistik sinyal, BUKAN hasil kunci)
| Metrik | 23 Agu | 26 Sep |
|---|---|---|
| Packet loss (ping Alice) | 0,40% | 1,22% |
| Sampel RSSI Alice / Bob (unik per `icmp.seq`) | 5896 / 5899 | 5877 / 5906 |
| Pairing Alice-Bob per `icmp.seq` | 98,2% | 98,0% |
| rho_AB (Pearson, per `icmp.seq`) | 0,981 | 0,968 |
| Selisih rata-rata abs Alice-Bob | tidak dicatat | 0,85 dB (87,3% dalam 1 dB) |
| sd RSSI Alice / Bob | 7,38 / 7,36 dB | 6,33 / 6,35 dB |
| Nilai RSSI unik Alice / Bob | 53 / 55 | 47 / 49 |
| RSSI rata-rata Alice / Bob | -46,5 / -44,5 dBm | -48,1 / -48,2 dBm |
| Sampel Eve arah A-E / B-E | 5174 / 5089 | 4901 / 4871 (81,7% / 81,2%) |
| Gate G3 / G6 | PASS / PASS | PASS / PASS |

Kesimpulan statistik: kanal sesi ini sebanding dengan 23 Agu dan tetap sangat resiprokal. Gerak Alice
cukup (sd sekitar 6,3 dB, ambang QC 4 dB). Cakupan Eve sedikit lebih rendah (81% vs sekitar 87%),
kemungkinan karena kanal lebih ramai.

## 6. Yang BELUM dicakup sesi ini (jangan diklaim)
- Baru **1 sesi**: ketidakpastian per sesi (R1-4, R2-4) butuh sesi lain, minimal 1Tembok (NLOS, Alice bergerak).
- **Outdoor** (inti R1-2, R1-3, R2-7) belum diukur ulang.
- Variasi perangkat (R2-4) belum: peran Pi 4 dan Pi 5 tidak ditukar.
- Variasi penempatan (R2-4) belum: posisi node sama dengan 23 Agu. Sesi ini mereplikasi keterulangan
  di hari berbeda, bukan generalisasi ke penempatan lain.
- **Analisis kunci belum dijalankan.** Sebelum analisis wajib: lengkapi freeze (fitur mean vs median dari naskah .docx,
  cara pairing, kriteria hasil, hash kode ETRCP-LE). Jangan ubah pengaturan setelah melihat hasil.

## 7. Masalah selama run dan penanganannya (untuk transparansi)
- Run Koridor 23 Agu yang pertama gagal (Bob 0 ICMP), sesi ini tidak mengalami hal itu.
- VM Charlie reboot menghapus `/tmp/channelprobe`, server HTTP gagal start: `run_koridor.py` kini membuat direktori dulu.
- 3 file Alice (csv, pcapng, dumpcap.log) tidak terambil otomatis karena pcapng root-only dan cek HTTP timeout.
  Diambil ulang via SFTP, MD5 cocok dengan file di node Alice. Data tidak berubah.
- Bug parser loss di `gate_g3_g6.py` (1.21667% terbaca 21667) diperbaiki, QC dijalankan ulang: LULUS.
- `STATUS.md` berisi verdict awal agen pemantau (PERIKSA) yang kini usang, sudah diberi catatan.

## 8. Catatan lapangan
- Ubin: sama dengan 23 Agu (61,5 cm, sesuai naskah Sec. 4.1)
- Posisi Bob, Eve, dan lintasan Alice: sama dengan 23 Agu
- Lintasan Alice: dari 70 cm di depan Bob (titik terdekat) sampai 19 ubin (11,68 m, titik terjauh)
- Orang di area: hanya pembawa Alice yang berjalan bolak-balik, tidak ada orang lain melintas

## 9. File di folder ini
- Data per node: `Koridor-LOS-AliceMobile-H1-26Sep_{alice_sender,bob_receiver,charlie_sniffer}.{csv,pcapng,summary.txt,ping.txt,dumpcap.log}`
- `gate_report.json` (QC LULUS), `run_log.txt`, `STATUS.md`, `README_SKENARIO.md` (skenario dan pengaturan analisis), `README_FINAL.md` (file ini)
- `PENJELASAN_PENGATURAN.md`: penjelasan detail apa itu pengaturan, freeze, hold-out, dan kenapa reviewer mempersoalkannya

## 10. Ringkasan singkat "pengaturan"
Pengaturan = pilihan dalam program ETRCP-LE saat mengubah RSSI menjadi kunci: panjang potongan data
(32 sampel), cara meringkas tiap potongan (rata-rata), dan pakai atau tidaknya perkalian angka publik
(tidak). Reviewer mempersoalkan bahwa pilihan ini ditetapkan setelah mencoba-coba pada 11 sesi lama lalu
dinilai pada sesi yang sama. Data folder ini adalah data baru untuk menguji pilihan itu tanpa diubah.
Detail: `PENJELASAN_PENGATURAN.md`.
