"""Project-shaped working directory for the analysis scripts.

The analysis scripts were written inside the authors' project directory, where the RSSI traces
lived in files/ and data_holdout/, results in hasil/, the pipeline modules at the top level and
the scripts themselves in analisis/. Rather than rewrite every path in every script, each
script takes ROOT from here, and ROOT is a directory with that layout built from this repository.
Importing this module also puts code/pipeline on sys.path, so `import ETRCP_LE_Alice` and
`import run_pipeline_mr` load the repository's pipeline code.

    ROOT/files                   -> data/main                (symlink, read only)
    ROOT/data_holdout            -> data/holdout             (symlink, read only)
    ROOT/revisi/skenariorevisi   -> data/holdout/raw         (symlink, read only)
    ROOT/analisis                -> code/analysis            (symlink)
    ROOT/dokumen/temuan          -> results/r33              (symlink; R33_hasil.md)
    ROOT/session_state           -> $ETRCP_SESSION_STATE     (only if set; e36 "seeded from k_{i-1}")
    ROOT/hasil/                  a COPY of results/, so a re-run never overwrites the published
                                 outputs; compare with `diff -r results work/analysis_root/hasil`
    ROOT/hasil/harvest           a copy of the per-round archive the scripts call "the harvest"

"The harvest" (hasil/harvest/) was the live output directory of the pipeline in the project.
The archive the reported numbers were computed from is results/harvest_pra_ablasi_20260828/
(the original-configuration sweep of 28 Aug 2026, re-verified round by round in 2026-09).
Set ETRCP_HARVEST to use another one, e.g. a harvest from your own run of code/pipeline.

Environment:
    ETRCP_ANALYSIS_ROOT   where to build ROOT            (default <repo>/work/analysis_root)
    ETRCP_HARVEST         source of ROOT/hasil/harvest   (default results/harvest_pra_ablasi_20260828)
"""
import os
import shutil
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = os.path.abspath(os.environ.get("ETRCP_ANALYSIS_ROOT")
                       or os.path.join(REPO, "work", "analysis_root"))
HARVEST_SRC = os.path.abspath(os.environ.get("ETRCP_HARVEST")
                              or os.path.join(REPO, "results", "harvest_pra_ablasi_20260828"))
sys.path.append(os.path.join(REPO, "code", "pipeline"))


def _link(target, name):
    path = os.path.join(ROOT, name)
    if os.path.islink(path) or not os.path.exists(target):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    os.symlink(target, path)


def build():
    _link(os.path.join(REPO, "data", "main"), "files")
    _link(os.path.join(REPO, "data", "holdout"), "data_holdout")
    _link(os.path.join(REPO, "data", "holdout", "raw"), os.path.join("revisi", "skenariorevisi"))
    _link(os.path.join(REPO, "code", "analysis"), "analisis")
    _link(os.path.join(REPO, "results", "r33"), os.path.join("dokumen", "temuan"))   # R33_hasil.md
    _link(os.environ.get("ETRCP_SESSION_STATE", ""), "session_state")                # e36 only, see below
    hasil = os.path.join(ROOT, "hasil")
    if not os.path.isdir(hasil):
        shutil.copytree(os.path.join(REPO, "results"), hasil, symlinks=True)
    marker = os.path.join(hasil, "harvest", ".source")
    if not os.path.isdir(os.path.join(hasil, "harvest")):
        shutil.copytree(HARVEST_SRC, os.path.join(hasil, "harvest"))
        with open(marker, "w") as f:
            f.write(HARVEST_SRC + "\n")
    else:
        with open(marker) as f:
            if f.read().strip() != HARVEST_SRC:
                raise SystemExit(f"{hasil}/harvest was built from another source ({marker}); "
                                 f"remove it or set ETRCP_HARVEST to match.")


build()

if __name__ == "__main__":
    print(ROOT)
