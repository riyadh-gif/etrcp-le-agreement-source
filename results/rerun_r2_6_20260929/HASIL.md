# R2-6: sebelas sesi lama dijalankan ulang dengan kode beku (sesudah R43)

Dijalankan 2026-09-29 06:39–06:49 UTC, `run_rerun.sh`, sekuensial, `run_pipeline_mr.py` tak diubah.
Hash kode saat run (`hash_saat_run.txt`) = hash di `revisi/skenariorevisi/CODE_FROZEN.md`.
Cadangan sebelum run: `pra/` (hasil/harvest dan session_state).

## Reproduksi per ronde
Kolom dibandingkan: block_idx, block_range, accumulated_bins, hash_match, status, corrected,
recovery_attempts, reason, ro_digest_hex (PIN dan payload berbeda per run karena PIN dari CSPRNG).

| Mode | Pembanding | Skenario identik | Ronde dicek |
|---|---|---|---|
| orig (§6) | hasil/harvest_pra_ablasi_20260828 | 22 / 22 | 1140 |
| mean32x (§7.7) | hasil/bagian4/harvest_mean32x (28 Agu) | 22 / 22 | 166 |

Angka naskah terreproduksi: Bob 24/94 outdoor, 112/420 indoor (orig); 7 dari 14 terekonstruksi
outdoor, 1/63 indoor (mean32x). 44 run, rc=0 semua.

## Rantai MAC berindeks (R43), ujung ke ujung
- orig: sebelas sesi sah menyimpan k_i di chain index 1.
- mean32x (sesi berikutnya dari deployment yang sama): sesi yang menghasilkan kunci lanjut ke chain index 2
  (contoh AULIA_S2, IN_NLOS2, KDR 0%, MATCH). Sesi tanpa ronde pulih (IN_LAB1, IN_KORIDOR, IN_NLOS1)
  tidak menyimpan kunci dan tetap di index 1: tidak ada desinkronisasi.
- Nol baris gagal/mismatch MAC di 44 log.
- Skenario *_EVE_* bukan deployment (kedua sisi trace Eve), chain index 0, tidak dirantai.
