# STATUS - Koridor-LOS-AliceMobile-H1-26Sep

## Verdict akhir (DIPERBARUI)
**SELESAI-LULUS** setelah perbaikan. Verdict awal agen pemantau di bawah ini (PERIKSA) sudah usang:
- 3 file Alice (csv, dumpcap.log, pcapng) diambil ulang via SFTP, MD5 cocok dengan file di node.
  pcapng Alice berizin root-only (`-rw-------`), itu sebabnya pengambilan HTTP melewatinya.
- Bug parser loss di `gate_g3_g6.py` (1.21667% terbaca 21667) diperbaiki.
- QC ulang: semua item OK, `gate_report.json` sudah ditimpa dengan hasil LULUS.
Lihat `README_FINAL.md` untuk ringkasan dan perbandingan dengan data 23 Agu.

## Verdict awal agen pemantau (usang)
SELESAI-PERIKSA (QC: `overall: "PERIKSA"`)

## Waktu
- Mulai capture (launch OK semua node) : 19:12:53, skew window 1.99s
- Capture berjalan (polling)           : mulai 19:12:55
- charlie selesai, fetching artifacts  : 19:23:23
- bob selesai, fetching artifacts      : 19:23:59
- alice selesai, fetching artifacts    : 19:24:27
- QC (gate_report.json) tersimpan      : 19:30:10
- Durasi total (mulai sampai QC selesai) : sekitar 17 menit 17 detik (19:12:53 -> 19:30:10)
- Durasi capture murni per node        : sekitar 604 s sesuai rencana (cocok dengan interval launch->done)

## Status per node
| Node    | Launch | Capture selesai | File terambil | Keterangan |
|---------|--------|------------------|---------------|------------|
| alice   | OK     | OK (19:24:27)    | 2 dari 5 (summary.txt, ping.txt) | **csv, pcapng, dumpcap.log TIDAK terambil** |
| bob     | OK     | OK (19:23:59)    | 5 dari 5      | Lengkap, csv tidak kosong |
| charlie | OK     | OK (19:23:23)    | 5 dari 5      | Lengkap |

Catatan penting: isi `alice_sender.summary.txt` (yang berhasil terambil) melaporkan bahwa capture di node alice sebenarnya SUKSES dan berisi data penuh:
- frames in pcap: 327082
- icmp rows csv: 12189 (echo request 5950, echo reply 6239)
- rssi dBm (rx): min -70 / mean -48.10 / max -22 (n=6239)
- ping: 6000 terkirim, 5927 diterima, 1.21667% packet loss (WAJAR, jauh di bawah 5%)

Artinya data mentah di node alice (`/var/log/channelprobe/...alice_sender.csv` dan `.pcapng`) kemungkinan besar masih ada di node, tetapi proses **fetch artifact dari alice ke folder run gagal mengambil 3 dari 5 file**. Semua kegagalan QC di bawah adalah konsekuensi langsung dari csv/pcapng alice yang kosong di sisi orkestrator, bukan bukti bahwa gerakan Alice atau radio bermasalah.

## Tabel QC (FIELD QC)
| Item                          | Hasil  |
|--------------------------------|--------|
| bob_csv_nonempty               | OK     |
| alice_samples>=90pct           | GAGAL  |
| bob_samples>=90pct             | OK     |
| charlie_both_directions        | OK     |
| pairing_AB>=95pct               | GAGAL  |
| packet_loss<=5pct              | GAGAL* |
| mobility_swing(sd>=4dB)        | GAGAL  |

\* `packet_loss_pct` di `gate_report.json` = 21667 (nilai ini tampak salah parse dari string ping "1.21667% packet loss" di node - kemungkinan bug parsing titik desimal pada skrip QC, bukan packet loss sungguhan sebesar itu; packet loss riil dari ping alice hanya 1.22%).

## Angka kunci dari gate_report.json
- GATE G3 (pairing per icmp.seq): verdict **FAIL** - paired_seqs 0, rho_AB null, karena data alice (h_BA) kosong.
- GATE G6 (integritas capture):
  - samples_alice_h_BA: 0 (harusnya ada, csv alice tidak terambil)
  - samples_bob_h_AB: 5906 (coverage 98.4%)
  - samples_charlie_h_AE (alice->E): 4901 (coverage 81.7%)
  - samples_charlie_h_BE (bob->E): 4871 (coverage 81.2%)
  - packets_sent: 6000
  - pairing_rate_AB_pct: 0.0 (karena alice kosong)
  - verdict: **FAIL**
- rssi_sd_dB: alice = 0.00 dB (tidak valid, sumber data kosong), bob = 6.35 dB (ini justru DALAM rentang normal gerak Alice yang benar, 5-8 dB, mendekati run lama 23 Agu 7.38 dB)

## Inventaris file (folder run)
| File | Ukuran |
|------|--------|
| gate_report.json | 1.2 KB |
| README_SKENARIO.md | 4.1 KB |
| run_log.txt | 4.3 KB |
| Koridor-LOS-AliceMobile-H1-26Sep_alice_sender.summary.txt | 1.25 KB |
| Koridor-LOS-AliceMobile-H1-26Sep_alice_sender.ping.txt | 342.7 KB |
| **Koridor-LOS-AliceMobile-H1-26Sep_alice_sender.csv** | **HILANG** |
| **Koridor-LOS-AliceMobile-H1-26Sep_alice_sender.pcapng** | **HILANG** |
| **Koridor-LOS-AliceMobile-H1-26Sep_alice_sender.dumpcap.log** | **HILANG** |
| Koridor-LOS-AliceMobile-H1-26Sep_bob_receiver.summary.txt | 1.08 KB |
| Koridor-LOS-AliceMobile-H1-26Sep_bob_receiver.csv | 1.60 MB (OK, tidak kosong) |
| Koridor-LOS-AliceMobile-H1-26Sep_bob_receiver.ping.txt | 0 bytes (kosong, wajar untuk receiver) |
| Koridor-LOS-AliceMobile-H1-26Sep_bob_receiver.dumpcap.log | 240 bytes |
| Koridor-LOS-AliceMobile-H1-26Sep_bob_receiver.pcapng | 130.1 MB (OK, >15 MB) |
| Koridor-LOS-AliceMobile-H1-26Sep_charlie_sniffer.summary.txt | 1.07 KB |
| Koridor-LOS-AliceMobile-H1-26Sep_charlie_sniffer.csv | 1.74 MB (OK, >1 MB) |
| Koridor-LOS-AliceMobile-H1-26Sep_charlie_sniffer.ping.txt | 0 bytes (wajar, sniffer) |
| Koridor-LOS-AliceMobile-H1-26Sep_charlie_sniffer.dumpcap.log | 233 bytes |
| Koridor-LOS-AliceMobile-H1-26Sep_charlie_sniffer.pcapng | 102.5 MB (OK, >15 MB) |

Total file data ada 13 dari 15 yang diharapkan (kurang 3 file milik alice). Bob dan charlie lengkap dan ukuran wajar.

## Rekomendasi
1. **JANGAN bongkar setup** (sesuai keputusan QC otomatis, dan karena akar masalah bukan pada gerak Alice/RF, tapi pada tahap fetch artifact).
2. Coba **ulangi fetch artifact untuk alice saja** (csv, pcapng, dumpcap.log) dari path yang tercatat di summary alice: `/var/log/channelprobe/Koridor-LOS-AliceMobile-H1-26Sep_alice_sender.{csv,pcapng}` - kemungkinan besar file itu masih ada di node alice dan hanya gagal ditransfer (timeout/koneksi saat fetch, karena alice adalah node terakhir yang fetch-nya selesai dan butuh waktu lebih lama, 19:23:23 charlie vs 19:24:27 alice).
3. Setelah csv/pcapng alice berhasil diambil ulang, jalankan ulang skrip QC (gate_g3_g6.py) terhadap 15 file lengkap untuk mendapat verdict G3/G6 dan rssi_sd alice yang valid - berdasarkan data di summary.txt (rssi mean -48.10 dBm, n=6239), datanya kemungkinan sudah cukup baik dan swing RSSI Alice mestinya normal begitu csv-nya lengkap.
4. Periksa terpisah kemungkinan bug parsing pada skrip QC untuk `packet_loss_pct` (nilai 21667 tidak masuk akal dibanding ping asli 1.22%) - independen dari masalah fetch alice.
5. Tidak perlu mengulang capture radio dari awal selama file mentah alice masih ada di node; jika ternyata file itu sudah tidak ada di node (terhapus/tertimpa), baru pertimbangkan re-run capture penuh.
