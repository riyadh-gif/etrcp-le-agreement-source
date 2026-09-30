# LAB1 statis (hold-out revisi): apa yang dilakukan dan pengaturan yang diuji

Dokumen pendamping untuk merevisi naskah. Isinya langkah yang dilakukan pada sesi ini dan pengaturan
analisis yang dimaksud reviewer. Sengaja tanpa angka statistik; angka ada di `README_FINAL.md` dan
`gate_report.json`, dan angka hasil kunci baru boleh dihitung setelah freeze dilengkapi.

## 1. Posisi sesi ini dalam revisi
- Sesi ini adalah data **hold-out** untuk kondisi **statis**: data baru, direkam setelah pengaturan analisis
  Sec. 7.7 tertulis di naskah, dan tidak pernah dipakai untuk memilih pengaturan itu.
- Mengulang skenario C naskah (laboratorium, LOS, semua node diam) di hari lain, posisi dan protokol sama.
- Pentingnya: klaim Sec. 7.7.3 (konfigurasi gagal terbuka di indoor) terutama bertumpu pada kondisi kanal diam.
  Dua sesi hold-out lain hari ini (Koridor, 1Tembok) sama-sama dengan Alice bergerak, jadi hanya sesi ini yang
  menguji kondisi statis pada data baru.

## 2. Apa yang dilakukan (urutan kerja)
1. Rencana run ditulis lebih dulu di `README_SKENARIO.md` sebelum data apa pun direkam (pra-deklarasi):
   Run 1 replikasi posisi 23 Agu, Run 2 (Eve dipindah) bila dilanjutkan.
2. Semua node diperiksa: radio AR9271, link ad-hoc kanal 11, monitor interface, skrip capture identik,
   jam sinkron NTP.
3. Smoke test singkat (60 paket) di posisi LAB1 untuk memastikan jalur capture. Disimpan terpisah, bukan hold-out.
4. Run 1: ketiga node diluncurkan serentak, semua node diam, tidak ada orang bergerak di ruangan.
5. Saat Run 1 berjalan dan sebelum hasilnya dilihat, diputuskan Run 2 tidak dilaksanakan karena reviewer tidak
   meminta Eve dipindah. Keputusan dan alasannya dicatat.
6. File diambil dari ketiga node, pemeriksaan kualitas otomatis tanpa syarat ayunan RSSI (statis). Hasil: lulus.
7. Perubahan level RSSI antara smoke test dan run, serta fluktuasi di menit-menit awal, dicatat apa adanya
   tanpa mengulang run.

## 3. Protokol ukur (sama dengan 23 Agu)
- Link ad-hoc IBSS `asmodeus`, kanal 11 (2462 MHz), 20 MHz, daya pancar 20 dBm.
- ICMP echo 10 paket per detik, 6000 paket, sekitar 10 menit.
- RSSI dari header radiotap, CSV 14 kolom sama di ketiga node, pcapng mentah disimpan.
- Alice (Pi 4) pengirim, Bob (Pi 5) penerima, Eve (VM, USB passthrough) penyadap pasif.

## 4. Kondisi lapangan
- Semua node diam di posisi 23 Agu: Alice-Bob 9 ubin, Eve 19 cm dari Alice.
- Tidak ada benda dipindah, tidak ada orang bergerak selama run.
- Pintu lab tertutup, AC dan AP TP-Link tidak diubah.
- Dilakukan malam hari (sesi 23 Agu siang, dengan orang lewat sesekali).

## 5. Pengaturan analisis yang diuji (yang dimaksud reviewer)
Capture hanya menghasilkan deret RSSI. Program ETRCP-LE mengubah RSSI menjadi urutan (rank order) lalu kunci:
potong deret menjadi potongan, ringkas tiap potongan menjadi satu angka, urutkan, dan urutan itulah bahan
kunci. "Pengaturan" adalah pilihan pada langkah-langkah itu.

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
- Laporkan hasil apa adanya, termasuk bila buruk (untuk kondisi statis, naskah sendiri memperkirakan gagal).
- Sebelum analisis, lengkapi freeze: fitur mean vs median, cara pairing Alice-Bob (primer sama dengan naskah,
  tambahan per `icmp.seq`), kriteria hasil (Bob vs kontrol identitas dan Bob vs Eve), hash kode ETRCP-LE.

## 6. Permintaan reviewer yang dijawab sesi ini
| Komentar | Yang dilakukan |
|---|---|
| R1-3, R2-2 (uji pada data baru) | Hold-out indoor kondisi statis, pengaturan Sec. 7.7 tanpa diubah |
| R2-4 (sesi independen) | Hari berbeda, unit dongle Bob berbeda, kanal lebih ramai; penempatan sama |
| R1-2, R2-7 (pairing tingkat paket) | Nomor urut ICMP, flag retry, TA/RA direkam identik di ketiga node |
| R1-2 (jam) | Jam ketiga node diverifikasi sinkron |
| R1-7 (artefak) | Log per node, log orkestrator, laporan QC, status run, pra-deklarasi rencana |

Belum dijawab sesi ini: outdoor, variasi perangkat, variasi penempatan (Run 2 tidak dilaksanakan), NLOS statis,
dan semua analisis kunci.

## 7. Bahan untuk naskah
- **Sec. 4 dan 4.1**: tambahkan kampanye hold-out indoor tiga sesi (Koridor bergerak, 1Tembok bergerak, LAB1
  statis), tanggal, protokol sama, pengaturan dibekukan sebelum analisis. Nyatakan mobilitas tiap skenario
  secara eksplisit (C statis, D dan E Alice bergerak, F statis) untuk kampanye lama maupun hold-out.
- **Sec. 4 ("measured once")**: ungkapkan bahwa percobaan pertama 2Tembok pada 23 Agu gagal dan diulang.
- **Sec. 7.7.3**: tambahkan hasil hold-out statis, dilaporkan terpisah dari 11 sesi lama, lalu nyatakan apakah
  klaim "gagal terbuka di indoor" bertahan pada data baru.
- **Keterbatasan**: jumlah sesi hold-out kecil, penempatan dan radio tidak divariasikan, Eve tetap 19 cm dari
  Alice, level RSSI sesi ini bergeser tanpa penyebab yang diketahui.
- **Response letter**: rujuk sesi ini untuk R1-3, R2-2, R2-4, dan sebutkan dengan jujur apa yang belum dicakup.
