# 1Tembok (hold-out revisi): apa yang dilakukan dan pengaturan yang diuji

Dokumen pendamping untuk merevisi naskah. Isinya langkah yang dilakukan pada sesi ini dan pengaturan
analisis yang dimaksud reviewer. Sengaja tanpa angka statistik; angka ada di `README_FINAL.md` dan
`gate_report.json`, dan angka hasil kunci baru boleh dihitung setelah freeze dilengkapi.

## 1. Posisi sesi ini dalam revisi
- Sesi ini adalah data **hold-out**: data baru, direkam setelah pengaturan analisis Sec. 7.7 tertulis di
  naskah, dan tidak pernah dipakai untuk memilih pengaturan itu.
- Mengulang skenario E naskah (satu tembok, NLOS) di hari lain, dengan posisi dan protokol yang sama.
- Pasangannya: sesi Koridor (skenario D, LOS) pada hari yang sama. Dua sesi ini membentuk kampanye
  hold-out indoor untuk kondisi Alice bergerak.

## 2. Apa yang dilakukan (urutan kerja)
1. Semua node diperiksa sebelum capture: radio AR9271 di ketiga node, link ad-hoc di kanal 11, monitor
   interface aktif, skrip capture identik di ketiga node, jam ketiga node sinkron NTP.
2. Uji singkat di posisi 1Tembok dengan Alice diam (uji 60 paket dan uji 300 paket) untuk memastikan jalur
   capture dan pengambilan file berfungsi. Data uji disimpan terpisah dan bukan bagian hold-out.
3. Cakupan Eve pada uji singkat lebih rendah dari sesi 23 Agu. Diperiksa: sinyal Eve kuat dan dumpcap tidak
   membuang paket, jadi dugaan penyebabnya kanal 11 yang ramai (Eve pasif tidak bisa meminta kirim ulang).
   Diputuskan lanjut tanpa mengubah apa pun, dicatat sebagai keterbatasan.
4. Run utama: ketiga node diluncurkan serentak, Alice berjalan sesuai protokol gerak, Bob dan Eve diam.
5. File diambil dari ketiga node, lalu pemeriksaan kualitas otomatis (jumlah sampel, pairing, loss, Eve dua
   arah, ayunan RSSI akibat gerak). Hasil: lulus.
6. Semua hasil dan kondisi lapangan didokumentasikan (`README_SKENARIO.md`, `README_FINAL.md`, `STATUS.md`).

## 3. Protokol ukur (sama dengan 23 Agu)
- Link ad-hoc IBSS `asmodeus`, kanal 11 (2462 MHz), 20 MHz, daya pancar 20 dBm.
- ICMP echo 10 paket per detik, 6000 paket, sekitar 10 menit per sesi.
- RSSI dari header radiotap, ekspor CSV 14 kolom yang sama di ketiga node, pcapng mentah disimpan.
- Alice (Pi 4) pengirim, Bob (Pi 5) penerima, Eve (VM dengan USB passthrough) penyadap pasif.

## 4. Protokol gerak dan kondisi lapangan
- Alice: dipegang sambil jalan santai, maju-mundur di koridor antara titik terjauh (8 ubin dari Eve,
  terhalang tembok dari Bob) dan dekat Eve.
- Bob: diam di Room B, di balik satu tembok. Pintu Room B tertutup. Room B ruangan kedap suara.
- Eve: diam di koridor di depan Room B.
- Posisi semua node dan ukuran ubin sama dengan 23 Agu.
- Tidak ada orang lain di area selain pembawa Alice.

## 5. Pengaturan analisis yang diuji (yang dimaksud reviewer)
Capture hanya menghasilkan deret RSSI. Program ETRCP-LE mengubah RSSI menjadi urutan (rank order) lalu
kunci: potong deret menjadi potongan, ringkas tiap potongan menjadi satu angka, urutkan, dan urutan itulah
bahan kunci. "Pengaturan" adalah pilihan pada langkah-langkah itu.

| Pilihan | Pengaturan awal naskah (Sec. 3) | Pengaturan yang diuji (Sec. 7.7, mean/bin-32) |
|---|---|---|
| Panjang potongan | blok H-CAP | 32 sampel per bin, 8 bin per ronde |
| Cara meringkas potongan | rentang amplitudo dan total variation | rata-rata (mean); satu fitur lain median, cek naskah .docx Sec. 7.7 |
| Perkalian dengan angka publik (multiplier Layer 1) | ya | tidak, dihapus dan tidak diganti |
| Ruang kandidat urutan | sama | sama |
| Anggaran pencarian Bob (indoor) | sama | sama |
| Filter H-CAP | sama | sama |

Keberatan reviewer (R1-3, R2-2): pengaturan kolom kanan dipilih setelah mencoba beberapa varian pada 11 sesi
lama, lalu dinilai pada sesi yang sama. Data sesi ini dipakai untuk menguji pengaturan itu **tanpa diubah**.

Aturan saat analisis:
- Pakai pengaturan Sec. 7.7 apa adanya, jangan diubah setelah melihat hasil.
- Laporkan hasil apa adanya, termasuk bila buruk.
- Sebelum analisis, lengkapi freeze: fitur mean vs median, cara pairing Alice-Bob (primer sama dengan naskah,
  tambahan per `icmp.seq`), kriteria hasil (Bob vs kontrol identitas dan Bob vs Eve), hash kode ETRCP-LE.

## 6. Permintaan reviewer yang dijawab sesi ini
| Komentar | Yang dilakukan |
|---|---|
| R1-3, R2-2 (uji pada data baru) | Sesi hold-out indoor NLOS, pengaturan Sec. 7.7 dipakai tanpa diubah |
| R2-4 (sesi independen) | Hari berbeda, unit dongle Bob berbeda, kondisi kanal berbeda (pintu tertutup, kanal lebih ramai); penempatan sama |
| R1-2, R2-7 (pairing tingkat paket) | Nomor urut ICMP, flag retry, alamat TA/RA direkam identik di ketiga node |
| R1-2 (jam) | Jam ketiga node diverifikasi sinkron sebelum run |
| R1-7 (artefak) | Log per node, log orkestrator, laporan QC, status run |

Belum dijawab sesi ini: outdoor, variasi perangkat (radio sengaja sama), variasi penempatan, kondisi statis
(direncanakan di LAB1), dan semua analisis kunci.

## 7. Bahan untuk naskah
- **Sec. 4 dan 4.1**: tambahkan kampanye hold-out (tanggal, dua skenario, protokol sama, pengaturan dibekukan
  sebelum analisis). Nyatakan mobilitas tiap skenario, termasuk bahwa skenario E pada 23 Agu juga dengan
  Alice bergerak. Sebutkan kondisi pintu Room B pada sesi hold-out.
- **Sec. 4.1**: sebutkan posisi Eve untuk skenario E.
- **Sec. 7.7**: tambahkan subbagian hasil hold-out, dilaporkan terpisah dari 11 sesi lama.
- **Keterbatasan**: cakupan Eve lebih rendah dari sesi lama, jumlah sesi hold-out kecil, penempatan dan radio
  tidak divariasikan.
- **Response letter**: rujuk sesi ini untuk R1-3, R2-2, R2-4, dan sebutkan dengan jujur apa yang belum dicakup.
