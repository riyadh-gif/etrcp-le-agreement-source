# CODE FROZEN: kode algoritma untuk analisis hold-out

- Dibekukan: 2026-09-29 06:35:05 UTC, SEBELUM pipeline dijalankan pada data hold-out mana pun.
- Pelengkap `CONFIG_FROZEN.md` (sha256 d7a8719a…), yang bagian 4-nya kosong. File itu sengaja tidak disunting
  supaya hash-nya tetap sah.
- "VM lain" di CONFIG_FROZEN.md = mesin Bob (<BOB_HOST>). Kode sisi Alice ada di proyek ini.
- Konfigurasi §7.7 dipilih lewat variabel lingkungan `ETRCP_MODE=mean32x` (BUKAN `mean32`): itulah mode yang
  menghasilkan tabel §7.7 (`hasil/bagian4/gate/run_gate.sh`, `hasil/bagian4/full/run_full.sh`, 28 Agu 2026).
  `mean32x` = `mean32` ditambah pembuangan blok yang Bob tandai DROP. Jalur asli (§6) = `ETRCP_MODE=orig`.
- KOREKSI sebelum analisis apa pun: versi pertama file ini (06:35 UTC, sha256 f46eb37a…) menulis `mean32`.
  Diperbaiki setelah membaca skrip Bagian 4, sebelum pipeline dijalankan. Enam hash kode tidak berubah.
- Kode ini SESUDAH perbaikan chain-index R43 (10 Sep 2026; cadangan pra-perbaikan:
  `arsip/kode_lama/pre_r43_20260910_0441/`). Keputusan penulis 2026-09-29: sebelas sesi lama DIJALANKAN ULANG
  dengan kode ini (R2-6), dan hasilnya harus mereproduksi angka §6 dan §7.7 sebelum hasil hold-out dibaca.

## Kode algoritma (dibekukan)

| Sisi | Berkas | sha256 |
|---|---|---|
| Alice | ETRCP_LE_Alice.py | d8661d4a5e36d6a61628fe020dcf8b97e1e2ad18ca992a779a57d3d7f0a0a2e0 |
| Alice | MR_ETRCP_SC_Alice.py | b4ec224ab20270da46bd247bc5eccf5fb89f905037ace8917d010556270bfab5 |
| Alice | hcap_alice.py | 1cd43a7d11c3bd3939a5e6534cc5be2877c05e7804026c2881a097717ff003bd |
| Bob | ETRCP_LE_Bob.py | 964aff732bde3bdbd290c87a2d7470f893300ea85e8e7d89f46662e6ec327cc0 |
| Bob | MR_ETRCP_SC_Bob.py | c6cc6da1a4e2b9cc8c13c013f86f6c10be7f7674bd162d84bf8a578839772d61 |
| Bob | hcap_bob.py | b1733b20ddc5e5093b2c0fa921aaf13226839e250248fe301c06095d5d8e0f72 |

## Orkestrator (belum final)

`run_pipeline_mr.py` saat ini: 46b2444b450ef0e9de5c893a960bbb36c79440f8ab61b3332cea3de907c68c78

Daftar skenario tertanam di file ini, jadi sesi hold-out harus didaftarkan dulu. Perubahan yang diizinkan HANYA
pendaftaran data: path, durasi probing, profil, dan T_max sesuai CONFIG_FROZEN.md (A: 500; B dan indoor: 100).
Sesudah itu hash-nya dicatat di sini beserta diff-nya, sebelum dijalankan.

## Skenario dua tembok (F)

Dikeluarkan dari kampanye hold-out atas keputusan penulis 2026-09-29, SEBELUM hasil apa pun dari hold-out dilihat.
Tidak direkam. Hold-out = 3 indoor (LAB1, Koridor, 1Tembok) + 7 outdoor (A1–A3, B1–B4).

## Orkestrator final (hold-out)

- Ditulis: 2026-09-29 07:11:46 UTC, SEBELUM run hold-out apa pun (orig maupun mean32x) dijalankan.
- Sebelum: 46b2444b450ef0e9de5c893a960bbb36c79440f8ab61b3332cea3de907c68c78 (cadangan `arsip/kode_lama/pre_holdout_20260929/run_pipeline_mr.py`)
- Sesudah: c0b6c21fcebe902c045359ec51b14cb5166e67ea580235ef95e4a408d0098b88
- Isi perubahan: hanya pendaftaran data (PROBING_TIMES, DATASETS, INDOOR_PROFILE) untuk HO_* dan HO_EVE_*.
  Diperiksa: 54 fungsi identik secara AST dengan versi sebelum; entri lama ketiga kamus tak berubah.
  Efek samping yang diketahui: `run_pipeline_mr.py ALL` kini ikut menjalankan 20 kunci HO_* (ALL = semua kunci DATASETS).
- Profil: HO_A1..A3 (+Eve) = aulia (T_max 500); HO_B1..B4, HO_LAB1, HO_KORIDOR, HO_NLOS1 (+Eve) = mita (T_max 100).
- Durasi probing: rentang frame.time_epoch CSV Alice (aturan yang mereproduksi 596.65/601.85/601.87/701.88 untuk IN_*).

### Catatan verifikasi hash `hcap_bob.py` (Bob)
Pemeriksaan sebelum run mendapati `hcap_bob.py` di Bob = 1eaeb7dee5f9da488664bebf4a352bf710f22f05e94e72d70b621a666870bad1,
bukan b1733b20… di tabel di atas. Penyebab (diverifikasi, bukan dugaan): berkas ini DITULIS ULANG oleh
`deploy_run_bob_hcap()` di `run_pipeline_mr.py` pada setiap run, dari templat f-string yang tertanam di orkestrator,
dengan hanya INPUT_FILE / OUTPUT_DIR / _src_filter yang berbeda. Membangkitkan ulang templat tanpa deploy memberi
persis b1733b20… untuk input AULIA_S1 dan persis 1eaeb7de… untuk input IN_EVE_NLOS2 (run terakhir R2-6, 06:49 UTC).
Jadi hash `hcap_bob.py` berubah tiap run dan tidak bisa dipakai sebagai hash beku; yang beku adalah templatnya
(sha256 ast.unparse templat = 61951622455194de96944a9fe29bac81b2adfbcef5a2c59c37af140a2018dfec, sama sebelum dan
sesudah pendaftaran hold-out). `hcap_alice.py` juga ditambal tiap run (baris INPUT_FILE), tetapi selalu ke
/tmp/hcap_alice_input.csv sehingga hash-nya tetap.

### Diff lengkap
```diff
--- arsip/kode_lama/pre_holdout_20260929/run_pipeline_mr.py	2026-09-10 04:46:41.974161720 +0000
+++ run_pipeline_mr.py	2026-09-29 07:11:12.407543872 +0000
@@ -230,6 +230,28 @@
     "IN_EVE_KORIDOR": 601.85,
     "IN_EVE_NLOS1": 601.87,
     "IN_EVE_NLOS2": 701.88,
+    # Hold-out revisi (26 Sep indoor, 28 Sep outdoor). Aturan sama dengan indoor lama:
+    # rentang frame.time_epoch CSV Alice (hasil/holdout_20260929/probing_times.txt).
+    "HO_LAB1": 601.88,
+    "HO_KORIDOR": 601.81,
+    "HO_NLOS1": 601.89,
+    "HO_A1": 601.83,
+    "HO_A2": 601.83,
+    "HO_A3": 601.90,
+    "HO_B1": 601.82,
+    "HO_B2": 601.85,
+    "HO_B3": 601.85,
+    "HO_B4": 601.83,
+    "HO_EVE_LAB1": 601.88,
+    "HO_EVE_KORIDOR": 601.81,
+    "HO_EVE_NLOS1": 601.89,
+    "HO_EVE_A1": 601.83,
+    "HO_EVE_A2": 601.83,
+    "HO_EVE_A3": 601.90,
+    "HO_EVE_B1": 601.82,
+    "HO_EVE_B2": 601.85,
+    "HO_EVE_B3": 601.85,
+    "HO_EVE_B4": 601.83,
 }
 
 # Dataset mapping — actual paths discovered on disk
@@ -361,6 +383,37 @@
     },
 }
 
+# ---- Hold-out revisi (revisi/skenariorevisi, disalin ke data_holdout/) ------
+# Pendaftaran data saja: path, durasi probing, profil. Eve dipecah per ip.src
+# persis seperti files/indoor/*/Eve (hasil/holdout_20260929/prep_data_holdout.py).
+A_HO = f"{ALICE_BASE}/data_holdout"
+B_HO = f"{BOB_BASE}/data_holdout"
+_HO_RUNS = {
+    "LAB1":    ("LAB1-LOS-Statis-H1-26Sep", "Hold-out indoor LOS Lab, statis (26 Sep)"),
+    "KORIDOR": ("Koridor-LOS-AliceMobile-H1-26Sep", "Hold-out indoor LOS Koridor, Alice bergerak (26 Sep)"),
+    "NLOS1":   ("1Tembok-NLOS-AliceMobile-H1-26Sep", "Hold-out indoor NLOS 1 tembok, Alice bergerak (26 Sep)"),
+    "A1": ("A1-Outdoor-DualMobile-10m-H1-28Sep", "Hold-out outdoor A1 dual-mobile 10 m (28 Sep)"),
+    "A2": ("A2-Outdoor-DualMobile-15m-H1-28Sep", "Hold-out outdoor A2 dual-mobile 15 m (28 Sep)"),
+    "A3": ("A3-Outdoor-DualMobile-Perimeter-H1-28Sep", "Hold-out outdoor A3 dual-mobile perimeter (28 Sep)"),
+    "B1": ("B1-Outdoor-MobileStatic-10m-H1-28Sep", "Hold-out outdoor B1 mobile-static 10 m (28 Sep)"),
+    "B2": ("B2-Outdoor-MobileStatic-20m-H1-28Sep", "Hold-out outdoor B2 mobile-static 20 m (28 Sep)"),
+    "B3": ("B3-Outdoor-MobileStatic-30m-H1-28Sep", "Hold-out outdoor B3 mobile-static 30 m (28 Sep)"),
+    "B4": ("B4-Outdoor-MobileStatic-40m-H1-28Sep", "Hold-out outdoor B4 mobile-static 40 m (28 Sep)"),
+}
+for _k, (_rid, _nm) in _HO_RUNS.items():
+    DATASETS[f"HO_{_k}"] = {
+        "alice_rssi": f"{A_HO}/HO_{_k}/Alice/{_rid}_alice_sender.csv",
+        "bob_rssi":   f"{B_HO}/HO_{_k}/Bob/{_rid}_bob_receiver.csv",
+        "name": _nm,
+    }
+for _k, (_rid, _nm) in _HO_RUNS.items():
+    DATASETS[f"HO_EVE_{_k}"] = {
+        "alice_rssi": f"{A_HO}/HO_{_k}/Eve/{_rid}_eve_alice.csv",
+        "bob_rssi":   f"{B_HO}/HO_{_k}/Eve/{_rid}_eve_bob.csv",
+        "name": _nm + " — Eve",
+        "is_eve": True,
+    }
+
 # Quantiser profile per scenario. The outdoor keys keep their historical
 # AULIA/MITA split; the indoor campaigns are listed explicitly so each one can
 # be retuned on its own without touching the others.
@@ -373,6 +426,13 @@
     "IN_EVE_KORIDOR": "mita",
     "IN_EVE_NLOS1": "mita",
     "IN_EVE_NLOS2": "mita",
+    # Hold-out: CONFIG_FROZEN.md §1 — Scenario A aulia (T_max 500), B dan indoor mita (T_max 100)
+    "HO_LAB1": "mita", "HO_KORIDOR": "mita", "HO_NLOS1": "mita",
+    "HO_A1": "aulia", "HO_A2": "aulia", "HO_A3": "aulia",
+    "HO_B1": "mita", "HO_B2": "mita", "HO_B3": "mita", "HO_B4": "mita",
+    "HO_EVE_LAB1": "mita", "HO_EVE_KORIDOR": "mita", "HO_EVE_NLOS1": "mita",
+    "HO_EVE_A1": "aulia", "HO_EVE_A2": "aulia", "HO_EVE_A3": "aulia",
+    "HO_EVE_B1": "mita", "HO_EVE_B2": "mita", "HO_EVE_B3": "mita", "HO_EVE_B4": "mita",
 }
 
 # ============================================================================
```

## Catatan verifikasi hcap_bob.py (2026-09-29, sesudah run hold-out, oleh sesi utama)

`hcap_bob.py` di mesin Bob BUKAN berkas statis: `deploy_run_bob_hcap()` di `run_pipeline_mr.py` menulis ulang berkas
itu setiap run dari templat f-string; yang berbeda antarrun hanya INPUT_FILE, OUTPUT_DIR, _src_filter. Hash b1733b20…
yang dicatat di atas adalah bangkitan untuk input AULIA_S1, bukan kode beku tersendiri. Diverifikasi ulang secara
independen dengan `hasil/holdout_20260929/regen_hcap_bob.py`: orkestrator beku (46b2444b…, cadangan
`arsip/kode_lama/pre_holdout_20260929/`) → AULIA_S1 = b1733b20…, IN_EVE_NLOS2 = 1eaeb7de…; orkestrator final
(c0b6c21f…) → HO_EVE_NLOS1 = fa1961ec… (= isi di Bob sesudah run). Objek beku yang sebenarnya adalah templat di
orkestrator. ETRCP_LE_Bob.py dan MR_ETRCP_SC_Bob.py tidak berubah (964aff73…, c6cc6da1…).
