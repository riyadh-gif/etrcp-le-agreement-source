# Reproducing the pipeline runs

This re-runs the key-agreement pipeline on the recorded RSSI traces in `data/` and checks the
per-round records against the archived runs in `results/`. No radio hardware is needed: the
traces were captured once, and every run reads them from CSV.

## What you need

- Two Linux machines that can reach each other over SSH. "Alice" runs the orchestrator;
  "Bob" runs Bob's half of the protocol, so the two halves really do execute on separate
  hosts and exchange only the public transcript, as in the paper. (Bob can be the same
  machine reached through `localhost`, but the reported runs used two machines.)
- On both: Python 3.12 and gcc. The check in `docs/CHANGES_FROM_FROZEN.md` (section 4) ran
  on CPython 3.12.3, gcc 13.3.0 and Ubuntu 24.04 on both machines.
- Python packages, exact versions in `requirements.txt`:
  - Alice: `pip install -r requirements.txt` (numpy, scipy, ascon, paramiko)
  - Bob: `pip install numpy==2.4.2 scipy==1.17.1 ascon==0.0.9`
- About 200 MB of disk on each machine.

## 1. Put the repository on both machines

```bash
git clone <this repository> etrcp-le        # on Alice
git clone <this repository> etrcp-le        # on Bob
```

Bob needs `code/pipeline/` and `data/`; `results/` is only used on Alice for comparison.
If `scripts/join_parts.sh` reports split files, run it on both machines first.

## 2. Configure Alice

```bash
cd etrcp-le
cp config.example.env config.env
```

Set `BOB_HOST`, `BOB_USER` and `BOB_BASE` (the absolute path of the clone on Bob). Use an SSH
key (`ssh-copy-id`, then `BOB_KEY_FILE=...`). If you must use a password, export `BOB_PASS` in
the shell; do not write it into `config.env`. `config.env` is git-ignored.

By default everything a run writes goes to `work/alice/` on Alice and `work/bob/` on Bob
(outputs, per-scenario harvests, session state, scratch files). Delete both `work/`
directories to start from a clean state.

## 3. Run one scenario

```bash
cd code/pipeline
ETRCP_MODE=orig python3 run_pipeline_mr.py AULIA_S1
```

`ETRCP_MODE=orig` is the Section 6 configuration, `ETRCP_MODE=mean32x` the Section 7.7
configuration. The run prints KDR, pre-PA bit count, KGR, correlation, NIST SP 800-22 results
for both sides, and writes all per-round artefacts of the scenario to
`work/alice/harvest/AULIA_S1/`. A `[σ_ss WARN] mismatch` line on every run is expected and
informational (the two sides derive that seed from their own unreconciled measurements).

Scenario keys: `AULIA_S1..S3`, `MITA_S1..S4`, `IN_LAB1`, `IN_KORIDOR`, `IN_NLOS1`, `IN_NLOS2`
(main campaign), `HO_A1..A3`, `HO_B1..B4`, `HO_LAB1`, `HO_KORIDOR`, `HO_NLOS1` (hold-out), each
with an Eve counterpart (`AULIA_EVE_S1`, `IN_EVE_LAB1`, `HO_EVE_A1`, ...). In an Eve run both
roles use traces recorded by the eavesdropper's receiver.

`run_pipeline_mr.py ALL` runs every registered key in one process. The reported runs did not
use it; use the sweep below.

## 4. Re-run everything and compare round by round

Start from empty `work/` directories on both machines, then on Alice:

```bash
R=/some/output/dir
for M in orig mean32x; do code/reproduce/run_sweep.sh $M $R/main MAIN; done
for M in orig mean32x; do code/reproduce/run_sweep.sh $M $R/holdout HOLDOUT; done
```

This is the order of the reported runs: each scenario in its own process, sequentially, the
whole `orig` sweep before the `mean32x` sweep, starting from empty session state. The order
matters for the transcript-MAC key chain in `work/*/session_state/`: a session's second run
authenticates with the key agreed in its first.

Compare Bob's per-round decapsulation records with the archived ones:

```bash
C=code/reproduce/compare_rounds.py
python3 $C results/harvest_pra_ablasi_20260828      $R/main/orig/harvest
python3 $C results/bagian4/harvest_mean32x          $R/main/mean32x/harvest
python3 $C results/holdout_20260929/orig/harvest    $R/holdout/orig/harvest
python3 $C results/holdout_20260929/mean32x/harvest $R/holdout/mean32x/harvest
```

Compared columns: `block_idx, block_range, accumulated_bins, hash_match, status, corrected,
recovery_attempts, reason, ro_digest_hex`. The PIN and payload columns are not compared:
each round encapsulates a fresh PIN drawn from the operating system's CSPRNG
(`secrets.randbits`), so they differ on every run by design. The compared columns were
identical across every archived re-run despite the fresh PINs. The final key and KGR also differ between runs (the key follows the PIN; KGR
includes wall-clock execution time).

## 5. What the archived runs are

| Archive | Code | Mode |
|---|---|---|
| `results/harvest_pra_ablasi_20260828/` | 28 Aug 2026 | `orig` (Section 6) |
| `results/bagian4/harvest_mean32x/` | 28 Aug 2026 | `mean32x` (Section 7.7) |
| `results/rerun_r2_6_20260929/` | frozen code, 29 Sep 2026 | both; re-run of the eleven main sessions |
| `results/holdout_20260929/` | frozen code, 29 Sep 2026 | both; the ten hold-out sessions |

`docs/CHANGES_FROM_FROZEN.md` lists every difference between this repository's code and the
frozen code, and records the result of running this procedure before release.

## 6. Analysis scripts and baseline replicas

These need only Alice's machine. Run them from the repository root, e.g.
`python3 code/analysis/compute_yield.py`; `docs/TABLES.md` lists which script produces which
number. On first use `code/analysis/analysis_root.py` builds `work/analysis_root/`, the
directory layout the scripts were written for, from `data/` and a copy of `results/`, so
outputs land there and never overwrite `results/`. Compare with
`diff -r results work/analysis_root/hasil`. The baseline replicas in `code/baselines/` read
their inputs through `code/baselines/baselines_paths.py` and write next to themselves.
Which scripts were re-run before release, and which need inputs not in this repository, is
recorded in `docs/CHANGES_FROM_FROZEN.md`, sections 5 and 6.
