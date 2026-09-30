# Outdoor Scenario A (dual-mobile), hold-out revisi: rencana (pra-deklarasi)

Ditulis 2026-09-28 SEBELUM data Scenario A apa pun direkam. Semua sesi dilaporkan apa pun hasilnya.
Konfigurasi analisis dibekukan: `..\CONFIG_FROZEN.md` (anggaran pencarian Bob untuk Scenario A = 500).
Protokol capture: `..\CHECKLIST_OUTDOOR.md` bagian E0. Keputusan penundaan A: bagian E1 (orang kedua kini tersedia).

## Sesi
| Sesi | Tag / subfolder | Geometri | Pasangan trial lama |
|---|---|---|---|
| A1 | `A1-Outdoor-DualMobile-10m-H1-28Sep` | Alice dan Bob di dua pematang sejajar berjarak 10 m | A1 |
| A2 | `A2-Outdoor-DualMobile-15m-H1-28Sep` | Dua pematang sejajar berjarak 15 m | A2 |
| A3 | `A3-Outdoor-DualMobile-Perimeter-H1-28Sep` | Pematang berjarak 10 m; Bob mengelilingi petak (68 m) | A3 |

Urutan: A1, A2, A3. Aturan ulang sama dengan Scenario B: hanya diulang bila penyebab teknis (node tidak launch,
file hilang, dongle mati, CSV kosong, Eve tidak merekam), akhiran `b`, run gagal tetap disimpan. Loss atau sampel
rendah karena jarak TIDAK diulang.

## Peran
| Node | Perangkat | Status |
|---|---|---|
| Alice | Raspberry Pi 4, AR9271 | BERGERAK di pematang 1 |
| Bob | Raspberry Pi 5, AR9271 | BERGERAK di pematang 2 (A3: keliling petak) |
| Eve / Charlie | VM di laptop, AR9271 passthrough | DIAM, 50 cm dari tepi sawah, dekat titik awal Alice (sama untuk A1 s.d. A3; tandai dan foto) |

## Pola gerak (ditetapkan sebelum A1)
- Alice dan Bob berjalan BEBAS, masing-masing bolak-balik di pematangnya dengan ritme sendiri (tidak disamakan
  langkah, arah, atau waktu berbalik), jalan santai, Pi dipegang. Keduanya bergerak bersamaan selama seluruh capture.
- Panjang lintasan (ditetapkan sebelum A1): Alice 12 m, Bob 12 m (A1, A2). A3: Alice 12 m linear, Bob keliling 68 m.
  Sumber: naskah Sec. 4 "12-68 m paths" (12 m linear, 68 m keliling), disetujui pelaksana.
- Mulai: Alice dan Bob berdiri diam di titik awal masing-masing sampai 3 beep (preflight dan start lewat A55),
  lalu berjalan. Setelah 2 beep panjang, keduanya kembali ke titik awal untuk pengambilan file.
- HP A55 diletakkan diam di antara titik awal Alice dan Bob, dekat laptop.

## Catatan untuk naskah
- Sec. 4 tidak menjelaskan pola gerak Scenario A; tambahkan: kedua node bolak-balik bebas dengan ritme masing-masing.

## Catatan lapangan per sesi
| Sesi | Jam mulai | MAC dongle A / B / E | Kondisi | Catatan |
|---|---|---|---|---|
| A1 | 29 Sep 00:33:22 (sesi tanggal 28 Sep lanjut lewat tengah malam) | ec:08:6b:14:23:a5 / ec:08:6b:13:df:df / AR9271 VM | malam | Percobaan pertama 28 Sep 22:54 terhenti di preflight (sesi terputus), log disimpan. Pi sempat reboot, ARP statis dipasang ulang, MicroK8s di VM Eve dimatikan. Launch skew 4,26 s. Cakupan Eve dari Bob hanya 22,8% (Bob di pematang seberang), sesuai pola kampanye lama. QC LULUS |
| A2 | 29 Sep 00:49:16 | ec:08:6b:14:23:a5 / ec:08:6b:13:df:df / AR9271 VM | malam | Launch skew 1,95 s. Cakupan Eve A/B 93.1% / 22.4%. QC PERIKSA: satu-satunya item gagal pairing 94,9% (ambang 95%). Penyebab jarak (RSSI rata-rata sekitar -78 dBm, loss 4,18%), bukan teknis: semua node launch, 15 file ada, CSV terisi, Eve merekam. Sesuai aturan pra-deklarasi (loss/sampel rendah karena jarak tidak diulang), run TIDAK diulang dan dipakai apa adanya |
| A3 | 29 Sep 01:05:13 | ec:08:6b:14:23:a5 / ec:08:6b:13:df:df / AR9271 VM | malam | Launch skew 1,75 s. Bob keliling petak 68 m. Cakupan Eve A/B 92,0% / 32,4%. QC PERIKSA: satu-satunya item gagal pairing 94,6% (ambang 95%), penyebab jarak (RSSI sampai -92/-93 dBm saat Bob di sisi jauh petak, loss 4,37%), bukan teknis. Sesuai aturan pra-deklarasi, TIDAK diulang |
