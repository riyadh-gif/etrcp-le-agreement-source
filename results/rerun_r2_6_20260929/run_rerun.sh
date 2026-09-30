#!/bin/bash
# R2-6: sebelas sesi lama dijalankan ulang dengan kode beku (CODE_FROZEN.md, sesudah R43).
# Sekuensial, run_pipeline_mr.py tak diubah. Dua mode: orig (§6) lalu mean32x (§7.7).
cd <ALICE_BASE>
R=hasil/rerun_r2_6_20260929
cnt() { python3 -c "
import csv; r=list(csv.DictReader(open('hasil/harvest/$1/bob_decapsulation_results.csv')))
print(sum(1 for x in r if x['reason']=='HASH_VERIFIED' or x['reason'].startswith('CORRECTED')), len(r), sum(1 for x in r if x['reason']=='BLOCK_UNAVAILABLE'))" 2>&1 | tail -1; }
SC="AULIA_S1 AULIA_S2 AULIA_S3 MITA_S1 MITA_S2 MITA_S3 MITA_S4 AULIA_EVE_S1 AULIA_EVE_S2 AULIA_EVE_S3 MITA_EVE_S1 MITA_EVE_S2 MITA_EVE_S3 MITA_EVE_S4 IN_LAB1 IN_KORIDOR IN_NLOS1 IN_NLOS2 IN_EVE_LAB1 IN_EVE_KORIDOR IN_EVE_NLOS1 IN_EVE_NLOS2"
sha256sum ETRCP_LE_Alice.py MR_ETRCP_SC_Alice.py hcap_alice.py run_pipeline_mr.py > $R/hash_saat_run.txt
echo "START $(date -u +%FT%TZ)" >> $R/progress.txt
for MODE in orig mean32x; do
  for S in $SC; do
    t0=$(date +%s); ETRCP_MODE=$MODE timeout 900 python3 run_pipeline_mr.py $S > $R/$MODE/$S.log 2>&1; rc=$?
    echo "$MODE $S rc=$rc M/R/unavail=$(cnt $S) wall=$(( $(date +%s)-t0 ))s" >> $R/progress.txt
    cp -r hasil/harvest/$S $R/$MODE/harvest_$S
  done
done
echo "DONE $(date -u +%FT%TZ)" >> $R/progress.txt
