#!/usr/bin/env bash
# Pre-publication scan for this repository.
#
# Usage:  scripts/security_scan.sh [ROOT]        (ROOT defaults to the repository root)
# Exit:   0 = no findings, 1 = findings (each printed as CATEGORY path:line), 2 = usage error.
#
# Which files are scanned: inside a git work tree, exactly what git would publish
# (tracked files plus untracked files that .gitignore does not exclude). Outside git,
# every file except .git/, _repro/, config.env and data/.READY, which .gitignore keeps
# local. Archives (.tgz, .tar.gz, .tar, .zip) are unpacked to a temporary directory and
# their members are scanned too.
#
# The two allowlists below are deliberate and are the only exceptions.
set -uo pipefail

ROOT="$(cd "${1:-"$(dirname "$0")/.."}" 2>/dev/null && pwd)" || { echo "usage: $0 [ROOT]" >&2; exit 2; }
SELF="scripts/security_scan.sh"
MAX_BYTES=$((100 * 1024 * 1024))

# Corresponding-author address printed in the manuscript.
ALLOW_EMAIL_RE='^(mieke@pens\.ac\.id)$'
# Node addresses of the isolated outdoor measurement link. They are data columns
# (ip.src / ip.dst / Source / Destination) of the outdoor CSVs, and the pipeline filters
# on them, so they are allowed everywhere. Any other 192.168.x.y is a finding.
ALLOW_IP_RE='^192\.168\.1\.(2|3)$'

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
FIND="$TMP/findings"; : > "$FIND"
cd "$ROOT" || exit 2

add() { printf '%-9s %s\n' "$1" "$2" >> "$FIND"; }   # category, location+detail

# ---- 1. file list --------------------------------------------------------------------
if git rev-parse --is-inside-work-tree >/dev/null 2>&1 \
   && [ "$(git rev-parse --show-toplevel)" = "$ROOT" ]; then
  MODE="git (tracked + untracked-not-ignored)"
  git ls-files -z -c -o --exclude-standard > "$TMP/files0"
else
  MODE="tree (no git repository; .git/, _repro/, config.env, data/.READY skipped)"
  find . \( -path ./.git -o -path ./_repro \) -prune -o -type f \
       ! -name config.env ! -path ./data/.READY -print0 | sed -z 's#^\./##' > "$TMP/files0"
fi
NFILES=$(tr -cd '\0' < "$TMP/files0" | wc -c)

# ---- 2. name and size checks ---------------------------------------------------------
while IFS= read -r -d '' f; do
  b="${f##*/}"
  case "$b" in CLAUDE*.md) add NAME "$f: assistant instruction file" ;; esac
  case "/$f" in
    */.omc/*)        add NAME "$f: .omc tool state" ;;
    */.claude/*)     add NAME "$f: .claude tool state" ;;
    */__pycache__/*) add NAME "$f: __pycache__" ;;
  esac
  case "$b" in
    *.pyc)            add NAME "$f: compiled Python" ;;
    *.pdf|*.PDF)      add NAME "$f: PDF (check copyright before release)" ;;
    *.pcapng|*.pcap)  add NAME "$f: raw packet capture (not released)" ;;
  esac
  if [ -f "$f" ]; then
    s=$(stat -c %s -- "$f" 2>/dev/null || echo 0)
    [ "$s" -gt "$MAX_BYTES" ] && add SIZE "$f: $s bytes > 100 MB"
  fi
done < "$TMP/files0"

# ---- 3. content checks ---------------------------------------------------------------
# scan_content LISTFILE0 BASEDIR PREFIX : grep every file in LISTFILE0 (NUL-separated,
# relative to BASEDIR) and report locations as PREFIX<path>:<line>.
scan_content() {
  local list="$1" base="$2" prefix="$3"
  g() { ( cd "$base" && xargs -0 -r grep -nIH "$@" -- < "$list" 2>/dev/null ); }

  # Secrets: the matched text is not printed.
  local re
  for re in \
    '(^|[^A-Za-z])([A-Za-z0-9_]*_)?(pass(word|wd)?|pwd)[A-Za-z0-9_]*["'"'"']?[[:space:]]*[:=][[:space:]]*["'"'"'][^"'"'"'[:space:]$]+["'"'"']' \
    '^[[:space:]]*(export[[:space:]]+)?([A-Za-z0-9_]*_)?(pass|password|passwd|pwd)[A-Za-z0-9_]*=[^[:space:]"'"'"'$()]+[[:space:]]*(#.*)?$' ; do
    g -iE "$re" | cut -d: -f1,2 | while read -r loc; do add PASSWORD "$prefix$loc: literal password value"; done
  done
  g -iE 'sshpass' | cut -d: -f1,2 | while read -r loc; do add PASSWORD "$prefix$loc: sshpass"; done
  g -E '(^|[^A-Za-z0-9])(gh[opusr]_[A-Za-z0-9]{4,}|github_pat_[A-Za-z0-9_]{4,}|s2k-[A-Za-z0-9]|sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]{10,})' \
    | cut -d: -f1,2 | while read -r loc; do add TOKEN "$prefix$loc: token-like string"; done
  g -E 'BEGIN [A-Z ]*PRIVATE KEY' | cut -d: -f1,2 | while read -r loc; do add KEY "$prefix$loc: private key block"; done

  # Internal references: the matched token is printed.
  g -oE '/home/(alice|bob)[^[:space:]"'"'"',;)]*' | while IFS= read -r m; do
    add PATH "$prefix${m%%:/home/*}: /home/${m#*:/home/}"; done
  g -oE '192\.168\.[0-9x.]*' | while IFS= read -r m; do
    ip="${m##*:}"; [[ "$ip" =~ $ALLOW_IP_RE ]] && continue
    add IP "$prefix${m%:*}: $ip"
  done
  g -oE '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' | while IFS= read -r m; do
    em="${m##*:}"; [[ "$em" =~ $ALLOW_EMAIL_RE ]] && continue
    add EMAIL "$prefix${m%:*}: $em"
  done
}

grep -zv -x -F "$SELF" "$TMP/files0" > "$TMP/content0"
scan_content "$TMP/content0" "$ROOT" ""

# ---- 4. archives ---------------------------------------------------------------------
n=0
while IFS= read -r -d '' f; do
  n=$((n + 1)); d="$TMP/arch$n"; mkdir -p "$d"
  case "$f" in
    *.zip)              unzip -qq -o "$f" -d "$d" 2>/dev/null ;;
    *.tgz|*.tar.gz)     tar -xzf "$f" -C "$d" 2>/dev/null ;;
    *.tar)              tar -xf  "$f" -C "$d" 2>/dev/null ;;
  esac || { add ARCHIVE "$f: could not be unpacked, contents not verified"; continue; }
  ( cd "$d" && find . -type f -print0 | sed -z 's#^\./##' ) > "$d.list0"
  while IFS= read -r -d '' m; do
    case "${m##*/}" in CLAUDE*.md|*.pcapng|*.pcap|*.pdf|*.pyc) add NAME "$f!$m: disallowed file inside archive" ;; esac
  done < "$d.list0"
  scan_content "$d.list0" "$d" "$f!"
done < <(grep -zE '\.(zip|tgz|tar\.gz|tar)$' "$TMP/files0")

# ---- 5. report -----------------------------------------------------------------------
echo "security_scan: root=$ROOT"
echo "security_scan: mode=$MODE, files=$NFILES, archives=$n"
if [ ! -s "$FIND" ]; then
  echo "security_scan: PASS, 0 findings"
  exit 0
fi
sort -u "$FIND" -o "$FIND"
cat "$FIND"
echo
echo "security_scan: FAIL, $(wc -l < "$FIND") findings"
awk '{c[$1]++} END {for (k in c) printf "  %-9s %d\n", k, c[k]}' "$FIND" | sort
exit 1
