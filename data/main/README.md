# files/ — DATA PENGUKURAN (SAKRAL)

Data lapangan. Tidak bisa diulang. Jangan hapus, jangan pindahkan.

## Pembagian indoor vs outdoor

### OUTDOOR — sawah ITS, 7 trial (dipakai di submission Jun 2026)
Tetap di lokasi lama. **JANGAN dipindah** — path di-hardcode di
`run_pipeline_mr.py:128-135` untuk Alice DAN Bob (butuh sinkron ulang via SSH kalau pindah).

    RSSI_ITS_AULIA_preprocessed/{Alice,Bob}    Skenario A (dual-mobile) — AULIA_S1..S3
    RSSI_ITS_MITA_preprocessed/{Alice,Bob}     Skenario B (mobile-static) — MITA_S1..S4
    RSSI_EVE/{AULIA,MITA}/{Alice,Bob}          jejak Eve per skenario
    RSSI_ITS_AULIA.zip / RSSI_ITS_MITA.zip     arsip mentah (dipakai auto-unzip sisi Bob)
    output_hcap/Alice                          dibaca compute_kdr.py & compute_reciprocity.py
    output/                                    EFEMERAL — dihapus & dibuat ulang tiap run

### INDOOR — kampus, 4 skenario baru (23 Agu 2026)
    indoor/LOS_LAB1/        LOS, ruang lab 7.32 x 7.32 m, A-B 5.5 m, AP-Bob 1.55 m, Eve-Alice 19 cm
    indoor/LOS_Koridor/     LOS, koridor 18.45 m, A-B 11.68 m, Eve-Bob 6.15 m, Eve-Alice 5.35 m
    indoor/NLOS_1Tembok/    NLOS 1 dinding, A-B 6.25 m, Eve-Bob 3.86 m, Eve-Alice 4.92 m
    indoor/NLOS_2Tembok/    NLOS 2 dinding (Alice di toilet, Bob di Room B), A-B 10.87 m
    indoor/spesifikasi_perangkat/   spesifikasi alice / bob / eve

Isi tiap skenario:

    Alice/   <skenario>_alice_sender.{csv,pcapng,dumpcap.log,ping.txt,summary.txt}
    Bob/     <skenario>_bob_receiver.*
    Eve/     <skenario>_charlie_sniffer.*        (charlie = node Eve saat capture)
    catatan_hasil.txt   ringkasan probing + statistik RSSI + resiprositas

CSV = RSSI siap pakai. PCAPNG = capture mentah (provenance, ~330 MB total).

## Kenapa indoor penting

Reviewer 1 poin 2 dan Reviewer 2 poin 1 menolak klaim KDR 0% karena cuma 7 trial outdoor.
Data indoor ini menjawabnya: ~5.900 sampel RSSI per stream per skenario (outdoor cuma
1.150-1.210), plus kondisi NLOS dan packet loss riil (LAB1: 1.07%) yang diminta reviewer.

Belum tersambung ke pipeline. `run_pipeline_mr.py` masih hardcode 4 path outdoor saja —
perlu tambah entri skenario baru sebelum bisa dijalankan.

Diekstrak dari `submission/ojcoms_final/IEEE_OJCOMS-template-LaTex_202401/dataindoor.zip`, 25 Agu 2026.
