# CONFIG FROZEN: pengaturan analisis hold-out (dibekukan sebelum data outdoor direkam)

- Dibekukan: 2026-09-27, sebelum sesi outdoor pertama (Scenario B) direkam
- Berlaku untuk: semua data hold-out, yaitu indoor 26 Sep (Koridor, 1Tembok, LAB1) dan outdoor baru (A1 s.d. A3, B1 s.d. B4)
- Sumber: naskah `Revisi\riyadh_ijies(1).docx` Sec. 7.6 dan 7.7 (dikutip dari teks asli .docx, termasuk simbol)
- Aturan: pengaturan ini TIDAK diubah setelah hasil apa pun dari data hold-out dilihat. Hasil buruk tetap dilaporkan.
- Integritas: hash SHA-256 file ini disimpan di `CONFIG_FROZEN.sha256`, dibuat saat pembekuan.

## 1. Konfigurasi yang diuji (Sec. 7.7, "mean/bin-32")
Kutipan naskah Sec. 7.7: "The per-bin feature becomes the window mean for RO1 and its median for RO2, in place of
the amplitude range and the total variation. The window becomes 32 samples, so a round accumulates 256 samples
across successive H-CAP blocks ... The multiplication by vb is removed and nothing replaces it. Every round carries
eight bins and a 212-candidate space; the search budget and all other stages are unchanged."

| Parameter | Nilai beku |
|---|---|
| Fitur per bin untuk RO1 | rata-rata (mean) window |
| Fitur per bin untuk RO2 | median window |
| Panjang window per bin | 32 sampel |
| Bin per ronde | 8 (256 sampel per ronde, lintas blok H-CAP berurutan) |
| Multiplier publik Layer 1 (`vb`) | dihapus, tidak diganti |
| Ruang kandidat | 212 |
| Anggaran pencarian swap Bob | 500 untuk Scenario A; 100 untuk Scenario B dan semua sesi indoor (Sec. 7.6) |
| H-CAP | tidak diubah (blok 50 sampel, median filter kernel 3, ambang dan margin seperti Sec. 3) |
| Tahap lain (enkapsulasi, komitmen, HKDF, dll.) | tidak diubah dari naskah |

## 2. Pemasangan sampel Alice-Bob
- Primer: persis seperti pipeline yang menghasilkan Tabel Sec. 7.7 (tanpa perubahan kode), supaya ini uji hold-out dari konfigurasi yang dilaporkan.
- Sekunder (dilaporkan terpisah, diberi label): pemasangan per `icmp.seq` dengan retransmisi (`wlan.fc.retry = 1`) dibuang, hanya kemunculan pertama per nomor urut.

## 3. Yang dilaporkan per sesi (tanpa memilih)
- Jumlah ronde diumumkan, dapat direkonstruksi Bob, dan dipulihkan Bob
- Pemulihan oleh kontrol identitas, penyerang input konstan (enam level), dan Eve dari capture-nya sendiri
- Rata-rata jarak Cayley Alice-Bob dan Alice-Eve, dibanding pasangan acak
- Uji Fisher exact per sesi: Bob vs kontrol identitas, Bob vs Eve
- Semua sesi hold-out dilaporkan, termasuk yang gagal QC teknis (dengan keterangan)

## 4. Kode
- Kode ETRCP-LE yang dipakai harus versi yang menghasilkan Tabel Sec. 7.7 naskah, tanpa perubahan.
- Kode ada di VM lain dan belum disalin ke proyek. Hash (SHA-256) kode dicatat di file ini SEBELUM analisis hold-out dijalankan:
  - ETRCP-LE (Alice): ______
  - ETRCP-LE (Bob) / runner: ______
  - Commit / tanggal: ______

## 5. Data
- Protokol capture: `CHECKLIST_OUTDOOR.md` bagian E0 (6000 paket, 10 pps, pipeline identik di tiga node).
- Data hold-out indoor: `skenariorevisi\{Koridor-LOS-AliceMobile,1Tembok-NLOS-AliceMobile,LAB1-LOS-Statis}-H1-26Sep`.
