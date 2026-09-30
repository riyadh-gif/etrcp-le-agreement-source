#!/bin/bash
cd <ALICE_BASE>
F=hasil/bagian4/full
cnt() { python3 -c "
import csv; r=list(csv.DictReader(open('hasil/harvest/$1/bob_decapsulation_results.csv')))
print(sum(1 for x in r if x['reason']=='HASH_VERIFIED' or x['reason'].startswith('CORRECTED')), len(r), sum(1 for x in r if x['reason']=='BLOCK_UNAVAILABLE'))" 2>&1 | tail -1; }
for S in AULIA_EVE_S1 AULIA_EVE_S2 AULIA_EVE_S3 MITA_EVE_S1 MITA_EVE_S2 MITA_EVE_S3 MITA_EVE_S4 IN_LAB1 IN_KORIDOR IN_NLOS1 IN_NLOS2 IN_EVE_LAB1 IN_EVE_KORIDOR IN_EVE_NLOS1 IN_EVE_NLOS2; do
  t0=$(date +%s); ETRCP_MODE=mean32x timeout 1500 python3 run_pipeline_mr.py $S > $F/mean32x_$S.log 2>&1; rc=$?
  echo "mean32x $S rc=$rc M/R/unavail=$(cnt $S) wall=$(( $(date +%s)-t0 ))s" >> $F/progress.txt
  cp -r hasil/harvest/$S hasil/bagian4/harvest_mean32x/${S}_$(date +%H%M%S)
done
echo "FULL_DONE $(date +%H:%M:%S)" >> $F/progress.txt
