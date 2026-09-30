#!/usr/bin/env bash
# R1-3 / R2-2: cetak ulang baris sumber setiap konfigurasi yang pernah dicoba pada data kampanye pertama.
# Tabel di revisi/DRAF_ANALISIS_TAMBAHAN.md §1 disusun dari keluaran ini; tidak ada angka ditulis tangan.
# Pakai: bash hasil/analisis_r2/t1_inventaris.sh > hasil/analisis_r2/t1_keluaran.txt
cd "$(python3 "$(dirname "$0")/../analysis_root.py")" || exit 1   # project-shaped root, see code/analysis/analysis_root.py
echo "### (1) Sebelas entri P236 = baris agregat hasil/jalurC/kurva_tangga_varian.csv (analisis/fig_kurva_tangga_varian.py)"
tail -n 11 hasil/jalurC/kurva_tangga_varian.csv
echo; echo "### (2) E36 bagian 2, delapan varian replika (hasil/e36/keluaran_varian.txt; baris sah = dua pertama, Eve = dua berikut)"
grep -E "^== " hasil/e36/keluaran_varian.txt | grep -v " all "
echo; echo "### (3) Table 7 atas, empat kondisi (hasil/e40/empat_kondisi.txt)"
grep -E "outdoor|indoor" hasil/e40/empat_kondisi.txt
echo; echo "### (4) E36 bagian 1b, fitur mean tanpa pengali, bin 32/64/128/256, sah (hasil/e36/bin_besar.txt) dan Eve (bin_besar_eve.txt)"
grep -E "^===|  (outdoor|indoor) " hasil/e36/bin_besar.txt
grep -E "^===|  (outdoor|indoor) " hasil/e36/bin_besar_eve.txt
echo; echo "### (5) E37, perbaikan bin 32 outdoor (hasil/e37/keluaran.txt)"
cut -c1-150 hasil/e37/keluaran.txt
echo; echo "### (6) Bagian 4, mean/bin-32 hidup dua node (hasil/bagian4/*.txt)"
tail -n 1 hasil/bagian4/ukur_sah_outdoor.txt; tail -n 1 hasil/bagian4/ukur_sah_indoor.txt
tail -n 1 hasil/bagian4/penyerang_outdoor.txt; tail -n 1 hasil/bagian4/penyerang_indoor.txt
echo; echo "### (7) E36 bagian 1, penyaringan jarak saja tanpa dekapsulasi (hasil/e36/fitur_alternatif.txt, baris mentah)"
grep -E "mentah" hasil/e36/fitur_alternatif.txt
echo; echo "### (8) asal angka 16/32 di skrip penyaring (analisis/e36_fitur_alternatif.py)"
grep -n -E "16|32" analisis/e36_fitur_alternatif.py | head -4
