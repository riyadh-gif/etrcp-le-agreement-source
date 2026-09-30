#!/bin/bash
cd <ALICE_BASE>
G=hasil/bagian4/gate
cnt() { python3 -c "
import csv; r=list(csv.DictReader(open('hasil/harvest/$1/bob_decapsulation_results.csv')))
print(sum(1 for x in r if x['reason']=='HASH_VERIFIED' or x['reason'].startswith('CORRECTED')), len(r), sum(1 for x in r if x['reason']=='BLOCK_UNAVAILABLE'))" 2>&1 | tail -1; }
echo "=== GATE0 orig AULIA_S1 $(date +%H:%M:%S)" >> $G/progress.txt
t0=$(date +%s); ETRCP_MODE=orig timeout 900 python3 run_pipeline_mr.py AULIA_S1 > $G/orig_AULIA_S1.log 2>&1; rc=$?
echo "orig AULIA_S1 rc=$rc M/R/unavail=$(cnt AULIA_S1) wall=$(( $(date +%s)-t0 ))s" >> $G/progress.txt
for S in AULIA_S1 AULIA_S2 AULIA_S3 MITA_S1 MITA_S2 MITA_S3 MITA_S4; do
  t0=$(date +%s); ETRCP_MODE=mean32x timeout 900 python3 run_pipeline_mr.py $S > $G/mean32x_$S.log 2>&1; rc=$?
  echo "mean32x $S rc=$rc M/R/unavail=$(cnt $S) wall=$(( $(date +%s)-t0 ))s" >> $G/progress.txt
  cp -r hasil/harvest/$S hasil/bagian4/harvest_mean32x/${S}_$(date +%H%M%S)
done
echo "GATE_DONE $(date +%H:%M:%S)" >> $G/progress.txt
