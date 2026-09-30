# Skenario 1 (hold-out revisi): Koridor, LOS, Alice bergerak

- Nama folder / tag run : `Koridor-LOS-AliceMobile-H1-26Sep`
- Tanggal               : 2026-09-26 (sesi hold-out pertama, hari berbeda dari sesi 23 Agu 2026)
- Mengulang             : skenario D naskah (Koridor), data lama di `skenarioLOSLab\Koridor`
- Tujuan                : data independen untuk revisi (R1-3, R2-2, R2-4), konfigurasi analisis dibekukan
                          sebelum analisis (lihat catatan freeze di bawah)

## Peran dan gerak
| Node | Perangkat | Status |
|---|---|---|
| Alice (pengirim) | Raspberry Pi 4, AR9271 | BERGERAK, dipegang sambil jalan santai, bolak-balik mendekat dan menjauh dari Bob (target ~1 ubin per detik) |
| Bob (penerima) | Raspberry Pi 5, AR9271 | DIAM, di ujung lintasan |
| Eve / Charlie (penyadap pasif) | VM Ubuntu di laptop, AR9271 passthrough | DIAM, di sisi lintasan |

## Geometri (rencana, dari `New folder\4.png`, ubin diasumsikan 61,5 cm, BELUM diukur ulang)
- Lintasan Alice : 19 ubin = 11,68 m (jarak Alice ke Bob berubah dari sekitar 0 sampai 1 ubin sampai 19 ubin)
- Eve ke Bob     : 10 ubin = 6,15 m, Eve hampir sejajar lintasan (sekitar ubin ke-10)
- Eve ke Alice   : sekitar 5,35 m saat Alice di titik terjauh
- LOS, koridor lantai 4 Gedung Pascasarjana PENS

## Protokol ukur (sama dengan sesi 23 Agu)
- Link ad-hoc IBSS `asmodeus`, kanal 11 (2462 MHz), 20 MHz, TX 20 dBm
- ICMP echo 10 pps, 6000 paket, payload 56 B, sekitar 604 s per node
- RSSI dari radiotap, ekspor CSV 14 kolom, pcapng mentah disimpan di ketiga node
- Pairing sampel Alice-Bob per `icmp.seq`
- Jam ketiga node sinkron NTP (dicek sebelum run)

## Isi folder
- `<tag>_{alice_sender,bob_receiver,charlie_sniffer}.{csv,pcapng,summary.txt,ping.txt,dumpcap.log}`
- `gate_report.json` : hasil QC lapangan otomatis (LULUS atau PERIKSA)
- `run_log.txt`      : log lengkap orkestrator
- `STATUS.md`        : ringkasan status run oleh agen pemantau
- `CATATAN_LAPANGAN.md` : diisi manual (jarak aktual, tinggi antena, jam, orang melintas, foto)

## Pengaturan analisis (yang dimaksud reviewer)
Capture di folder ini hanya menghasilkan deret angka RSSI (bahan mentah). Angka itu belum menjadi kunci.
Program ETRCP-LE yang mengubah RSSI menjadi urutan (rank order) dan kunci. Program itu punya beberapa
"tombol" yang bisa diubah. Nilai tombol-tombol itulah yang disebut pengaturan (konfigurasi).

Analogi: RSSI = bahan masak, pengaturan = resep. Reviewer tidak meragukan bahannya. Yang dipersoalkan:
resep diganti setelah mencicipi bahan yang sama (11 sesi lama), lalu hasilnya dinilai dengan bahan itu
juga. Data di folder ini adalah bahan baru untuk menguji resep yang sudah dikunci.

| Tombol | Pengaturan awal (Sec. 3) | Pengaturan yang diuji (Sec. 7.7, mean/bin-32) |
|---|---|---|
| Fitur per bin | rentang amplitudo dan total variation | rata-rata (mean) window, satu fitur lain memakai median (lihat catatan) |
| Panjang window | 1 blok 50 sampel (Scenario B) atau 2 blok (Scenario A) | 32 sampel per bin |
| Bin per ronde | bervariasi | 8 bin, jadi 256 sampel per ronde |
| Multiplier publik Layer 1 | aktif (dari konstanta publik dan seed) | DIHAPUS, tidak diganti |
| Ruang kandidat urutan | 212 | 212 (sama) |
| Anggaran pencarian Bob (indoor) | 100 | 100 (sama) |
| Filter H-CAP | blok 50 sampel, median filter kernel 3 | sama |

Aturan hold-out: pengaturan kolom kanan dipakai APA ADANYA untuk menganalisis data ini, tidak boleh
diubah setelah melihat hasil. Hasil buruk tetap dilaporkan.

Yang masih harus dilengkapi sebelum analisis (freeze):
- Fitur mana yang memakai mean dan mana yang median: teks naskah hasil ekstraksi kehilangan simbolnya,
  cek di `Revisi\riyadh_ijies(1).docx` Sec. 7.7.
- Cara memasangkan sampel Alice dan Bob: primer sama dengan naskah (per indeks baris), tambahan per
  `icmp.seq`. Tetapkan sebelum analisis.
- Kriteria hasil: Bob vs kontrol identitas dan Bob vs Eve, uji Fisher exact per sesi.
- Hash kode ETRCP-LE (kode ada di VM lain, belum disalin ke proyek).

## Catatan
- Konfigurasi analisis belum dibekukan saat capture ini dijalankan. Freeze wajib dibuat SEBELUM data ini dianalisis.
- Data smoke test (60 paket) ada di `holdout\koridorH1smoke`, bukan bagian dari hold-out.
