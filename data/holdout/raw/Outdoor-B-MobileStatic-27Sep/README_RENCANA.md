# Outdoor Scenario B (mobile-static), hold-out revisi: rencana (pra-deklarasi)

Ditulis 2026-09-27 SEBELUM data outdoor apa pun direkam. Semua sesi di bawah dilaporkan apa pun hasilnya.
Konfigurasi analisis sudah dibekukan: `..\CONFIG_FROZEN.md` (hash di `..\CONFIG_FROZEN.sha256`).
Protokol capture: `..\CHECKLIST_OUTDOOR.md` bagian E0.

## Sesi hari ini (4 sesi, lokasi sawah sama dengan kampanye outdoor lama)
| Sesi | Tag / subfolder | Jarak penanda Alice dari Bob | Pasangan trial lama |
|---|---|---|---|
| B1 | `B1-Outdoor-MobileStatic-10m-H1-28Sep` | 10 m | B1 |
| B2 | `B2-Outdoor-MobileStatic-20m-H1-28Sep` | 20 m | B2 |
| B3 | `B3-Outdoor-MobileStatic-30m-H1-28Sep` | 30 m | B3 (trial lama yang tidak menghasilkan kunci, sengaja diulang) |
| B4 | `B4-Outdoor-MobileStatic-40m-H1-28Sep` | 40 m | B4 |

Urutan pelaksanaan: B1, B2, B3, B4. Bila satu sesi gagal QC karena masalah teknis, sesi itu diulang dengan
akhiran `b` pada tag dan run yang gagal tetap disimpan.

## Peran
| Node | Perangkat | Status |
|---|---|---|
| Bob (penerima) | Raspberry Pi 5, AR9271 | DIAM di pojok sawah (posisi sama dengan kampanye lama) |
| Eve / Charlie (penyadap pasif) | VM di laptop, AR9271 passthrough | DIAM, 30 cm dari Bob (sama dengan kampanye lama) |
| Alice (pengirim) | Raspberry Pi 4, AR9271 | BERGERAK di pematang, dipegang sambil jalan santai |

## Pola gerak Alice (ISI SEBELUM SESI B1, jangan diubah setelahnya)
- Ditetapkan 2026-09-27 sebelum sesi B1: Alice berjalan bolak-balik menjauh dan mendekati Bob, antara dekat Bob
  dan penanda jarak sesi itu (B1: 0 s.d. 10 m, B2: 0 s.d. 20 m, B3: 0 s.d. 30 m, B4: 0 s.d. 40 m), jalan santai,
  Pi dipegang. Pola ini sama dengan kampanye outdoor lama menurut pelaksana.
- Catatan untuk naskah: Sec. 4 menulis "Alice traverses 10-14 m at separations of 10, 20, 30 and 40 m"; itu tidak
  sesuai dengan pola sebenarnya dan harus dikoreksi saat revisi.

## Protokol ukur (identik dengan indoor)
6000 paket ICMP pada 10 pps (sekitar 10 menit), payload 56 B, IBSS `asmodeus` kanal 11, 20 MHz, TX 20 dBm,
`probe-scenario.sh` identik di tiga node, CSV 14 kolom (`icmp.seq`, retry, TA/RA), jam sinkron NTP lewat A55.
QC lapangan dengan syarat ayunan RSSI (`--mobile`).

## Yang berbeda dari kampanye outdoor lama (dicatat untuk naskah)
- Durasi 6000 paket per sesi (lama sekitar 120 s, 1071 s.d. 1211 baris per node)
- Capture tingkat paket identik di tiga node (lama: tanpa nomor urut, retry, log capture, tool Eve berbeda)
- Perangkat: Alice Pi 4, Bob Pi 5, Eve VM (lama: Alice Pi 5, Bob Jetson Nano, Eve laptop)
- Jam tersinkron NTP

## Aturan kegagalan QC karena jarak (ditetapkan 28 Sep 22:13, SEBELUM B3 direkam)
- Di 30 m dan 40 m, kehilangan kontak sesaat antara Alice dan Bob diperkirakan terjadi dan merupakan bagian dari hasil.
- Bila QC lapangan gagal HANYA pada item loss (>5%) atau jumlah sampel (<90%) karena jarak, run itu TIDAK diulang
  dan dilaporkan apa adanya (kehilangan kontak adalah sifat kanal pada jarak itu).
- Run hanya diulang bila penyebabnya teknis: node tidak launch, file tidak ada, dongle/monitor mati, capture terpotong,
  CSV kosong, atau Eve tidak merekam. Run yang gagal tetap disimpan.
- Mulai B3: Alice berdiri di dekat Bob saat preflight dan start (A55 hanya menjangkau sekitar 1 m), lalu berjalan
  bolak-balik antara dekat Bob dan penanda. Pola gerak tetap seperti yang ditetapkan.
- ARP statis Alice-Bob di link ad-hoc dipasang sebelum B3 (setelah satu smoke test mengirim 0 ICMP karena ARP gagal).

## Pelaksanaan
- Dilaksanakan 2026-09-28 (rencana ditulis 27 Sep; nama folder tetap). Tag sesi memakai akhiran `-28Sep`.
- MAC dongle hari ini (dicek 16:53): Alice `ec:08:6b:13:df:df`, Bob `ec:08:6b:14:23:a5`, Eve (Charlie) AR9271 passthrough.
- Jaringan kontrol A55 (subnet 10.99.105.x): Alice 10.99.105.47, Bob 10.99.105.254, laptop 10.99.105.229.
- Percobaan pertama Pi tidak masuk A55; setelah Pi dicabut-colok dengan hotspot menyala, keduanya tersambung dalam sekitar 40 detik.

## Catatan lapangan per sesi (isi setelah tiap sesi)
| Sesi | Jam mulai | MAC dongle A / B / E | Cuaca, angin | Orang lain di sekitar | Catatan |
|---|---|---|---|---|---|
| B1 | 17:08:23 | ec:08:6b:13:df:df / ec:08:6b:14:23:a5 / AR9271 VM | sore | tidak ada | Alice mulai di penanda. QC LULUS |
| B2 | 17:38:37 | ec:08:6b:13:df:df / ec:08:6b:14:23:a5 / AR9271 VM | menjelang gelap | tidak ada | Percobaan pertama batal sebelum capture (Bob tak terjangkau A55, -82 dBm; log `run_log_abort1.txt`); HP A55 dipindah ke dekat Bob. Alice mulai di penanda. QC LULUS |
| B3 | 22:15:04 | ec:08:6b:14:23:a5 / c4:e9:84:0f:1d:16 / AR9271 VM | malam | tidak ada | Pi di-reboot dan dongle tertukar sebelum B3. Watchdog A55 dan ARP statis dipasang; satu smoke test mengirim 0 ICMP (ARP). Alice mulai di dekat Bob. QC LULUS |
| B4 | 22:33:59 | ec:08:6b:14:23:a5 / c4:e9:84:0f:1d:16 / AR9271 VM | malam | tidak ada | Alice mulai di dekat Bob. QC LULUS |

Kolom cuaca diisi perkiraan dari jam; perbaiki bila ada catatan lebih tepat.
