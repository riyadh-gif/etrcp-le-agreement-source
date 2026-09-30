#!/bin/bash
# Gerbang ablasi: pipeline TANPA modifikasi, 11 sesi sah, berurutan.
cd <ALICE_BASE>
L=hasil/ablasi_dither_layer1/gate_logs
for S in AULIA_S1 AULIA_S2 AULIA_S3 MITA_S1 MITA_S2 MITA_S3 MITA_S4 IN_LAB1 IN_KORIDOR IN_NLOS1 IN_NLOS2; do
  echo "=== $S start $(date +%H:%M:%S) ===" >> $L/progress.txt
  timeout 1500 python3 run_pipeline_mr.py $S > $L/$S.log 2>&1
  rc=$?
  M=$(python3 -c "import csv;print(sum(1 for r in csv.DictReader(open('hasil/harvest/$S/bob_decapsulation_results.csv')) if r['status']=='SUCCESS'))" 2>/dev/null)
  R=$(python3 -c "import csv;print(sum(1 for _ in csv.DictReader(open('hasil/harvest/$S/bob_decapsulation_results.csv'))))" 2>/dev/null)
  echo "$S rc=$rc M=$M R=$R end $(date +%H:%M:%S)" >> $L/progress.txt
done
echo "GATE_DONE $(date +%H:%M:%S)" >> $L/progress.txt
