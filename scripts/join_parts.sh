#!/usr/bin/env bash
# Reassemble files split with `split -b 95M <file> <file>.part_` and verify them.
# GitHub rejects files over 100 MB, so any file larger than 95 MB is stored as
# <file>.part_aa, <file>.part_ab, ... ; MANIFEST.sha256 holds the hash of the whole file.
# In the current release no file exceeds 95 MB, so this script finds nothing to join.
set -euo pipefail
cd "$(dirname "$0")/.."

found=0
while IFS= read -r -d '' first; do
    whole="${first%.part_aa}"
    cat "$whole".part_?? > "$whole"
    echo "joined: $whole"
    found=1
done < <(find data results -type f -name '*.part_aa' -print0)

[ "$found" -eq 0 ] && echo "no split files found"
sha256sum -c --quiet MANIFEST.sha256 && echo "MANIFEST.sha256: all files OK"
