#!/bin/bash
# Run the pipeline sequentially, one scenario per process, the way the reported runs were made.
#
#   run_sweep.sh MODE OUT_DIR SCENARIO... | MAIN | HOLDOUT
#
# MODE      orig (Section 6) or mean32x (Section 7.7); passed as ETRCP_MODE.
# OUT_DIR   receives <MODE>/<SCENARIO>.log, <MODE>/harvest/<SCENARIO>/ and progress.txt.
# MAIN      the 22 keys of the main campaign (11 sessions + their Eve runs), in the order used.
# HOLDOUT   the 20 keys of the hold-out campaign (10 sessions + their Eve runs), in the order used.
#
# The harvest is read from $ALICE_WORK/harvest (default <repo>/work/alice/harvest). If you set
# ALICE_WORK in config.env, export it in the shell as well.
set -u
MODE=$1; OUT=$2; shift 2
MAIN="AULIA_S1 AULIA_S2 AULIA_S3 MITA_S1 MITA_S2 MITA_S3 MITA_S4 AULIA_EVE_S1 AULIA_EVE_S2 AULIA_EVE_S3 MITA_EVE_S1 MITA_EVE_S2 MITA_EVE_S3 MITA_EVE_S4 IN_LAB1 IN_KORIDOR IN_NLOS1 IN_NLOS2 IN_EVE_LAB1 IN_EVE_KORIDOR IN_EVE_NLOS1 IN_EVE_NLOS2"
HOLDOUT="HO_A1 HO_A2 HO_A3 HO_B1 HO_B2 HO_B3 HO_B4 HO_EVE_A1 HO_EVE_A2 HO_EVE_A3 HO_EVE_B1 HO_EVE_B2 HO_EVE_B3 HO_EVE_B4 HO_LAB1 HO_KORIDOR HO_NLOS1 HO_EVE_LAB1 HO_EVE_KORIDOR HO_EVE_NLOS1"
case "${1:-}" in MAIN) set -- $MAIN ;; HOLDOUT) set -- $HOLDOUT ;; esac
PIPE=$(cd "$(dirname "$0")/../pipeline" && pwd)
WORK=${ALICE_WORK:-$(cd "$PIPE/../.." && pwd)/work/alice}
mkdir -p "$OUT/$MODE/harvest"
for S in "$@"; do
  t0=$(date +%s)
  ETRCP_MODE=$MODE timeout 900 python3 "$PIPE/run_pipeline_mr.py" "$S" > "$OUT/$MODE/$S.log" 2>&1; rc=$?
  echo "$MODE $S rc=$rc wall=$(( $(date +%s) - t0 ))s" | tee -a "$OUT/progress.txt"
  rm -rf "$OUT/$MODE/harvest/$S"; cp -r "$WORK/harvest/$S" "$OUT/$MODE/harvest/$S"
done
