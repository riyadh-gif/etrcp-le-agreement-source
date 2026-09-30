# STATUS - B1-Outdoor-MobileStatic-10m-H1-28Sep

## Verdict
**>>> LULUS** (boleh bongkar setup). Overall gate_report.json: "LULUS".

## Waktu
- Mulai: 17:06:40 (cek HTTP server tiga node)
- Capture serentak mulai: 17:08:20-17:08:24 (skew 2.42 s), rencana 604 s/node
- Capture selesai: charlie 17:18:44, bob 17:18:46, alice 17:18:59
- Gate report tersimpan: 17:19:06
- Total durasi run: sekitar 12.5 menit

## Status per node
- alice (sender): OK, 5 file
- bob (receiver): OK, 5 file
- charlie (sniffer): OK, 5 file

Catatan startup: bob dan charlie masing-masing sempat gagal cek HTTP server percobaan pertama (TimeoutError, retry), lalu OK di percobaan berikutnya. Ini bukan kegagalan final, tidak ada "not reachable over HTTP, skipped" pada log. Tidak ada ABORT maupun baris ringkasan FAILED (huruf besar) di run_log.txt.

## Inventaris file (15 file, 5 x 3 node)
| Node | csv | pcapng | summary.txt | ping.txt | dumpcap.log |
|---|---|---|---|---|---|
| alice_sender | 1,634,334 B | 11,797,040 B | 1,294 B | 350,664 B | 242 B |
| bob_receiver | 1,639,922 B | 11,977,492 B | 1,135 B | 0 B | 242 B |
| charlie_sniffer | 1,753,113 B | 17,286,136 B | 1,114 B | 0 B | 237 B |

ping.txt bob/charlie 0 byte wajar (ping hanya dijalankan di alice sebagai sender). Semua file ada dan berukuran wajar, tidak ada file kosong yang mencurigakan.

## Gate report (gate_report.json)
### GATE G3 - Kualitas Kanal
- rho_AB_pearson_per_seq: 0.954
- paired_seqs: 5817
- mean_abs_diff_dB: 3.575
- var_ratio_bob_over_alice: 1.001
- verdict: PASS

### GATE G6 - Integritas Capture
- packets_sent: 6000
- pairing_rate_AB_pct: 97.0
- coverage_alice_pct: 97.0 | coverage_bob_pct: 97.5
- coverage_charlie_AE_pct: 70.6 | coverage_charlie_BE_pct: 76.9
- packet_loss_pct: 1.55
- verdict: PASS

### Field QC (semua OK)
bob_csv_nonempty, alice_samples>=90pct, bob_samples>=90pct, charlie_both_directions, pairing_AB>=95pct, packet_loss<=5pct, mobility_swing(sd>=4dB) - semua true/OK.

- rssi_sd_dB alice/bob: 10.81 / 10.81 (mobilitas Alice 0-10 m terlihat jelas di variasi RSSI)

## RSSI dBm dari summary.txt
- alice: min -86 / mean -61.16 / max -23 dBm (n=5996 dari 11906 frame ICMP)
- bob: min -92 / mean -58.36 / max -21 dBm (n=6086 dari 11939 frame ICMP)

## Rekomendasi
- Angka kunci semua lolos ambang (rho_AB 0.954 > batas, packet_loss 1.55% < 5%, pairing 97% > 95%, rssi_sd 10.81 dB > 4 dB). Skenario ini dapat dianggap valid dan setup boleh dibongkar.
- Coverage Charlie (70.6% AE / 76.9% BE) lebih rendah dibanding alice/bob (~97%), wajar untuk sniffer pihak ketiga di luar link utama, tapi perlu jadi catatan pembanding lintas skenario bila coverage charlie turun lebih jauh di run berikutnya.
- Retry HTTP awal pada bob dan charlie tidak berdampak ke hasil akhir, tapi bisa dicek stabilitas jaringan/HTTP service di kedua node bila retry makin sering terjadi pada run berikutnya.
