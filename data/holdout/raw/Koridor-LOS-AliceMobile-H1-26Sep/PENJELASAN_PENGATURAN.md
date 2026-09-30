# Penjelasan "pengaturan" (konfigurasi analisis) dan kenapa reviewer mempersoalkannya

Dokumen ini menjelaskan dengan bahasa sederhana apa yang dimaksud "pengaturan", "freeze", dan
"hold-out" dalam konteks revisi, dan apa peran data Koridor 26 Sep di folder ini.

## 1. Data di folder ini belum menjadi kunci
Capture hanya menghasilkan deret angka RSSI (kekuatan sinyal yang diterima), misalnya di Alice:

    -45, -47, -44, -50, -52, -49, ...   (sekitar 5900 angka per node)

Yang mengubah angka RSSI menjadi kunci adalah program ETRCP-LE. Cara program itu bekerja:

| Langkah | Apa yang dilakukan | Contoh |
|---|---|---|
| 1 | Ambil deret RSSI | `-45, -47, -44, -50, ...` |
| 2 | Potong menjadi potongan kecil (window) | tiap potongan 32 angka |
| 3 | Ringkas tiap potongan menjadi satu angka (fitur) | rata-rata tiap potongan, hasilnya 8 angka: `-46, -51, -48, -53, -45, -44, -50, -52` |
| 4 | Urutkan 8 angka itu, catat urutannya (rank order) | terbesar ke terkecil: potongan 6, 5, 1, 3, 7, 2, 8, 4 |
| 5 | Bob melakukan hal yang sama pada RSSI miliknya | kalau kanal resiprokal, urutan Bob sama atau hampir sama dengan Alice, maka kunci tersepakati |

Urutan pada langkah 4 adalah bahan kunci. Bob mencocokkan urutannya dengan komitmen yang dikirim Alice,
dan boleh memperbaiki selisih kecil (pencarian tukar posisi, anggaran 100 percobaan untuk indoor).

## 2. Apa itu "pengaturan"
Pengaturan adalah pilihan-pilihan pada langkah 2 sampai 4:

| Pilihan | Pengaturan awal naskah (Sec. 3) | Pengaturan baru yang diuji (Sec. 7.7, disebut mean/bin-32) |
|---|---|---|
| Panjang potongan (langkah 2) | 1 blok 50 sampel (Scenario B) atau 2 blok (Scenario A) | 32 sampel per bin, 8 bin per ronde (256 sampel) |
| Cara meringkas (langkah 3) | rentang amplitudo (maks dikurangi min) dan total variation | rata-rata (mean); satu fitur lain memakai median (cek naskah .docx Sec. 7.7) |
| Dikalikan angka publik sebelum diurutkan | Ya (multiplier Layer 1 dari konstanta publik) | Tidak, multiplier dihapus dan tidak diganti |
| Ruang kandidat urutan | 212 | 212 (sama) |
| Anggaran pencarian Bob (indoor) | 100 | 100 (sama) |
| Filter H-CAP | blok 50 sampel, median filter kernel 3 | sama |

Perumpamaan: RSSI adalah bahan masakan, pengaturan adalah resepnya.

## 3. Kenapa reviewer mempersoalkan pengaturan ini
1. Naskah sendiri (Sec. 7.2 sampai 7.3) menemukan bahwa pada pengaturan awal, urutan Alice dan Bob sama
   karena perkalian dengan angka publik, bukan karena kanal. Penyerang tanpa kanal yang memegang angka
   publik itu bisa menebak urutannya (221 dari 420 ronde, lebih banyak dari Bob 112 dari 420).
2. Kemudian beberapa pilihan lain dicoba (Sec. 7.5). Rata-rata pada 32 sampel tanpa perkalian membuat
   urutan ditentukan oleh kanal (outdoor: Bob 7 dari 14 ronde, tiga penyerang 0).
3. Pilihan itu dicoba dan dinilai pada 11 sesi yang SAMA.

Keberatan reviewer (R1-3, R2-2): pengaturan dipilih setelah mencoba-coba pada data tertentu, lalu dinilai
pada data yang sama. Hasil yang bagus bisa saja karena pengaturannya cocok dengan keunikan data itu, bukan
karena metodenya memang bekerja umum. Yang diragukan adalah pemilihan resepnya, bukan bahannya
(pengukuranmu tidak dipersoalkan).

## 4. Apa itu "freeze" dan "hold-out"
- Freeze: mencatat pengaturan secara tertulis SEBELUM data baru dianalisis, lalu tidak mengubahnya.
  Pengaturan Sec. 7.7 sudah tertulis di naskah yang dikirim ke jurnal sebelum data ini ada, sehingga
  naskah itu sendiri adalah bukti pengaturan sudah ditetapkan lebih dulu.
- Hold-out: data yang tidak ikut dipakai untuk memilih pengaturan. Data Koridor 26 Sep di folder ini
  adalah hold-out.

Aturan yang harus dipegang saat analisis nanti:
- Data ini diolah dengan pengaturan Sec. 7.7 apa adanya.
- Pengaturan tidak boleh diubah setelah melihat hasil.
- Hasil dilaporkan apa adanya, termasuk bila buruk.

## 5. Posisi sama atau digeser
- Data 23 Agu (termasuk posisi-posisinya) dipakai saat memilih pengaturan.
- Hold-out di posisi yang sama menguji: apakah pengaturan tetap bekerja di tempat yang sama pada hari lain.
  Ini sudah sah, karena kanal pada hari lain adalah realisasi baru (fading, kepadatan kanal berbeda;
  terlihat dari rho, sd, dan jumlah RSSI unik yang bergeser dari 23 Agu).
- Hold-out di posisi yang digeser menguji: apakah pengaturan bekerja di tempat yang belum pernah dipakai
  untuk memilihnya. Tambahan kekuatannya kecil, biayanya nol.
- Sesi Koridor ini memakai posisi yang SAMA dengan 23 Agu.

## 6. Yang masih harus dilengkapi sebelum analisis
- Fitur mana yang memakai mean dan mana yang median: simbolnya hilang pada teks hasil ekstraksi, cek
  `Revisi\riyadh_ijies(1).docx` Sec. 7.7.
- Cara memasangkan sampel Alice dan Bob: primer sama dengan naskah (per indeks baris), tambahan per `icmp.seq`.
- Kriteria hasil: Bob vs kontrol identitas dan Bob vs Eve, uji Fisher exact per sesi.
- Hash kode ETRCP-LE (kode ada di VM lain, belum disalin ke proyek).
