# STATUS - 1Tembok-NLOS-AliceMobile-H1-26Sep

## Verdict
**>>> LULUS** (boleh bongkar setup). Sumber: gate_report.json, "overall": "LULUS".

## Waktu
- Mulai (cek HTTP server): 19:59:24
- Launch capture (skew 1.95s): 20:01:01
- Charlie selesai capture: 20:11:30
- Bob selesai capture: 20:12:15
- Alice selesai capture: 20:13:04
- QC selesai, gate_report.json tersimpan: 20:15:05
- Total durasi run: sekitar 15 menit 41 detik

## Status per node
- alice: OK, 5 file terfetch lengkap (tidak ada kasus "not reachable over HTTP, skipped" seperti run sebelumnya)
- bob: OK, 5 file terfetch lengkap
- charlie: OK, 5 file terfetch lengkap
- Tidak ada ABORT, tidak ada FAILED di sepanjang log. HTTP server check bob dan charlie sempat gagal 1x (TimeoutError) lalu retry sukses, ini normal dan tidak memengaruhi hasil.

## QC (FIELD QC)
Semua item QC = OK:
- bob_csv_nonempty: OK
- alice_samples>=90pct: OK
- bob_samples>=90pct: OK
- charlie_both_directions: OK
- pairing_AB>=95pct: OK
- packet_loss<=5pct: OK
- mobility_swing(sd>=4dB): OK
- rssi_sd_dB alice/bob: 5.97 / 6.06

## Angka kunci (gate_report.json)
**G3 - Kualitas Kanal (verdict PASS)**
- rho_AB_pearson_per_seq: 0.9614
- paired_seqs: 5791
- mean_abs_diff_dB: 1.008 (pct_within_1dB: 81.5%)

**G6 - Integritas Capture (verdict PASS)**
- packets_sent: 6000
- pairing_rate_AB_pct: 96.5%
- packet_loss_pct: 2.05%
- coverage_alice_pct: 96.5%, coverage_bob_pct: 97.2%
- coverage_charlie_AE_pct: 76.5%, coverage_charlie_BE_pct: 76.2% (di atas ekspektasi baseline ~65% untuk Eve, jadi bukan kegagalan)

## Inventaris file (15 file data, 5 per node)
Semua file ada, tidak ada yang hilang.

| Node | csv | pcapng | summary.txt | ping.txt | dumpcap.log |
|---|---|---|---|---|---|
| alice  | 1.56 MB (OK, >1MB) | 158.09 MB (OK, >15MB) | 1301 B | 348604 B | 241 B |
| bob    | 1.56 MB (OK, >1MB) | 214.32 MB (OK, >15MB) | 1128 B | 0 B (wajar, bob = receiver, tidak menjalankan ping) | 241 B |
| charlie| 1.59 MB (OK, >1MB) | 143.17 MB (OK, >15MB) | 1113 B | 0 B (wajar, charlie = sniffer, tidak menjalankan ping) | 234 B |

Catatan: ping.txt 0 byte di bob dan charlie bukan indikasi data hilang/rusak, melainkan sesuai peran node (hanya alice yang menjalankan uji ping/latency ke internet). csv dan pcapng, yang jadi acuan utama size-check, semuanya lolos ambang batas.

## Rekomendasi
- Data siap dipakai untuk analisis lanjutan (estimasi kanal, korelasi RSSI Alice-Bob, evaluasi cakupan Eve/charlie).
- Tidak ada tindakan perbaikan yang diperlukan untuk run ini; boleh lanjut bongkar setup lapangan sesuai pesan ">>> LULUS".
- Untuk run berikutnya, tetap pantau kemungkinan "not reachable over HTTP, skipped" pada fetch alice meski run ini bersih, karena ini pernah terjadi sebelumnya.
