# Checklist kampanye outdoor (hold-out revisi)

Tujuan: sesi outdoor baru dengan capture tingkat paket (R1-2, R2-7), konfigurasi Sec. 7.7 dibekukan dan diuji
tanpa diubah (R1-3, R2-2), lintas hari dengan Eve ikut (R2-4).
Keputusan akhir ulang outdoor atau reframing: bersama pembimbing sebelum hari-H.

## A. Sudah disiapkan (27 Sep 2026)
- [x] Alice dan Bob: link ukur (IBSS `asmodeus`, kanal 11) dan `wlan1mon` naik otomatis saat boot (`adhoc-wlan1.service`)
- [x] Charlie: `snif0` monitor kanal 11 naik otomatis saat VM boot (`sniff-monitor.service`)
- [x] Alice: profil WiFi `a55-open` (A55 tanpa password, autoconnect, prioritas 50). Profil lama A55 ber-password dimatikan autoconnect-nya
- [x] Bob: profil `A55` (tanpa password, autoconnect, prioritas 50). Profil `A55 1` ber-password dimatikan autoconnect-nya
- [x] Huawei tetap prioritas lebih tinggi di Alice (100), jadi di lab/rumah node tetap memakai Huawei; di sawah otomatis pindah ke A55
- [x] Laptop: profil A55 ada (Open), mode "Connect manually"; sambungkan manual di lapangan
- [x] Uji sambung ke A55 (27 Sep 14:45): Alice dan Bob melihat A55, tersambung dengan profil tanpa password,
      dapat IP (Alice 10.247.0.47, Bob 10.247.0.254, gateway 10.247.0.209), ping gateway dan internet 0% loss,
      DNS jalan, lalu kembali ke Huawei otomatis. IP bisa berubah (DHCP), cek ulang di lapangan.
- [x] Uji BOOT tanpa Huawei (27 Sep 14:47): autoconnect Huawei dimatikan sementara, Alice dan Bob di-reboot.
      Saat boot keduanya otomatis tersambung ke A55, internet jalan, jam sinkron NTP, dan link ukur IBSS kanal 11
      naik sendiri, semuanya dalam 60 detik tanpa layar dan keyboard. Setelah itu Huawei dipulihkan dan file uji dihapus.
- [ ] Catatan: setelah Pi mati lama, jam saat boot = jam shutdown terakhir sampai NTP sinkron lewat A55.
      Jangan mulai run sebelum `synchronized: yes`.

- [x] (28 Sep 21:45) Watchdog A55 dipasang di Alice dan Bob: profil A55 dengan percobaan sambung ulang tanpa batas
      (`autoconnect-retries 0`), plus timer `a55-watchdog.timer` tiap 20 detik yang langsung menyambung ke A55
      bila `wlan0` putus dan A55 terlihat. Alasan: Alice putus dari A55 saat jauh dan NetworkManager memblokir
      sambung ulang 5 menit setelah 4 kali gagal. Terpasang di Alice lewat jalur dongle Bob.

## B. H-1 (malam sebelum)
- [ ] Keputusan dengan pembimbing: jumlah sesi dan durasi (lihat bagian E)
- [ ] Freeze konfigurasi ditulis dan di-hash SEBELUM data outdoor direkam (lihat `*/PENJELASAN_PENGATURAN.md` bagian 5/6)
- [ ] Pra-deklarasi rencana sesi outdoor ditulis di README folder outdoor (aturan pemilihan sesi, termasuk alasan bila B4 dilewati)
- [ ] Jawab 3 pertanyaan geometri (bagian F)
- [ ] Charge penuh: power bank Alice, power bank Bob, laptop (Charlie berjalan di laptop)
- [ ] Kuota data HP A55 cukup (untuk sinkron jam NTP)
- [ ] Cek MAC dongle per node dan catat (unit dongle Alice dan Bob pernah tertukar)

## C. Bawa
- [ ] Alice (Pi 4) + dongle AR9271 + power bank + kabel
- [ ] Bob (Pi 5) + dongle AR9271 + power bank + kabel
- [ ] Laptop (VM Charlie) + dongle AR9271 Eve + charger bila ada sumber listrik
- [ ] HP A55 (hotspot) + power bank HP
- [ ] Meteran/tali ukur 40 m, penanda jarak (10, 20, 30, 40 m), lakban/patok
- [ ] Kursi atau alas untuk Bob dan laptop Eve (di atas tanah, antena tegak)
- [ ] HP kedua untuk foto dan stopwatch
- [ ] Dongle AR9271 cadangan, kabel USB cadangan

## D. Di lapangan, urutan nyala
1. Nyalakan hotspot A55 (tanpa password, data seluler ON) PALING DULU.
2. Nyalakan Alice dan Bob. Tunggu sekitar 1 menit.
3. Sambungkan laptop ke A55, nyalakan VM Charlie.
4. Claude: cek ketiga node (IP baru di `nodes.ini`, jam `synchronized: yes`, IBSS, monitor). Jam belum sinkron = jangan mulai.
5. Smoke test 60 paket di posisi sesi pertama.
6. Per sesi: pasang posisi, catat MAC dan jarak, jalankan run, tunggu QC LULUS, isi catatan lapangan.

## E0. KONFIGURASI OUTDOOR FINAL (diputuskan 27 Sep 2026, jangan diubah; tidak ada kesempatan mengulang)
Capture (menjawab R1-2, R2-7):
- 6000 paket ICMP per sesi pada 10 pps (sekitar 10 menit), SAMA dengan indoor lama dan hold-out indoor
- Payload 56 B, IBSS `asmodeus`, kanal 11 (2462 MHz), 20 MHz, TX 20 dBm, power save off
- `probe-scenario.sh` identik di Alice, Bob, Eve; ekspor CSV 14 kolom (termasuk `icmp.seq`, `wlan.fc.retry`, TA/RA); log dumpcap per node
- Jam ketiga node sinkron NTP lewat A55 (`synchronized: yes`) sebelum setiap run
- Eve ikut di SEMUA sesi dengan pipeline yang sama
- Perangkat: Alice Pi 4, Bob Pi 5, Eve VM di laptop, radio AR9271 di ketiganya; catat MAC dongle per sesi

Sesi (menjawab R1-3, R2-2, R2-4):
- 7 sesi, satu pasangan baru untuk setiap trial lama: A1, A2, A3 (hari 1) dan B1, B2, B3, B4 (hari 2)
- Geometri, jenis gerak, dan posisi Eve sama dengan kampanye outdoor lama
- Jumlah sesi outdoor TIDAK harus sama dengan indoor (indoor hold-out 3 sesi)

Analisis (menjawab R1-3, R2-2), dibekukan SEBELUM data outdoor direkam:
- Pengaturan Sec. 7.7 mean/bin-32: window 32 sampel, 8 bin per ronde, fitur rata-rata (cek mean/median di .docx), multiplier publik dihapus
- Anggaran pencarian Bob sesuai naskah Sec. 7.6: 500 untuk Scenario A, 100 untuk Scenario B
- Tidak diubah setelah melihat hasil; hasil buruk tetap dilaporkan
- Run yang gagal QC karena masalah teknis boleh diulang di lapangan, run gagal tetap disimpan

## E1. KEPUTUSAN 28 Sep 2026: skenario A (dual-mobile) DITUNDA, bukan dibatalkan
- Status terbaru: pelaksana akan mencari orang kedua. Bila dapat, A1 s.d. A3 diambil sesuai E0. Bila tidak, berlaku
  penanganan cadangan di bawah.
- Sebelum A diambil, kunci dulu pola gerak A: (1) bersamaan dan sejajar atau (2) bebas; panjang lintasan A1 dan A2;
  gerak Alice di A3. Jalan bergantian TIDAK boleh.

### Penanganan cadangan bila orang kedua tidak ada
- Alasan: dual-mobile butuh dua pembawa node yang bergerak bersamaan; hanya satu orang tersedia dan tidak bisa ditambah.
- Jalan bergantian ditolak: pada setiap saat hanya satu node bergerak, sehingga secara kanal sama dengan mobile-static
  dan tidak sah sebagai pasangan A1 s.d. A3.
- Diputuskan sebelum analisis kunci pada data hold-out mana pun dijalankan (yang sudah dilihat hanya QC lapangan B1, B2).
- Penanganan di naskah: outdoor hold-out = Scenario B saja; hasil Scenario A dari kampanye lama tetap dilaporkan dengan
  label "suggestive" (pairing per indeks, tanpa ID paket; opsi yang disebut reviewer R2-7); dicatat sebagai keterbatasan
  dan dijelaskan di response letter. Perlu konfirmasi pembimbing.
- Sisa outdoor: B3 (30 m) dan B4 (40 m), wajib diambil sesuai pra-deklarasi.

## E. Rencana sesi
| Hari | Sesi | Geometri |
|---|---|---|
| Hari 1 | A1, A2, A3 | Dual-mobile: Alice dan Bob jalan di dua pematang, jarak 10 m, 15 m, 10 m (A3: Bob keliling 68 m); Eve diam 50 cm dari tepi sawah |
| Hari 2 | B1, B2, B3, B4 | Mobile-static: Bob diam di pojok, Eve 30 cm dari Bob, Alice di sekitar 10, 20, 30, 40 m (B4 opsional, B3 wajib) |

- Durasi per sesi: 6000 paket (10 menit), sama untuk semua sesi (lihat E0).
- Eve wajib ikut di semua sesi, memakai pipeline capture yang sama.
- Perangkat: Alice Pi 4, Bob Pi 5, Eve VM (berbeda dari kampanye outdoor lama: Pi 5 + Jetson Nano + laptop). Catat di naskah.
- Jangan ulang sesi karena hasilnya jelek; ulang hanya bila QC gagal karena masalah teknis, dan simpan run yang gagal.

## F. Pertanyaan geometri yang harus dijawab sebelum hari-H
1. Tipe B: TERJAWAB. Alice bolak-balik antara dekat Bob dan penanda (0 s.d. 10/20/30/40 m). Naskah Sec. 4 ("10-14 m") perlu dikoreksi.
2. Tipe A: panjang lintasan Alice dan Bob di A1 dan A2, dan apakah keduanya jalan bersamaan dan searah?
3. Posisi Eve: ulang persis (50 cm / 30 cm) seperti kampanye lama (disarankan, reviewer tidak meminta perubahan).

## G. Catatan
- A55 terbuka tanpa password: siapa pun di dekat lokasi bisa ikut tersambung. SSH tetap terenkripsi, tetapi
  password node lemah dan pengambilan file lewat HTTP tidak terenkripsi. Risiko kecil di sawah; matikan hotspot setelah selesai.
- Pairing per `icmp.seq` tidak bergantung jam, tetapi R1-2 meminta jam tersinkron, jadi pastikan NTP sinkron.
- Bila A55 tidak tersedia, cadangan: kabel LAN laptop ke Bob, Alice dijangkau lewat dongle Bob (hanya saat dalam jangkauan).
