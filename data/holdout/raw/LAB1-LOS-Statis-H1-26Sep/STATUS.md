# STATUS - LAB1-LOS-Statis-H1-26Sep

## Verdict
**LULUS** (overall: LULUS, boleh bongkar setup). G3 PASS, G6 PASS, semua item Field QC OK.

## Waktu
- Mulai (setup HTTP server): 20:35:28
- Capture serentak mulai: 20:37:04-05 (skew peluncuran 2,06 s)
- Capture selesai (fetch artefak): charlie 20:47:17, bob 20:47:35, alice 20:47:59
- Gate report tersimpan: 20:48
- Durasi total: sekitar 12,5 menit (lebih cepat dari estimasi 15-18 menit)

## Status per node
- Alice (sender): OK, 5 file, preflight OK (591 frames/4s), launch OK
- Bob (receiver): OK, 5 file, sempat retry HTTP server 1x (TimeoutError) lalu OK, preflight OK (424 frames/4s)
- Charlie/Eve (sniffer): OK, 5 file, sempat retry HTTP server 1x (TimeoutError) lalu OK, preflight OK (336 frames/4s)
- Tidak ada log "not reachable over HTTP, skipped" - tidak ada file yang hilang di semua node.

## QC / angka kunci
- packets_sent: 6000, packet_loss_pct: 0,05% (OK)
- pairing_rate_AB: 98,1% (paired_seqs 5885)
- rho_AB_pearson_per_seq: 0,9354
- rssi_sd_dB: alice 2,90 / bob 2,93 (rendah, wajar untuk statis; QC dijalankan tanpa syarat ayunan RSSI)
- unique_rssi: alice(h_BA) 23, bob(h_AB) 24
- coverage: alice 98,2%, bob 98,1%, charlie->AE 81,7%, charlie->BE 82,9% (di atas perkiraan ~70% untuk Eve)
- samples: alice(h_BA) 5889, bob(h_AB) 5888, charlie h_AE 4901, charlie h_BE 4973
- Field QC: bob_csv_nonempty OK, alice/bob_samples>=90% OK, charlie_both_directions OK, pairing_AB>=95% OK, packet_loss<=5% OK

## Inventaris file (15 total, 5 per node)
| Node | csv | pcapng | summary.txt | ping.txt | dumpcap.log |
|---|---|---|---|---|---|
| alice_sender | 1.633.831 B (>1MB OK) | 28.054.568 B (>15MB OK) | 1211 B | 357.327 B | 232 B |
| bob_receiver | 1.626.958 B (>1MB OK) | 27.514.664 B (>15MB OK) | 1051 B | 0 B (wajar, bukan sender) | 232 B |
| charlie_sniffer | 1.494.575 B (>1MB OK) | 23.672.080 B (>15MB OK) | 1038 B | 0 B (wajar, bukan sender) | 225 B |

Semua ambang ukuran terpenuhi (csv > 1 MB, pcapng > 15 MB). ping.txt 0 byte pada bob/charlie normal karena hanya alice yang mengirim ping.

## Rekomendasi
- Run 1 (wajib) selesai dan LULUS, data valid untuk hold-out statis vs sesi 23 Agu.
- Run 2 (`LAB1-LOS-Statis-EveGeser-H1-26Sep`) TIDAK dilaksanakan, sesuai keputusan di README_SKENARIO.md
  (diambil sebelum hasil Run 1 dilihat). Rekomendasi agen pemantau untuk lanjut ke Run 2 tidak berlaku.
- Isi catatan lapangan di README_SKENARIO.md (orang lewat, status pintu/AC/AP) masih kosong, lengkapi manual bila data itu diperlukan untuk analisis.
