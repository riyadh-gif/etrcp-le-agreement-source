"""Input locations for the baseline replicas (Section 7.9, No1-No4).

The replicas were written in the authors' tree, next to the four baseline implementations
(PTM/No1 ... PTM/No4) and the IJIES project. Here every location they read comes from this
module. Outputs are written next to each script, as in results/baseline_r2/, so a re-run can
be compared file by file with results/baseline_r2/.

    IJIES           project-shaped root from code/analysis/analysis_root.py
                    (IJIES/files = data/main, IJIES/hasil = copy of results/)
    HCAP_FILTERED   the H-CAP-filtered traces every baseline was run on (<S>_full_{alice,bob}.csv,
                    <S>_{alice,bob}.csv). The four baseline directories held byte-identical
                    copies. Env ETRCP_HCAP_FILTERED; default <repo>/data/baselines/hcap_filtered.
    NO1_ORIG        the four No1 modules the No1 replica imports unchanged (No1/orig/)
    LOGDIR          logs of the live baseline runs (IJIES/hasil/logs/baseline_paramiko)
    NO3_OUTPUT      output directory of one live No3 run, used only by keycome_no3.py's
                    cross-check of IN_NLOS2; not shipped. Env ETRCP_NO3_OUTPUT.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "code", "analysis"))
import analysis_root  # noqa: E402

IJIES = analysis_root.ROOT
HCAP_FILTERED = (os.environ.get("ETRCP_HCAP_FILTERED")
                 or os.path.join(REPO, "data", "baselines", "hcap_filtered"))
NO1_ORIG = os.path.join(HERE, "No1", "orig")
LOGDIR = os.path.join(IJIES, "hasil", "logs", "baseline_paramiko")
NO3_OUTPUT = os.environ.get("ETRCP_NO3_OUTPUT", "")
