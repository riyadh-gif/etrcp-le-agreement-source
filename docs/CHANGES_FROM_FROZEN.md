# Changes from the frozen code

The code in `code/pipeline/` is the code that produced every number in the paper, frozen on
2026-09-29 before the hold-out analysis. The only edits are configuration: where files live,
which host Bob is, and how the orchestrator logs in. No constant, threshold, quantiser,
profile, seed, hash construction, round schedule or comparison was touched. This file lists
every changed line and gives three independent checks that the algorithm is unchanged.

## 1. Frozen files and their hashes

Before any edit, each copy was hashed and compared with the freeze record kept by the
authors (`CODE_FROZEN.md`, also shipped in `data/holdout/raw/`). All matched.

| Side | File | sha256 frozen (= copy before edit) | sha256 in this repository |
|---|---|---|---|
| Alice | `run_pipeline_mr.py` | `c0b6c21fcebe902c045359ec51b14cb5166e67ea580235ef95e4a408d0098b88` | `b2560ae7074f674b9360e97b7b47b2107bc5f50f6aa2e8a65b459fe2da442951` |
| Alice | `MR_ETRCP_SC_Alice.py` | `b4ec224ab20270da46bd247bc5eccf5fb89f905037ace8917d010556270bfab5` | `50f8cd194f23cffbc8bf44d9be3b7bb44e60e1150aa6469dd67942e7cc30e109` |
| Alice | `ETRCP_LE_Alice.py` | `d8661d4a5e36d6a61628fe020dcf8b97e1e2ad18ca992a779a57d3d7f0a0a2e0` | `719001e98f71b6e5342f9222546082020ebbc164edbfe4f9ff8c4240f8f49186` |
| Alice | `hcap_alice.py` | `1cd43a7d11c3bd3939a5e6534cc5be2877c05e7804026c2881a097717ff003bd` | `fdbaa9e7e50f9916a96143d3be5e0b244e1497626ef9186dd561682d2fd246ae` |
| Alice | `instrumentation.py` | `2b02d403f08ea9172fcf3a607c275cf1ff96532ca05308658edfaf461b7d1922` | unchanged |
| Both | `NIST-TestALICE128.c` | `2345268901ab3e5a4eb9839b1bbcb004080c57f5979a417b5e21d7aef1c2536e` | unchanged (Alice and Bob copies were identical) |
| Bob | `ETRCP_LE_Bob.py` | `964aff732bde3bdbd290c87a2d7470f893300ea85e8e7d89f46662e6ec327cc0` | `a2521fb5048c8e55765aee40e7707627a7dd3faabfd4e72ab987fbd85dd494ef` |
| Bob | `MR_ETRCP_SC_Bob.py` | `c6cc6da1a4e2b9cc8c13c013f86f6c10be7f7674bd162d84bf8a578839772d61` | `18f5f3a82a8e18a480b77a5821f700eccc076d35558de288f6726bfcedd644a0` |

`instrumentation.py` has no frozen hash of its own in the freeze record; the value above is
the file as it stood on Alice when the other hashes were verified. `hcap_bob.py` is not a
source file: the orchestrator writes it to Bob before every run from an f-string template in
`deploy_run_bob_hcap()`. The freeze record names that template as the frozen object
(sha256 of `ast.unparse` of the template = `61951622455194de96944a9fe29bac81b2adfbcef5a2c59c37af140a2018dfec`).
The template in this repository has the same hash.

## 2. What changed

**Removed from the code:** Bob's IP address, SSH user name and password, and absolute home
directory paths of both machines.

**Configuration now read from the environment or `<repo>/config.env`** (template:
`config.example.env`; the process environment wins over the file):

| Variable | Default | Replaces (frozen) |
|---|---|---|
| `BOB_HOST`, `BOB_USER` | none (required) | hard-coded IP and user name |
| `BOB_PASS` | none; optional | hard-coded password |
| `BOB_KEY_FILE` | none; optional | (new) SSH key, passed to paramiko as `key_filename`; with no password, paramiko may also use ssh-agent and `~/.ssh` keys |
| `BOB_BASE` | none (required) | Bob's project directory; now the root of Bob's copy of this repository |
| `ALICE_DATA_MAIN` / `BOB_DATA_MAIN` | `<repo>/data/main` | `<project>/files` |
| `ALICE_DATA_HOLDOUT` / `BOB_DATA_HOLDOUT` | `<repo>/data/holdout` | `<project>/data_holdout` |
| `ALICE_WORK` | `<repo>/work/alice` | `<project>/files/output` becomes `$ALICE_WORK/output`; `<project>/hasil/harvest` becomes `$ALICE_WORK/harvest`; `<code dir>/session_state` becomes `$ALICE_WORK/session_state`; `/tmp/*` scratch files become `$ALICE_WORK/tmp/*`; the NIST binary is built at `$ALICE_WORK/nist_test`; the run report (frozen: a file outside the project) is `$ALICE_WORK/hasil_eksekusi.md` |
| `BOB_WORK` | `$BOB_BASE/work/bob` | Bob's `files/output`, `session_state`, `hcap_bob.py`, `nist_test` and `/tmp` scratch files |

The data layout under `data/main/` and `data/holdout/` mirrors the frozen `files/` and
`data_holdout/` directories one to one, so every dataset path in `DATASETS` keeps its
relative form; only the prefix changed.

**Plumbing edits that follow from the above:**

1. `hcap_alice.py` input path. The frozen orchestrator rewrote the `INPUT_FILE = ...` line of
   `hcap_alice.py` in place before every run, always to `/tmp/hcap_alice_input.csv`. The
   repository version passes the same path through the environment variable
   `HCAP_INPUT_FILE`, which `hcap_alice.py` reads, so a source file no longer modifies itself
   (the frozen `hcap_alice.py` kept the same hash only because the rewrite was always to the
   same string).
2. Bob commands. Bob's scripts run from `$BOB_BASE/code/pipeline` with `BOB_WORK=...` prefixed
   to the remote command, the same way the frozen code already prefixed `ETRCP_MODE=...`.
   `ETRCP_LE_Bob.py` already read its base directory from an environment variable
   (`BOB_BASE`); it now reads `BOB_WORK`. `MR_ETRCP_SC_Bob.py` had it hard-coded; it now reads
   `BOB_WORK` too. Both fall back to `<repo>/work/bob` relative to their own location.
3. `setup_bob_environment()`. The frozen version silently restored missing Bob scripts from a
   private backup directory on Bob's machine. That directory does not exist outside the
   authors' machine, so a missing Bob script now stops the run with an error message. The
   restore of Bob's CSV traces from the raw zip archives is kept, pointed at
   `$BOB_DATA_MAIN`; it runs only when a CSV is missing, which never happens with this
   repository's data.
4. `$BOB_WORK/tmp` is created together with `$BOB_WORK/output` in `clean_output_dirs()`.
5. Printed and reported locations. The banner prints the work directories instead of the
   project paths, and the run report says "BOB_HOST" instead of the IP.
6. `MR_ETRCP_SC_Alice.py` standalone self-test (`__main__` only, not used by the pipeline):
   its input pointed to `files/output_hcap/`, a directory the authors deleted on 2026-08-22.
   It now reads the H-CAP output of the most recent pipeline run.
7. Three functions for a local Eve simulation (`run_local_hcap_for_eve`,
   `run_local_etrcp_for_eve`, `run_local_mr_for_eve`) are never called in the frozen code
   either. Their paths were updated the same way and they remain uncalled.

## 3. Why the algorithm is unchanged

1. **Per-function AST comparison** (frozen vs repository, top-level definitions compared with
   `ast.dump`):
   - `instrumentation.py`: all 5 definitions identical.
   - `ETRCP_LE_Alice.py`: all 13 functions identical; only module-level path constants differ.
   - `MR_ETRCP_SC_Alice.py`: all 27 definitions identical; only the path constants and the
     `__main__` self-test differ.
   - `hcap_alice.py`: all 3 definitions identical; only the path constants differ.
   - `MR_ETRCP_SC_Bob.py`: 31 of 32 definitions identical. `read_alice_chain_idx` differs only
     in building the path from `OUTPUT_DIR`, which now holds the same directory it spelled
     out before.
   - `ETRCP_LE_Bob.py`: 18 of 19 definitions identical. `main` differs only in the four
     path lines shown in the diff.
   - `run_pipeline_mr.py`: 30 definitions identical, among them every quantisation, KDR,
     KGR, NIST parsing, min-entropy, MAC and chain-state function. The 21 that differ are the
     SSH, file-transfer, runner, setup, harvest and report functions; the diff below shows
     that in each of them only path strings, the login call and item 3 above changed.
2. **Bob H-CAP template hash** equals the frozen value (section 1).
3. **Reproduction gate.** The repository version was run from a clean copy of this
   repository, with Bob pointed at a fresh directory on Bob's machine (not the one used for
   the paper), and every per-round record was compared with the archived runs. See
   section 4.

## 4. Reproduction gate

Run on 2026-09-30, 04:26–04:52 UTC, with `code/reproduce/run_sweep.sh` from a clean copy of
this repository (everything except the local `_repro/` directory). Bob's half ran from a new,
empty directory on Bob's machine holding only this repository's `code/` and `data/`; nothing
from the directory used for the paper was read or written. Order and starting state as in the
archived runs: empty session state, each scenario in its own process, `orig` sweep before
`mean32x` sweep. Before the run, all 42 trace files Bob reads were checked byte for byte
against the copies Bob used for the paper: identical.

Every run exited with status 0 (84 runs). Bob's per-round decapsulation records were compared
with `code/reproduce/compare_rounds.py` (columns `block_idx, block_range, accumulated_bins,
hash_match, status, corrected, recovery_attempts, reason, ro_digest_hex`):

| Campaign | Mode | Archive compared against | Scenarios identical | Rounds |
|---|---|---|---|---|
| main (11 sessions + Eve) | `orig` | `results/harvest_pra_ablasi_20260828/` | 22 / 22 | 1140 |
| main | `mean32x` | `results/bagian4/harvest_mean32x/` | 22 / 22 | 166 |
| hold-out (10 sessions + Eve) | `orig` | `results/holdout_20260929/orig/harvest/` | 20 / 20 | 1998 |
| hold-out | `mean32x` | `results/holdout_20260929/mean32x/harvest/` | 20 / 20 | 367 |

The main-campaign runs are also identical to the re-run in `results/rerun_r2_6_20260929/`
(22/22 in both modes). Recovered rounds out of announced rounds, legitimate sessions:
`orig` outdoor 24/94, indoor 112/420; `mean32x` outdoor 7/15, indoor 1/63. All eleven
legitimate `orig` sessions ended with KDR 0.0000% and matching keys. The transcript-MAC chain
behaved as recorded for the archived re-run: the `mean32x` run of a session that had agreed a
key in its `orig` run authenticated with that key (chain index 1) and, where it agreed a new
key, stored it at index 2.

## 5. Analysis scripts (`code/analysis/`)

Copied from the authors' `analisis/` directory together with every local module they import
(import closure checked with the Python AST), plus `r2/` (from `hasil/analisis_r2/`: t1–t5)
and `holdout/` (from `hasil/holdout_20260929/`: `prep_data_holdout.py`,
`statistik_holdout.py`). `regen_hcap_bob.py` was not copied: it parses the frozen
orchestrator's source, which is not shipped (it held the credentials); its check is repeated
in section 1 above.

**Only paths changed.** The scripts expect the authors' project layout (`files/`,
`data_holdout/`, `hasil/`, `analisis/`, pipeline modules at the top). Instead of rewriting
every path, each script now takes its project root from `code/analysis/analysis_root.py`,
which builds that layout under `work/analysis_root/` from this repository (symlinks to
`data/main`, `data/holdout`, `code/analysis`; a copy of `results/` as `hasil/`, so a re-run
never overwrites a published file) and puts `code/pipeline` on the import path. Changes:

| Script(s) | Frozen | Repository |
|---|---|---|
| scripts that computed the root from their own location | `dirname(dirname(__file__))`, `Path(__file__).resolve().parents[1]`, ... | `analysis_root.ROOT` |
| `r2/t2`–`t5`, `holdout/*`, `r2/t1_inventaris.sh` | hard-coded absolute project path | `analysis_root.ROOT` |
| `align_hcap_blocks.py`, `compute_entropy_raw.py`, `e20_reciprocity_table.py` | `bob_rssi.replace(P.BOB_BASE, P.ALICE_BASE)` | `.replace(P.BOB_DATA_MAIN, P.ALICE_DATA_MAIN).replace(P.BOB_DATA_HOLDOUT, P.ALICE_DATA_HOLDOUT)` (the names changed in section 2) |
| `r51_enumerasi_tuntas.py` | `targets_r33.tsv` and `../../dokumen/temuan/R33_hasil.md` relative to the working directory | `hasil/r33/targets_r33.tsv`, `dokumen/temuan/R33_hasil.md` under the root (= `results/r33/`) |
| `r2/t3b_enumerasi_mean32x.py` | `analisis/serangan/r51_<i>.out` | `hasil/r51_r52/r51_<i>.out` |
| `serangan/gen_targets.py`, `serangan/parse_r33.py` | default file names under a temporary directory | same names in the working directory |
| `compute_entropy.py`, `compute_entropy_raw.py` | vendored NIST SP 800-90B tool path | same, or `$EA_NON_IID` |
| `e39_simskg_tanpa_kanal.py` | `../No2/files/hcap_filtered` | same, or `$ETRCP_NO2_HCAP_FILTERED` |
| `holdout/prep_data_holdout.py` | writes `data_holdout/` | writes `data_holdout_rebuilt/` under the root (compare with `data/holdout/`) |

**What "the harvest" means.** Most scripts read `hasil/harvest/`, which in the project was the
live output directory of the pipeline and was overwritten by every run. In this repository it
is a copy of `results/harvest_pra_ablasi_20260828/` (override: `ETRCP_HARVEST`). The scripts'
own gates confirm the mapping where they have one: `e40_hcap_static.py gerbang` and
`m4_gerbang_bob.py` both pass on it (below). `hasil/harvest.prev/` (used by `r35`, `r44`, `t4`)
is `results/harvest.prev/`.

**Tested on 2026-09-30** (each script run once from `work/analysis_root` built from this
repository, 10-minute limit; "identical" = byte-identical to the file in `results/`):

| Result | Scripts |
|---|---|
| ran to completion, output identical to `results/` | `compute_yield.py` (`yield_stats.csv`), `align_hcap_blocks.py` (`hcap_agreement_aligned.csv`), `e41_varians_state.py kumpul` (`e41/blok.csv`), `ablasi_dither_layer1.py` (`summary.csv`, per-scenario rounds; stdout differs only in one printed path), `r2/t2`, `t3b`, `t4`, `t5` (stdout = `t*_keluaran.txt`), `r51_enumerasi_tuntas.py` (= `r51_r52/r51_enumerasi.txt`), `holdout/statistik_holdout.py` (outputs in `holdout_20260929/`) |
| ran to completion, own gate passed | `e40_hcap_static.py gerbang` ("GERBANG LULUS"), `m4_gerbang_bob.py` ("GERBANG LOLOS", 11 sessions), `e20_reciprocity_table.py` ("all self-checks passed"; needs `reciprocity_stats*.csv`, see below) |
| ran to completion (output not compared) | `bagian4_ukur.py`, `bagian4_penyerang.py`, `bagian4_penyerang_holdout.py`, `bagian4_eve_rinci.py`, `bagian4_eve_rinci_holdout.py`, `compute_reciprocity_paired.py`, `compute_rho_eve_dedup.py`, `e28_rho_ae_conventions.py`, `e36_fitur_alternatif.py`, `e42_hcap_disagreement_bin32.py`, `fig_kurva_tangga_varian.py`, `m4_gerbang_ro.py`, `m4_kurva_recovery.py`, `perbaikan/r39_min_entropi_bersyarat.py`, `r35_reliabilitas_butir5.py`, `r44_falseaccept_butir5.py`, `r45_resiprositas_mac_butir6.py`, `r45_resiprositas_mac_holdout.py`, `r49_biaya_kunci_sesi.py`, `r52_eve_selaras_asli_holdout.py`, `r55_eve_selaras_v3.py`, `holdout/prep_data_holdout.py`, `serangan/gen_targets.py`, `harvest_common.py`, `compute_entropy.py` (without the 90B tool it tabulates only) |
| started correctly, stopped at the 10-minute limit | `e35_penentu_ro.py`, `e35_penentu_ro_holdout.py`, `e40_hcap_static.py empat`, `r2/t3_anggaran_kerja.py` (about 13 minutes in the authors' notes) |
| cannot run from this repository alone | `c6_tabel.py` (needs `hasil/baseline_paramiko.csv`; with it supplied, output identical to `c6_tabel_keluaran.txt`), `compute_entropy_raw.py` (needs NIST's `ea_non_iid`, set `EA_NON_IID`), `e36_seed_pengali.py` (the "seeded from k_{i-1}" row needs a session-state directory, `ETRCP_SESSION_STATE`; which snapshot matches the reported run is not recorded), `e39_simskg_tanpa_kanal.py` (needs the No2 H-CAP-filtered traces, `ETRCP_NO2_HCAP_FILTERED`) |
| compiled | `serangan/enumerate.c` (`gcc -O2 -o enumerate enumerate.c -lm -lcrypto`); not re-run (the full enumeration takes hours) |
| not run | `r2/t1_inventaris.sh` (prints lines of existing result files) |

## 6. Baseline replicas (`code/baselines/`)

The Section 7.9 baselines (No1–No4) were run live over two machines with the four original
implementations. What is shipped here are the offline replicas the authors used to explain
those runs (from `hasil/baseline_r2/`), plus the four unmodified No1 modules the No1 replica
imports (`No1/orig/`: `wavelet_shrinkage.py`, `mcqsg_alice.py`, `mcqsg_bob.py`,
`cascade_alice.py`). The live automation scripts and the Bob-side baseline code are not
shipped: they held the lab network's address and login, and re-running them needs the
authors' two-machine baseline setup.

Paths only: every location the replicas read now comes from `code/baselines/baselines_paths.py`
(the H-CAP-filtered input traces, default `data/baselines/hcap_filtered/`, override
`ETRCP_HCAP_FILTERED`; the IJIES root from section 5; the live-run logs under
`hasil/logs/baseline_paramiko/`). The four baseline directories held byte-identical copies of
the input traces (58 files). Outputs are written next to each script, as in
`results/baseline_r2/`.

**Tested on 2026-09-30** (input traces taken from the authors' baseline directory, since
`data/baselines/hcap_filtered/` was not yet in the repository; 20-minute limit):

| Result | Scripts |
|---|---|
| ran to completion, outputs identical to `results/baseline_r2/` | `No4/no4_diagnostic.py` (`no4_gerbang.csv`, `no4_per_sesi.csv`), `No1/no1_rank_outdoor.py` (`no1_transkrip_outdoor.csv`; exercises the No1 replica and the four shipped No1 modules), `No3/ringkas_no3.py` (`no3_gerbang.csv`, `no3_per_sesi.csv`, `no3_klaster.csv`, `no3_konstanta_per_level.csv`, `no3_mekanisme.csv`, from the published `no3_per_kunci_p*.csv`) |
| started correctly, stopped at the limit | `No1/no1_diagnostic.py`, `keycome_diagnostic.py`, `No3/keycome_no3.py`, `No3/pf_sapuan_korelasi.py`, `No2/simskg_r2.py` |
| not run | `ringkas_no1_no4.py` (summarises the No1 and No4 per-session tables), `keycome_replica.py` (module imported by `keycome_diagnostic.py`) |

Inputs these scripts need that are not in `results/` or `data/` at the time of writing:
the 58 H-CAP-filtered traces (`data/baselines/hcap_filtered/`), `hasil/baseline_paramiko.csv`
(live baseline results; also needed by `code/analysis/c6_tabel.py`) and the live-run logs
`hasil/logs/baseline_paramiko/` (read by the No3 scripts).

## 7. Full diffs

Frozen lines that held machine-specific values are shown redacted: `<ALICE_PROJECT>`,
`<ALICE_PTM>`, `<BOB_PROJECT>`, `<BOB_PTM>`, `<BOB_PRIVATE_BACKUP>` for home-directory paths,
`<BOB_IP>` for Bob's address, `<redacted: literal removed>` for the SSH user name and password. Nothing else
in the diffs was edited.

### 7.1 Pipeline (`code/pipeline/`)

```diff
--- frozen/run_pipeline_mr.py
+++ code/pipeline/run_pipeline_mr.py
@@ -17,8 +17,9 @@
   [pre-computed H-CAP Bob] -> Bob ETRCP_LE -> Bob MR-ETRCP-SC
   -> compare keys -> measure 8 conditions
 
-Alice VM: localhost
-Bob VM: <BOB_IP>
+Alice: this machine.  Bob: a second machine reached over SSH (BOB_HOST).
+Paths, host and credentials come from the environment or <repo>/config.env
+(see config.example.env).
 """
 
 import time
@@ -38,6 +39,31 @@
 from scipy.stats import pearsonr, spearmanr
 
 sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
+
+# ============================================================================
+# CONFIGURATION SOURCE — process environment first, then <repo>/config.env.
+# Loaded before the MR_ETRCP_SC_Alice import below, which reads ALICE_WORK.
+# ============================================================================
+ALICE_CODE = os.path.dirname(os.path.abspath(__file__))
+REPO_ROOT = os.path.dirname(os.path.dirname(ALICE_CODE))
+
+
+def _load_config_env(path=os.path.join(REPO_ROOT, "config.env")):
+    """KEY=VALUE lines, '#' comments. A variable already in the environment wins."""
+    if not os.path.exists(path):
+        return
+    with open(path) as f:
+        for line in f:
+            line = line.strip()
+            if line and not line.startswith('#') and '=' in line:
+                k, v = line.split('=', 1)
+                os.environ.setdefault(k.strip(), v.strip().strip('"\''))
+
+
+_load_config_env()
+ALICE_WORK = os.environ.get("ALICE_WORK") or os.path.join(REPO_ROOT, "work", "alice")
+os.environ["ALICE_WORK"] = ALICE_WORK   # inherited by hcap_alice.py / ETRCP_LE_Alice.py
+
 from MR_ETRCP_SC_Alice import (generate_key_mr, load_etrcp_bits_from_groundtruth,
                                load_ro_digest_blob, EntropyFailureException,
                                derive_mac_key, compute_transcript_mac,
@@ -52,7 +78,7 @@
 # Satu berkas state per skenario: dua proses `run_pipeline_mr.py <SKENARIO>` yang
 # jalan bersamaan tidak lagi saling menimpa rantai forward-secrecy (perubahan F).
 # Yang di-hash tidak berubah — hanya K*_{i-1} yang kini per skenario, bukan global.
-SESSION_STATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "session_state")
+SESSION_STATE_DIR = os.path.join(ALICE_WORK, "session_state")
 
 def session_state_file(scenario_key):
     return os.path.join(SESSION_STATE_DIR, f"{scenario_key}.json")
@@ -178,31 +204,48 @@
 # ============================================================================
 # CONFIGURATION
 # ============================================================================
-ALICE_BASE = "<ALICE_PROJECT>"
-BOB_HOST = "<BOB_IP>"
-BOB_USER = <redacted: literal removed>
-BOB_PASS = <redacted: literal removed>
-BOB_BASE = "<BOB_PROJECT>"
-NIST_BINARY     = f"{ALICE_BASE}/nist_test"
-NIST_C_SRC      = f"{ALICE_BASE}/NIST-TestALICE128.c"
-BOB_NIST_BINARY = f"{BOB_BASE}/nist_test"
-
-A_RSSI   = f"{ALICE_BASE}/files/RSSI_ITS_AULIA_preprocessed/Alice"
-A_RSSI_M = f"{ALICE_BASE}/files/RSSI_ITS_MITA_preprocessed/Alice"
-B_RSSI_A = f"{BOB_BASE}/files/RSSI_ITS_AULIA_preprocessed/Bob"
-B_RSSI_M = f"{BOB_BASE}/files/RSSI_ITS_MITA_preprocessed/Bob"
-EA_RSSI_A = f"{ALICE_BASE}/files/RSSI_EVE/AULIA/Alice"   # Alice-side Eve (src=192.168.1.3)
-EA_RSSI_M = f"{ALICE_BASE}/files/RSSI_EVE/MITA/Alice"   # Alice-side Eve (src=192.168.1.3)
-EB_RSSI_A = f"{BOB_BASE}/files/RSSI_EVE/AULIA/Bob"      # Bob-side Eve (src=192.168.1.2)
-EB_RSSI_M = f"{BOB_BASE}/files/RSSI_EVE/MITA/Bob"       # Bob-side Eve (src=192.168.1.2)
-EVE_TMP_BASE = "/tmp/eve_sim"   # kept for legacy local functions (unused for main pipeline)
+# Alice (this machine). Defaults are relative to the repository root.
+ALICE_DATA_MAIN    = os.environ.get("ALICE_DATA_MAIN") or os.path.join(REPO_ROOT, "data", "main")
+ALICE_DATA_HOLDOUT = os.environ.get("ALICE_DATA_HOLDOUT") or os.path.join(REPO_ROOT, "data", "holdout")
+ALICE_OUTPUT = f"{ALICE_WORK}/output"        # per-round artefacts, wiped before every scenario
+ALICE_TMP    = f"{ALICE_WORK}/tmp"
+os.makedirs(ALICE_TMP, exist_ok=True)
+REPORT_PATH  = f"{ALICE_WORK}/hasil_eksekusi.md"
+
+# Bob (second machine). BOB_BASE = root of Bob's copy of this repository.
+# No credential has a default: set BOB_KEY_FILE (SSH key, preferred) and/or BOB_PASS.
+BOB_HOST = os.environ.get("BOB_HOST")
+BOB_USER = os.environ.get("BOB_USER")
+BOB_PASS = os.environ.get("BOB_PASS") or None
+BOB_KEY_FILE = os.environ.get("BOB_KEY_FILE") or None
+BOB_BASE = os.environ.get("BOB_BASE")
+BOB_CODE = f"{BOB_BASE}/code/pipeline"
+BOB_DATA_MAIN    = os.environ.get("BOB_DATA_MAIN") or f"{BOB_BASE}/data/main"
+BOB_DATA_HOLDOUT = os.environ.get("BOB_DATA_HOLDOUT") or f"{BOB_BASE}/data/holdout"
+BOB_WORK = os.environ.get("BOB_WORK") or f"{BOB_BASE}/work/bob"
+BOB_OUTPUT = f"{BOB_WORK}/output"
+BOB_TMP    = f"{BOB_WORK}/tmp"
+
+NIST_BINARY     = f"{ALICE_WORK}/nist_test"
+NIST_C_SRC      = f"{ALICE_CODE}/NIST-TestALICE128.c"
+BOB_NIST_BINARY = f"{BOB_WORK}/nist_test"
+
+A_RSSI   = f"{ALICE_DATA_MAIN}/RSSI_ITS_AULIA_preprocessed/Alice"
+A_RSSI_M = f"{ALICE_DATA_MAIN}/RSSI_ITS_MITA_preprocessed/Alice"
+B_RSSI_A = f"{BOB_DATA_MAIN}/RSSI_ITS_AULIA_preprocessed/Bob"
+B_RSSI_M = f"{BOB_DATA_MAIN}/RSSI_ITS_MITA_preprocessed/Bob"
+EA_RSSI_A = f"{ALICE_DATA_MAIN}/RSSI_EVE/AULIA/Alice"   # Alice-side Eve (src=192.168.1.3)
+EA_RSSI_M = f"{ALICE_DATA_MAIN}/RSSI_EVE/MITA/Alice"   # Alice-side Eve (src=192.168.1.3)
+EB_RSSI_A = f"{BOB_DATA_MAIN}/RSSI_EVE/AULIA/Bob"      # Bob-side Eve (src=192.168.1.2)
+EB_RSSI_M = f"{BOB_DATA_MAIN}/RSSI_EVE/MITA/Bob"       # Bob-side Eve (src=192.168.1.2)
+EVE_TMP_BASE = f"{ALICE_TMP}/eve_sim"   # kept for legacy local functions (unused for main pipeline)
 
 # Indoor campaigns (captured 23 Aug 2026) — answer R1.2 / R2.1 on sample size.
 # Layout: files/indoor/<SCENARIO>/{Alice,Bob,Eve}/. Eve CSVs are pre-split by
 # ip.src the same way the outdoor RSSI_EVE files are (Alice = 10.10.0.1,
 # Bob = 10.10.0.2), so no runtime src_filter is needed.
-A_IN = f"{ALICE_BASE}/files/indoor"
-B_IN = f"{BOB_BASE}/files/indoor"
+A_IN = f"{ALICE_DATA_MAIN}/indoor"
+B_IN = f"{BOB_DATA_MAIN}/indoor"
 
 # Probing times (seconds) — identical to baseline
 PROBING_TIMES = {
@@ -386,8 +429,8 @@
 # ---- Hold-out revisi (revisi/skenariorevisi, disalin ke data_holdout/) ------
 # Pendaftaran data saja: path, durasi probing, profil. Eve dipecah per ip.src
 # persis seperti files/indoor/*/Eve (hasil/holdout_20260929/prep_data_holdout.py).
-A_HO = f"{ALICE_BASE}/data_holdout"
-B_HO = f"{BOB_BASE}/data_holdout"
+A_HO = ALICE_DATA_HOLDOUT
+B_HO = BOB_DATA_HOLDOUT
 _HO_RUNS = {
     "LAB1":    ("LAB1-LOS-Statis-H1-26Sep", "Hold-out indoor LOS Lab, statis (26 Sep)"),
     "KORIDOR": ("Koridor-LOS-AliceMobile-H1-26Sep", "Hold-out indoor LOS Koridor, Alice bergerak (26 Sep)"),
@@ -478,8 +521,10 @@
             _bob_close_locked()
         c = paramiko.SSHClient()
         c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
+        # Password only when BOB_PASS is set; otherwise key file / agent / ~/.ssh keys.
         c.connect(BOB_HOST, username=BOB_USER, password=BOB_PASS,
-                  look_for_keys=False, allow_agent=False, timeout=20)
+                  key_filename=BOB_KEY_FILE,
+                  look_for_keys=BOB_PASS is None, allow_agent=BOB_PASS is None, timeout=20)
         _bob_ssh = c
         _bob_sftp = c.open_sftp()
         return _bob_ssh, _bob_sftp
@@ -546,7 +591,7 @@
 # ============================================================================
 # H-CAP HELPERS — live run (identical to original run_pipeline.py)
 # ============================================================================
-def prepare_hcap_input(raw_csv_path, tmp_path='/tmp/hcap_alice_input.csv', src_filter=None):
+def prepare_hcap_input(raw_csv_path, tmp_path=f'{ALICE_TMP}/hcap_alice_input.csv', src_filter=None):
     """
     Convert raw Wireshark CSV (frame.number,...,wlan_radio.signal_dbm)
     to single-column CSV that hcap_alice.py load_rssi() can read via row[0].
@@ -601,22 +646,16 @@
 
 
 def update_alice_hcap_input(input_file):
-    """Convert raw Wireshark CSV and patch hcap_alice.py INPUT_FILE."""
+    """Convert raw Wireshark CSV and point hcap_alice.py at it (env HCAP_INPUT_FILE).
+    The frozen code rewrote the INPUT_FILE line of hcap_alice.py in place; passing
+    the same path through the environment keeps the source file unmodified."""
     converted = prepare_hcap_input(input_file)
-    hcap_path = f"{ALICE_BASE}/hcap_alice.py"
-    with open(hcap_path, 'r') as f:
-        lines = f.read().split('\n')
-    for i, line in enumerate(lines):
-        if line.startswith('INPUT_FILE = '):
-            lines[i] = f'INPUT_FILE = "{converted}"'
-            break
-    with open(hcap_path, 'w') as f:
-        f.write('\n'.join(lines))
+    os.environ['HCAP_INPUT_FILE'] = converted
 
 
 def run_alice_hcap():
     result = subprocess.run(
-        ['python3', f'{ALICE_BASE}/hcap_alice.py'],
+        ['python3', f'{ALICE_CODE}/hcap_alice.py'],
         capture_output=True, text=True
     )
     return result.returncode == 0, result.stdout, result.stderr
@@ -752,10 +791,10 @@
 if __name__ == "__main__":
     main()
 '''
-    with open('/tmp/hcap_bob_mr.py', 'w') as f:
+    with open(f'{ALICE_TMP}/hcap_bob_mr.py', 'w') as f:
         f.write(hcap_bob_content)
-    scp_to_bob('/tmp/hcap_bob_mr.py', f'{BOB_BASE}/hcap_bob.py')
-    stdout, stderr, code = ssh_cmd(f"cd {BOB_BASE} && python3 hcap_bob.py")
+    scp_to_bob(f'{ALICE_TMP}/hcap_bob_mr.py', f'{BOB_WORK}/hcap_bob.py')
+    stdout, stderr, code = ssh_cmd(f"cd {BOB_WORK} && python3 hcap_bob.py")
     return code == 0, stdout, stderr
 
 
@@ -816,7 +855,7 @@
 
 def run_alice_etrcp(scenario_type='mita'):
     result = subprocess.run(
-        ['python3', f'{ALICE_BASE}/ETRCP_LE_Alice.py', '--scenario', scenario_type],
+        ['python3', f'{ALICE_CODE}/ETRCP_LE_Alice.py', '--scenario', scenario_type],
         capture_output=True, text=True
     )
     return result.returncode == 0, result.stdout, result.stderr
@@ -829,7 +868,7 @@
     # BAGIAN 4: teruskan mode Layer-1 (ETRCP_MODE) ke Bob; kosong = jalur asli
     mode_prefix = f"ETRCP_MODE={os.environ['ETRCP_MODE']} " if os.environ.get('ETRCP_MODE') else ""
     stdout, stderr, code = ssh_cmd(
-        f"cd {BOB_BASE} && {mode_prefix}python3 ETRCP_LE_Bob.py --scenario {scenario_type}{skey_arg}"
+        f"cd {BOB_CODE} && BOB_WORK={BOB_WORK} {mode_prefix}python3 ETRCP_LE_Bob.py --scenario {scenario_type}{skey_arg}"
     )
     return code == 0, stdout, stderr
 
@@ -846,7 +885,7 @@
     args += f" {bob_overhead_path}" if bob_overhead_path else " ''"
     if scenario_key:
         args += f" {scenario_key}"
-    cmd = f"cd {BOB_BASE} && python3 MR_ETRCP_SC_Bob.py {args}"
+    cmd = f"cd {BOB_CODE} && BOB_WORK={BOB_WORK} python3 MR_ETRCP_SC_Bob.py {args}"
     stdout, stderr, code = ssh_cmd(cmd)
     return code == 0, stdout, stderr
 
@@ -884,57 +923,55 @@
 def setup_bob_environment():
     """
     Pastikan Bob punya semua file yang dibutuhkan sebelum pipeline run.
-    Restore RSSI dari zip lokal Bob dan scripts dari backup jika hilang.
+    Restore RSSI dari zip lokal Bob jika hilang; skrip Bob yang hilang = berhenti
+    (frozen code menyalinnya dari direktori cadangan pribadi di mesin Bob).
     Dipanggil di awal setiap run — idempoten dan cepat (skip jika sudah ada).
     """
-    bob_backup = "<BOB_PRIVATE_BACKUP>"
 
     # 1. RSSI AULIA Bob
     stdout, _, code = ssh_cmd(
-        f"ls {BOB_BASE}/files/RSSI_ITS_AULIA_preprocessed/Bob/skenario1_aul_its.csv 2>/dev/null"
+        f"ls {BOB_DATA_MAIN}/RSSI_ITS_AULIA_preprocessed/Bob/skenario1_aul_its.csv 2>/dev/null"
     )
     if code != 0:
         ssh_cmd(
-            f"mkdir -p {BOB_BASE}/files/RSSI_ITS_AULIA_preprocessed/Bob && "
-            f"unzip -jo {BOB_BASE}/files/RSSI_ITS_AULIA.zip 'RSSI_ITS_AULIA/RASPI/*' "
-            f"-d {BOB_BASE}/files/RSSI_ITS_AULIA_preprocessed/Bob/ 2>/dev/null"
+            f"mkdir -p {BOB_DATA_MAIN}/RSSI_ITS_AULIA_preprocessed/Bob && "
+            f"unzip -jo {BOB_DATA_MAIN}/RSSI_ITS_AULIA.zip 'RSSI_ITS_AULIA/RASPI/*' "
+            f"-d {BOB_DATA_MAIN}/RSSI_ITS_AULIA_preprocessed/Bob/ 2>/dev/null"
         )
         print("  [SETUP] Bob RSSI AULIA restored from zip")
 
     # 2. RSSI MITA Bob
     stdout, _, code = ssh_cmd(
-        f"ls {BOB_BASE}/files/RSSI_ITS_MITA_preprocessed/Bob/skenario1_mita_its_fix.csv 2>/dev/null"
+        f"ls {BOB_DATA_MAIN}/RSSI_ITS_MITA_preprocessed/Bob/skenario1_mita_its_fix.csv 2>/dev/null"
     )
     if code != 0:
         ssh_cmd(
-            f"mkdir -p {BOB_BASE}/files/RSSI_ITS_MITA_preprocessed/Bob && "
-            f"unzip -jo {BOB_BASE}/files/RSSI_ITS_MITA.zip 'RSSI_ITS_MITA/RASPI/*' "
-            f"-d {BOB_BASE}/files/RSSI_ITS_MITA_preprocessed/Bob/ 2>/dev/null"
+            f"mkdir -p {BOB_DATA_MAIN}/RSSI_ITS_MITA_preprocessed/Bob && "
+            f"unzip -jo {BOB_DATA_MAIN}/RSSI_ITS_MITA.zip 'RSSI_ITS_MITA/RASPI/*' "
+            f"-d {BOB_DATA_MAIN}/RSSI_ITS_MITA_preprocessed/Bob/ 2>/dev/null"
         )
         print("  [SETUP] Bob RSSI MITA restored from zip")
 
     # 3. MR_ETRCP_SC_Bob.py
-    stdout, _, code = ssh_cmd(f"ls {BOB_BASE}/MR_ETRCP_SC_Bob.py 2>/dev/null")
+    stdout, _, code = ssh_cmd(f"ls {BOB_CODE}/MR_ETRCP_SC_Bob.py 2>/dev/null")
     if code != 0:
-        ssh_cmd(f"cp {bob_backup}/MR_ETRCP_SC_Bob.py {BOB_BASE}/MR_ETRCP_SC_Bob.py 2>/dev/null")
-        print("  [SETUP] MR_ETRCP_SC_Bob.py restored from backup")
+        sys.exit(f"ERROR: {BOB_CODE}/MR_ETRCP_SC_Bob.py tidak ada di Bob (salin code/pipeline/ ke Bob)")
 
     # 4. ETRCP_LE_Bob.py
-    stdout, _, code = ssh_cmd(f"ls {BOB_BASE}/ETRCP_LE_Bob.py 2>/dev/null")
+    stdout, _, code = ssh_cmd(f"ls {BOB_CODE}/ETRCP_LE_Bob.py 2>/dev/null")
     if code != 0:
-        ssh_cmd(f"cp {bob_backup}/ETRCP_LE_Bob.py {BOB_BASE}/ETRCP_LE_Bob.py 2>/dev/null")
-        print("  [SETUP] ETRCP_LE_Bob.py restored from backup")
+        sys.exit(f"ERROR: {BOB_CODE}/ETRCP_LE_Bob.py tidak ada di Bob (salin code/pipeline/ ke Bob)")
 
     # 5. Eve RSSI dirs — pastikan ada di Bob
-    ssh_cmd(f"mkdir -p {BOB_BASE}/files/RSSI_EVE/AULIA {BOB_BASE}/files/RSSI_EVE/MITA")
+    ssh_cmd(f"mkdir -p {BOB_DATA_MAIN}/RSSI_EVE/AULIA {BOB_DATA_MAIN}/RSSI_EVE/MITA")
 
 
 # ============================================================================
 # CLEAN OUTPUT DIRS
 # ============================================================================
 def clean_output_dirs():
-    alice_output = f"{ALICE_BASE}/files/output"
-    bob_output = f"{BOB_BASE}/files/output"
+    alice_output = ALICE_OUTPUT
+    bob_output = BOB_OUTPUT
     if os.path.exists(alice_output):
         for fn in os.listdir(alice_output):
             fp = os.path.join(alice_output, fn)
@@ -947,7 +984,7 @@
     # bertahan lintas skenario dan bisa membuat tag basi diverifikasi terhadap
     # data baru (abort palsu). Aman: ketiganya selalu dikirim/ditulis ulang tiap
     # ronde sebelum dibaca, jadi tidak ada berkas .bin yang perlu bertahan.
-    ssh_cmd(f"rm -f {bob_output}/*.csv {bob_output}/*.json {bob_output}/*.bin 2>/dev/null; mkdir -p {bob_output}")
+    ssh_cmd(f"rm -f {bob_output}/*.csv {bob_output}/*.json {bob_output}/*.bin 2>/dev/null; mkdir -p {bob_output} {BOB_TMP}")
 
 
 def _md5(path):
@@ -988,22 +1025,22 @@
     baru ikut terarsip. Tata nama <sisi>_<isi>.<ext> datang dari modul penulis,
     jadi tidak perlu subdirektori alice/ bob/ (yang justru menyesatkan: berkas
     memang dikirim antar-host). perf_log.csv punya kolom `side`, tanpa prefiks."""
-    dest = f"{ALICE_BASE}/hasil/harvest/{scenario_key}"
+    dest = f"{ALICE_WORK}/harvest/{scenario_key}"
     shutil.rmtree(dest, ignore_errors=True)
     os.makedirs(dest, exist_ok=True)
 
-    tmp_bob = f"/tmp/harvest_bob_{scenario_key}"
+    tmp_bob = f"{ALICE_TMP}/harvest_bob_{scenario_key}"
     shutil.rmtree(tmp_bob, ignore_errors=True)
-    res = scp_dir_from_bob(f"{BOB_BASE}/files/output", tmp_bob)
+    res = scp_dir_from_bob(BOB_OUTPUT, tmp_bob)
 
     skipped = []
-    for src in (f"{ALICE_BASE}/files/output", tmp_bob):
+    for src in (ALICE_OUTPUT, tmp_bob):
         if os.path.isdir(src):
             skipped += _copy_flat(src, dest)
     shutil.rmtree(tmp_bob, ignore_errors=True)
 
     n = len(os.listdir(dest))
-    print(f"[HARVEST] {scenario_key}: {n} berkas -> hasil/harvest/{scenario_key}/")
+    print(f"[HARVEST] {scenario_key}: {n} berkas -> {dest}/")
     if skipped:
         print(f"    (subdirektori dilewati, bukan artefak run ini: {', '.join(sorted(set(skipped)))})")
     if res.returncode != 0:
@@ -1062,7 +1099,7 @@
 def run_local_hcap_for_eve(rssi_path):
     """Jalankan H-CAP lokal untuk simulasi Eve. Identik dengan Bob H-CAP."""
     import shutil
-    output_dir = f"{EVE_TMP_BASE}/files/output"
+    output_dir = f"{EVE_TMP_BASE}/output"
     os.makedirs(output_dir, exist_ok=True)
 
     # Konversi format RSSI ke format yang dibaca hcap
@@ -1070,7 +1107,7 @@
     # Eve CSV berisi dua arah: 192.168.1.3 (Alice) dan 192.168.1.2 (Bob).
     # Mesin Alice memakai data Alice (alice_rssi). Untuk sisi Eve/Bob lokal,
     # gunakan data Bob (192.168.1.2) agar konsisten dengan sisi Bob yang legit.
-    converted = prepare_hcap_input(rssi_path, '/tmp/hcap_eve_input.csv',
+    converted = prepare_hcap_input(rssi_path, f'{ALICE_TMP}/hcap_eve_input.csv',
                                    src_filter='192.168.1.2')
 
     hcap_code = f'''#!/usr/bin/env python3
@@ -1125,9 +1162,9 @@
     w=csv.DictWriter(f,fieldnames=["block_idx","state","rho"]); w.writeheader(); [w.writerow(l) for l in slog]
 print(f"EVE H-CAP DONE: {{len(rssi)}} samples")
 '''
-    with open('/tmp/hcap_eve_local.py', 'w') as f:
+    with open(f'{ALICE_TMP}/hcap_eve_local.py', 'w') as f:
         f.write(hcap_code)
-    result = subprocess.run(['python3', '/tmp/hcap_eve_local.py'],
+    result = subprocess.run(['python3', f'{ALICE_TMP}/hcap_eve_local.py'],
                             capture_output=True, text=True)
     return result.returncode == 0, result.stdout, result.stderr
 
@@ -1135,15 +1172,15 @@
 def run_local_etrcp_for_eve(scenario_type):
     """
     Jalankan ETRCP_LE_Bob.py secara lokal untuk Eve simulation.
-    Script diambil dari mesin Bob (sumber tunggal) via SCP ke /tmp/.
+    Script diambil dari mesin Bob (sumber tunggal) via SCP ke ALICE_TMP.
     Alice tidak menyimpan salinan permanen kode Bob.
     """
-    tmp_script = '/tmp/ETRCP_LE_Bob_eve.py'
-    res = scp_from_bob(f"{BOB_BASE}/ETRCP_LE_Bob.py", tmp_script)
+    tmp_script = f'{ALICE_TMP}/ETRCP_LE_Bob_eve.py'
+    res = scp_from_bob(f"{BOB_CODE}/ETRCP_LE_Bob.py", tmp_script)
     if res.returncode != 0:
         return False, '', 'ERROR: Gagal mengambil ETRCP_LE_Bob.py dari Bob'
     env = os.environ.copy()
-    env['BOB_BASE'] = EVE_TMP_BASE
+    env['BOB_WORK'] = EVE_TMP_BASE
     result = subprocess.run(
         ['python3', tmp_script, '--scenario', scenario_type],
         capture_output=True, text=True, env=env
@@ -1154,11 +1191,11 @@
 def run_local_mr_for_eve(scenario_type, rssi_path, decap_path, output_json, payload_path=None):
     """
     Jalankan MR_ETRCP_SC_Bob.py secara lokal untuk Eve simulation.
-    Script diambil dari mesin Bob (sumber tunggal) via SCP ke /tmp/.
+    Script diambil dari mesin Bob (sumber tunggal) via SCP ke ALICE_TMP.
     Alice tidak menyimpan salinan permanen kode Bob.
     """
-    tmp_script = '/tmp/MR_ETRCP_SC_Bob_eve.py'
-    res = scp_from_bob(f"{BOB_BASE}/MR_ETRCP_SC_Bob.py", tmp_script)
+    tmp_script = f'{ALICE_TMP}/MR_ETRCP_SC_Bob_eve.py'
+    res = scp_from_bob(f"{BOB_CODE}/MR_ETRCP_SC_Bob.py", tmp_script)
     if res.returncode != 0:
         return False, '', 'ERROR: Gagal mengambil MR_ETRCP_SC_Bob.py dari Bob'
     cmd = ['python3', tmp_script, scenario_type, rssi_path, decap_path, output_json]
@@ -1212,11 +1249,11 @@
         f.write(str(v) + "\\n")
 print(f"Eve CSV preprocessed: {{len(vals)}} samples -> {{out_path}}")
 '''
-    local_tmp = '/tmp/preprocess_eve_bob.py'
+    local_tmp = f'{ALICE_TMP}/preprocess_eve_bob.py'
     with open(local_tmp, 'w') as f:
         f.write(script_content)
-    scp_to_bob(local_tmp, '/tmp/preprocess_eve_bob.py')
-    stdout, stderr, code = ssh_cmd('python3 /tmp/preprocess_eve_bob.py')
+    scp_to_bob(local_tmp, f'{BOB_TMP}/preprocess_eve_bob.py')
+    stdout, stderr, code = ssh_cmd(f'python3 {BOB_TMP}/preprocess_eve_bob.py')
     if code != 0:
         print(f"    WARNING: preprocess_eve_csv_on_bob failed: {stderr[:300]}")
         return False
@@ -1243,9 +1280,9 @@
         os.chmod(NIST_BINARY, 0o755)
     except OSError:
         pass
-    scp_to_bob(NIST_C_SRC, f"{BOB_BASE}/NIST-TestALICE128.c")
+    scp_to_bob(NIST_C_SRC, f"{BOB_WORK}/NIST-TestALICE128.c")
     stdout, stderr, code = ssh_cmd(
-        f"gcc -O2 -o {BOB_NIST_BINARY} {BOB_BASE}/NIST-TestALICE128.c -lm 2>&1 || true"
+        f"gcc -O2 -o {BOB_NIST_BINARY} {BOB_WORK}/NIST-TestALICE128.c -lm 2>&1 || true"
     )
     if code != 0:
         print(f"    WARNING: NIST compile on Bob failed: {stderr[:300]}")
@@ -1327,7 +1364,7 @@
 
 def run_nist_alice(bits):
     """Run NIST SP 800-22 C binary on Alice's combined_prepa bits."""
-    tmp_csv = '/tmp/nist_alice_bits.csv'
+    tmp_csv = f'{ALICE_TMP}/nist_alice_bits.csv'
     write_bits_to_nist_csv(bits, tmp_csv)
     try:
         r = subprocess.run([NIST_BINARY, tmp_csv], capture_output=True, text=True)
@@ -1352,8 +1389,8 @@
         for bit_pos in range(7, -1, -1):
             bob_bits_all.append((byte >> bit_pos) & 1)
     bob_bits = bob_bits_all[:bob_prepa_count]
-    tmp_csv_local = '/tmp/nist_bob_bits.csv'
-    tmp_csv_bob   = '/tmp/nist_bob_bits.csv'
+    tmp_csv_local = f'{ALICE_TMP}/nist_bob_bits.csv'
+    tmp_csv_bob   = f'{BOB_TMP}/nist_bob_bits.csv'
     write_bits_to_nist_csv(bob_bits, tmp_csv_local)
     scp_to_bob(tmp_csv_local, tmp_csv_bob)
     stdout, stderr, code = ssh_cmd(f"{BOB_NIST_BINARY} {tmp_csv_bob}")
@@ -1385,8 +1422,8 @@
     dataset = DATASETS[scenario_key]
     is_eve = dataset.get('is_eve', False)
     scenario_type = get_scenario_type(scenario_key)
-    output_dir = f"{ALICE_BASE}/files/output"
-    bob_output_dir = f"{BOB_BASE}/files/output"
+    output_dir = ALICE_OUTPUT
+    bob_output_dir = BOB_OUTPUT
 
     print(f"\n{'='*70}")
     print(f"SCENARIO: {dataset['name']} [MR-ETRCP-SC | {scenario_type.upper()}]")
@@ -1658,7 +1695,7 @@
 
     if is_eve:
         # Bob Eve file is pre-filtered (src=192.168.1.2 only); just copy to Bob's output dir
-        eve_rssi_clean_on_bob = f"{BOB_BASE}/files/output/eve_rssi_clean.csv"
+        eve_rssi_clean_on_bob = f"{BOB_OUTPUT}/eve_rssi_clean.csv"
         if not preprocess_eve_csv_on_bob(
             dataset['bob_rssi'], eve_rssi_clean_on_bob, src_filter=None
         ):
@@ -1913,8 +1950,8 @@
     print("MR-ETRCP-SC PIPELINE ORCHESTRATOR")
     print("Multi-Resolution Excursion TRCP with Seed Compression")
     print("=" * 90)
-    print(f"Alice: localhost ({ALICE_BASE})")
-    print(f"Bob:   {BOB_HOST} ({BOB_BASE})")
+    print(f"Alice: localhost ({ALICE_WORK})")
+    print(f"Bob:   {BOB_HOST} ({BOB_WORK})")
     print("=" * 90)
 
     if len(sys.argv) > 1:
@@ -2127,16 +2164,13 @@
 
     # Save report
     save_report(all_metrics)
-    rpt = ("<ALICE_HOME>/..."
-           "magisterSeries/2026/PTM/.agent-state/hasil_eksekusi.md")
-    print(f"\nReport saved: {rpt}")
+    print(f"\nReport saved: {REPORT_PATH}")
     print("DONE.")
 
 
 def save_report(all_metrics):
     import datetime
-    report_path = ("<ALICE_HOME>/..."
-                   "magisterSeries/2026/PTM/.agent-state/hasil_eksekusi.md")
+    report_path = REPORT_PATH
     today = datetime.date.today().isoformat()
 
     lines = [
@@ -2150,7 +2184,7 @@
         "- Overhead: 136 bit session metadata + 128 bit MAC tag per direction "
         "after round 1 (392 bit steady-state; 136 bit on the bootstrap round, "
         "no prior key yet)",
-        "- Bob berjalan di mesin Bob (<BOB_IP>) via SSH",
+        "- Bob berjalan di mesin Bob (BOB_HOST) via SSH",
         "- Eve berjalan lokal di mesin Alice (simulasi serangan)",
         "",
         "## Hasil Per Skenario (Alice-Bob)",
--- frozen/MR_ETRCP_SC_Alice.py
+++ code/pipeline/MR_ETRCP_SC_Alice.py
@@ -57,8 +57,9 @@
 NP_SEED = 137
 BLOCK_SIZE = 50
 
-ALICE_BASE = "<ALICE_PROJECT>"
-OUTPUT_DIR = f"{ALICE_BASE}/files/output"
+_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
+ALICE_WORK = os.environ.get("ALICE_WORK") or os.path.join(_REPO_ROOT, "work", "alice")
+OUTPUT_DIR = f"{ALICE_WORK}/output"
 
 
 # ============================================================================
@@ -729,10 +730,8 @@
     scenario = sys.argv[1] if len(sys.argv) > 1 else 'mita'
     print(f"MR_ETRCP_SC_Alice.py — standalone test (scenario={scenario})")
 
-    if scenario == 'mita':
-        hcap_path = f"{ALICE_BASE}/files/output_hcap/Alice/MITA_Skenario1_alice_hcap.csv"
-    else:
-        hcap_path = f"{ALICE_BASE}/files/output_hcap/Alice/AULIA_Skenario1_alice_hcap.csv"
+    # H-CAP output of the most recent pipeline run (the old files/output_hcap/ tree is not shipped)
+    hcap_path = f"{OUTPUT_DIR}/alice_hcap_output.csv"
 
     signal = load_rssi_csv(hcap_path)
     print(f"  Loaded {len(signal)} H-CAP samples")
--- frozen/ETRCP_LE_Alice.py
+++ code/pipeline/ETRCP_LE_Alice.py
@@ -87,9 +87,11 @@
 NUM_BINS = NUM_BINS_DEFAULT
 
 # Paths
-INPUT_SIGNAL = "<ALICE_PROJECT>/files/output/alice_hcap_output.csv"
-INPUT_STATELOG = "<ALICE_PROJECT>/files/output/alice_hcap_statelog.csv"
-OUTPUT_DIR = "<ALICE_PROJECT>/files/output"
+_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
+ALICE_WORK = os.environ.get("ALICE_WORK") or os.path.join(_REPO_ROOT, "work", "alice")
+OUTPUT_DIR = os.path.join(ALICE_WORK, "output")
+INPUT_SIGNAL = os.path.join(OUTPUT_DIR, "alice_hcap_output.csv")
+INPUT_STATELOG = os.path.join(OUTPUT_DIR, "alice_hcap_statelog.csv")
 
 OUTPUT_FEATURES = os.path.join(OUTPUT_DIR, "alice_ETRCP_features.csv")
 OUTPUT_PAYLOAD = os.path.join(OUTPUT_DIR, "alice_public_payload.csv")
--- frozen/hcap_alice.py
+++ code/pipeline/hcap_alice.py
@@ -28,8 +28,10 @@
 MARGIN = 0.2              # DROP zone width
 
 # Alice-specific paths
-INPUT_FILE = "/tmp/hcap_alice_input.csv"
-OUTPUT_DIR = "<ALICE_PROJECT>/files/output"
+_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
+ALICE_WORK = os.environ.get("ALICE_WORK") or os.path.join(_REPO_ROOT, "work", "alice")
+INPUT_FILE = os.environ.get("HCAP_INPUT_FILE") or os.path.join(ALICE_WORK, "tmp", "hcap_alice_input.csv")
+OUTPUT_DIR = os.path.join(ALICE_WORK, "output")
 OUTPUT_SIGNAL = os.path.join(OUTPUT_DIR, "alice_hcap_output.csv")
 OUTPUT_STATELOG = os.path.join(OUTPUT_DIR, "alice_hcap_statelog.csv")
 
--- frozen/ETRCP_LE_Bob.py
+++ code/pipeline/ETRCP_LE_Bob.py
@@ -485,12 +485,12 @@
     PROFILE = PROFILES[scenario]
 
     # Set paths (can be overridden by environment)
-    bob_base = os.environ.get('BOB_BASE',
-        '<BOB_PROJECT>')
-    INPUT_SIGNAL = os.path.join(bob_base, "files/output/bob_hcap_output.csv")
-    INPUT_STATELOG = os.path.join(bob_base, "files/output/bob_hcap_statelog.csv")
-    INPUT_PAYLOAD = os.path.join(bob_base, "files/output/alice_public_payload.csv")
-    OUTPUT_DIR = os.path.join(bob_base, "files/output")
+    bob_work = os.environ.get('BOB_WORK') or os.path.join(
+        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'work', 'bob')
+    INPUT_SIGNAL = os.path.join(bob_work, "output/bob_hcap_output.csv")
+    INPUT_STATELOG = os.path.join(bob_work, "output/bob_hcap_statelog.csv")
+    INPUT_PAYLOAD = os.path.join(bob_work, "output/alice_public_payload.csv")
+    OUTPUT_DIR = os.path.join(bob_work, "output")
 
     print("=" * 70)
     print(f"E-TRCP-LE v6.0 - BOB DECAPSULATION (Scenario: {scenario.upper()})")
--- frozen/MR_ETRCP_SC_Bob.py
+++ code/pipeline/MR_ETRCP_SC_Bob.py
@@ -59,8 +59,9 @@
 NP_SEED = 137
 BLOCK_SIZE = 50
 
-BOB_BASE = "<BOB_PROJECT>"
-OUTPUT_DIR = f"{BOB_BASE}/files/output"
+_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
+BOB_WORK = os.environ.get("BOB_WORK") or os.path.join(_REPO_ROOT, "work", "bob")
+OUTPUT_DIR = f"{BOB_WORK}/output"
 
 
 # ============================================================================
@@ -352,7 +353,7 @@
 # ── R1.6: k_{i-1} milik Bob — cermin run_pipeline_mr.py:112-145 di sisi Alice ──
 # Bob menyimpan key_final_hex-nya sendiri; saat ronde sukses angkanya identik
 # dengan milik Alice, jadi kedua sisi menurunkan kunci MAC yang sama.
-SESSION_STATE_DIR = os.path.join(BOB_BASE, "session_state")
+SESSION_STATE_DIR = os.path.join(BOB_WORK, "session_state")
 
 
 # R43: Bob menyimpan PASANGAN (indeks, kunci), bukan satu kunci. Sebabnya:
@@ -376,7 +377,7 @@
 
 def read_alice_chain_idx():
     """Indeks rantai yang Alice umumkan di Step 4. Tak ada berkas = 0."""
-    path = os.path.join(BOB_BASE, "files/output", "alice_chain_idx.txt")
+    path = os.path.join(OUTPUT_DIR, "alice_chain_idx.txt")
     try:
         with open(path) as f:
             return int(f.read().strip())
@@ -855,7 +856,7 @@
     if k_prev_bytes is None:
         print(f"    [R1.6 BOOTSTRAP] round 1 for {scenario_key}, no prior key, transcript unauthenticated")
     else:
-        _out = os.path.join(BOB_BASE, "files/output")
+        _out = OUTPUT_DIR
         _tag_path = os.path.join(_out, "alice_transcript_mac.bin")
         try:
             with open(_tag_path, 'rb') as _f:
```

### 7.2 Analysis scripts (`code/analysis/`)

```diff
--- frozen/align_hcap_blocks.py
+++ code/analysis/align_hcap_blocks.py
@@ -17,7 +17,7 @@
 import csv, os, sys, json, re
 from datetime import datetime
 
-BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
+import analysis_root as _AR; BASE = _AR.ROOT
 BLOCK_SIZE = 50                     # hcap_alice.py:23
 TOL_S = 0.050                       # toleransi pencocokan timestamp outdoor
 
@@ -36,7 +36,7 @@
         if not d:
             continue
         a = d["alice_rssi"]
-        b = d["bob_rssi"].replace(P.BOB_BASE, P.ALICE_BASE)
+        b = d["bob_rssi"].replace(P.BOB_DATA_MAIN, P.ALICE_DATA_MAIN).replace(P.BOB_DATA_HOLDOUT, P.ALICE_DATA_HOLDOUT)
         out[s] = (a, b)
     return out
 
--- frozen/bagian4_eve_rinci_holdout.py
+++ code/analysis/bagian4_eve_rinci_holdout.py
@@ -17,7 +17,7 @@
 """
 import csv, glob, os, sys
 import numpy as np
-HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
+HERE=os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT=_AR.ROOT
 sys.path.insert(0,ROOT); sys.path.insert(0,HERE)
 import ETRCP_LE_Alice as A, m4_gerbang_bob as B
 from m4_kurva_recovery import cayley
--- frozen/bagian4_eve_rinci.py
+++ code/analysis/bagian4_eve_rinci.py
@@ -13,7 +13,7 @@
 """
 import csv, glob, os, sys
 import numpy as np
-HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
+HERE=os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT=_AR.ROOT
 sys.path.insert(0,ROOT); sys.path.insert(0,HERE)
 import ETRCP_LE_Alice as A, m4_gerbang_bob as B
 from m4_kurva_recovery import cayley
--- frozen/bagian4_penyerang_holdout.py
+++ code/analysis/bagian4_penyerang_holdout.py
@@ -17,7 +17,7 @@
 """
 import csv, glob, json, os, sys
 import numpy as np
-HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
+HERE = os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT = _AR.ROOT
 sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
 import ETRCP_LE_Alice as A
 import m4_gerbang_bob as B
--- frozen/bagian4_penyerang.py
+++ code/analysis/bagian4_penyerang.py
@@ -12,7 +12,7 @@
 """
 import csv, glob, os, sys
 import numpy as np
-HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
+HERE = os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT = _AR.ROOT
 sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
 import ETRCP_LE_Alice as A
 import m4_gerbang_bob as B
--- frozen/bagian4_ukur.py
+++ code/analysis/bagian4_ukur.py
@@ -10,8 +10,9 @@
 """
 import csv, os, sys
 import numpy as np
-sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
-sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'analisis'))
+import analysis_root as _AR
+sys.path.insert(0, _AR.ROOT)
+sys.path.insert(0, os.path.join(_AR.ROOT, 'analisis'))
 import ETRCP_LE_Alice as A
 from m4_kurva_recovery import cayley
 
--- frozen/c6_tabel.py
+++ code/analysis/c6_tabel.py
@@ -7,7 +7,7 @@
 """
 import csv, re, statistics as st
 from pathlib import Path
-BASE = Path(__file__).resolve().parents[1]
+import analysis_root as _AR; BASE = Path(_AR.ROOT)
 SESS = [('A1','AULIA_S1'),('A2','AULIA_S2'),('A3','AULIA_S3'),('B1','MITA_S1'),('B2','MITA_S2'),('B3','MITA_S3'),('B4','MITA_S4'),
         ('C','IN_LAB1'),('D','IN_KORIDOR'),('E','IN_NLOS1'),('F','IN_NLOS2')]
 OUT = [s for l, s in SESS if l[0] in 'AB']; IN = [s for l, s in SESS if l[0] in 'CDEF']
--- frozen/compute_entropy.py
+++ code/analysis/compute_entropy.py
@@ -38,7 +38,7 @@
 # SP 800-90B 3.1.2/6.3: jalur non-IID butuh >= 1.000.000 sampel berurutan.
 NONIID_MIN_SAMPLES = 1_000_000
 TOOL = "ea_non_iid"
-VENDORED_TOOL = f"{H.BASE}/tools/SP800-90B_EntropyAssessment/cpp/{TOOL}"
+VENDORED_TOOL = os.environ.get("EA_NON_IID") or f"{H.BASE}/tools/SP800-90B_EntropyAssessment/cpp/{TOOL}"  # NIST SP 800-90B tool, not shipped
 SYMBOL_COLS = ("symbol", "ro_symbol", "ro", "value", "rank", "sym")
 HCAP_COL = "hcap_signal_dbm"
 PIN_BITS = 256          # panjang PIN per ronde ETRCP (alice_groundtruth_PINs.PIN_length)
--- frozen/compute_entropy_raw.py
+++ code/analysis/compute_entropy_raw.py
@@ -8,9 +8,9 @@
 Keluaran: hasil/entropy_90b_raw.csv
 """
 import csv, os, sys, subprocess, collections, re
-BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
+import analysis_root as _AR; BASE = _AR.ROOT
 sys.path.insert(0, BASE)
-TOOL = f"{BASE}/tools/SP800-90B_EntropyAssessment/cpp/ea_non_iid"
+TOOL = os.environ.get("EA_NON_IID") or f"{BASE}/tools/SP800-90B_EntropyAssessment/cpp/ea_non_iid"  # NIST SP 800-90B tool, not shipped
 OUTDIR = f"{BASE}/hasil/90b_input_raw"
 LEGIT = ["AULIA_S1","AULIA_S2","AULIA_S3","MITA_S1","MITA_S2","MITA_S3","MITA_S4",
          "IN_LAB1","IN_KORIDOR","IN_NLOS1","IN_NLOS2"]
@@ -19,7 +19,7 @@
 def files_for(scen):
     import run_pipeline_mr as P
     d = P.DATASETS[scen]
-    return d["alice_rssi"], d["bob_rssi"].replace(P.BOB_BASE, P.ALICE_BASE)
+    return d["alice_rssi"], d["bob_rssi"].replace(P.BOB_DATA_MAIN, P.ALICE_DATA_MAIN).replace(P.BOB_DATA_HOLDOUT, P.ALICE_DATA_HOLDOUT)
 
 
 def raw_values(path):
--- frozen/compute_reciprocity_paired.py
+++ code/analysis/compute_reciprocity_paired.py
@@ -82,7 +82,7 @@
 import numpy as np
 from scipy.stats import pearsonr
 
-BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # analisis/ -> IJIES/
+import analysis_root as _AR; BASE = _AR.ROOT  # project-shaped root, see analysis_root.py
 HARVEST = os.path.join(BASE, "hasil", "harvest")
 
 HCAP_BLOCK = 50          # samples per H-CAP block
--- frozen/compute_rho_eve_dedup.py
+++ code/analysis/compute_rho_eve_dedup.py
@@ -92,7 +92,7 @@
     pearson_truncated_ABANDONED_CONVENTION,
 )
 
-BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
+import analysis_root as _AR; BASE = _AR.ROOT
 
 SEQ_RE = re.compile(r'seq=(\d+)/')
 
--- frozen/e20_reciprocity_table.py
+++ code/analysis/e20_reciprocity_table.py
@@ -64,7 +64,7 @@
 import numpy as np
 from scipy.stats import pearsonr
 
-BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
+import analysis_root as _AR; BASE = _AR.ROOT
 BS = 50                 # H-CAP block size, hcap_alice.py:22
 TOL_S = 0.050           # outdoor join tolerance, align_hcap_blocks.py:22
 
@@ -223,7 +223,7 @@
     for label, key, eve_a, eve_b in SESSIONS:
         d = P.DATASETS[key]
         pa = d['alice_rssi']
-        pb = d['bob_rssi'].replace(P.BOB_BASE, P.ALICE_BASE)
+        pb = d['bob_rssi'].replace(P.BOB_DATA_MAIN, P.ALICE_DATA_MAIN).replace(P.BOB_DATA_HOLDOUT, P.ALICE_DATA_HOLDOUT)
         ka, va, kind = rows(pa)
         kb, vb, _ = rows(pb)
         ha = hcap_values(f"{BASE}/hasil/harvest/{key}/alice_hcap_output.csv")
@@ -267,7 +267,7 @@
     for label, key, eve_a, eve_b in SESSIONS:
         d = P.DATASETS[key]
         ka, va, kind = rows(d['alice_rssi'])
-        kb, vb, _ = rows(d['bob_rssi'].replace(P.BOB_BASE, P.ALICE_BASE))
+        kb, vb, _ = rows(d['bob_rssi'].replace(P.BOB_DATA_MAIN, P.ALICE_DATA_MAIN).replace(P.BOB_DATA_HOLDOUT, P.ALICE_DATA_HOLDOUT))
         kea, vea, _ = rows(f"{BASE}/{eve_a}")
         keb, veb, _ = rows(f"{BASE}/{eve_b}")
         u_ae, u_be = pearson_truncated(va, vea), pearson_truncated(vb, veb)
--- frozen/e28_rho_ae_conventions.py
+++ code/analysis/e28_rho_ae_conventions.py
@@ -83,7 +83,7 @@
     load_eve_outdoor,
 )
 
-BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
+import analysis_root as _AR; BASE = _AR.ROOT
 
 # The three numbers the E28 brief puts on the table. Reproduce or report the
 # gap; never tune toward them.
--- frozen/e39_simskg_tanpa_kanal.py
+++ code/analysis/e39_simskg_tanpa_kanal.py
@@ -27,12 +27,13 @@
   imitasi_nonseed  kanal sintetis, Pi SALAH (seed lain) -- kontrol butir 4
   identitas     tebak RO' = (1..M) tanpa matching apa pun -- kontrol termurah
 """
-import csv, math, sys, time
+import csv, math, os, sys, time
 from pathlib import Path
 import numpy as np
 
-BASE = Path(__file__).resolve().parents[1]
-NO2 = BASE.parent / 'No2' / 'files' / 'hcap_filtered'
+import analysis_root as _AR; BASE = Path(_AR.ROOT)
+# No2 (SIM-SKG) H-CAP-filtered traces; not shipped in this repository, see docs/CHANGES_FROM_FROZEN.md
+NO2 = Path(os.environ.get('ETRCP_NO2_HCAP_FILTERED') or BASE.parent / 'No2' / 'files' / 'hcap_filtered')
 OUT = BASE / 'hasil' / 'e39'; OUT.mkdir(parents=True, exist_ok=True)
 
 SESS = [('A1', 'AULIA_S1'), ('A2', 'AULIA_S2'), ('A3', 'AULIA_S3'),
--- frozen/e40_hcap_static.py
+++ code/analysis/e40_hcap_static.py
@@ -13,7 +13,7 @@
 import numpy as np
 from scipy.signal import butter, filtfilt, medfilt
 
-HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
+HERE = os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT = _AR.ROOT
 sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
 
 SIGMA_REF, T_LOW, T_HIGH, MARGIN, SEED, BLOCK = 6.0, 0.4, 1.6, 0.2, 42, 50
--- frozen/e41_varians_state.py
+++ code/analysis/e41_varians_state.py
@@ -11,7 +11,7 @@
 import csv, os, sys
 import numpy as np
 from scipy.signal import medfilt
-HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
+HERE = os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT = _AR.ROOT
 sys.path.insert(0, ROOT); sys.path.insert(0, HERE)
 import m4_gerbang_ro as RO
 import m4_gerbang_bob as BB
--- frozen/e42_hcap_disagreement_bin32.py
+++ code/analysis/e42_hcap_disagreement_bin32.py
@@ -10,7 +10,7 @@
 """
 import csv, glob, os, sys
 import numpy as np
-HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
+HERE=os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT=_AR.ROOT
 sys.path.insert(0,ROOT); sys.path.insert(0,HERE)
 from e40_hcap_static import hcap, load_raw, SESS, HARVEST, BLOCK, NAMES
 
--- frozen/fig_kurva_tangga_varian.py
+++ code/analysis/fig_kurva_tangga_varian.py
@@ -9,7 +9,7 @@
 Keluaran: hasil/jalurC/kurva_tangga_varian.csv, fig_VII1_kurva_tangga.{pdf,png}
 """
 import csv, glob, os, re, sys
-HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
+HERE = os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT = _AR.ROOT
 sys.path.insert(0, HERE); sys.path.insert(0, ROOT)
 import matplotlib; matplotlib.use('Agg')
 import matplotlib.pyplot as plt
--- frozen/harvest_common.py
+++ code/analysis/harvest_common.py
@@ -16,7 +16,7 @@
 
 import csv, glob, json, os, re, sys
 
-BASE    = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # analisis/ -> IJIES/
+import analysis_root as _AR; BASE = _AR.ROOT  # project-shaped root, see analysis_root.py
 HARVEST = os.environ.get("HARVEST_DIR", f"{BASE}/hasil/harvest")
 OUT     = f"{BASE}/hasil"
 
--- frozen/holdout/prep_data_holdout.py
+++ code/analysis/holdout/prep_data_holdout.py
@@ -15,9 +15,10 @@
 Menulis MANIFEST.csv (sha256 sumber dan keluaran).
 """
 import csv, hashlib, io, os, shutil, sys
-ROOT = '<ALICE_PROJECT>'
+import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
+ROOT = _AR.ROOT
 SRC = f'{ROOT}/revisi/skenariorevisi'
-DST = f'{ROOT}/data_holdout'
+DST = f'{ROOT}/data_holdout_rebuilt'   # frozen: {ROOT}/data_holdout; compare with data/holdout/
 SESS = {
     'HO_LAB1':    'LAB1-LOS-Statis-H1-26Sep',
     'HO_KORIDOR': 'Koridor-LOS-AliceMobile-H1-26Sep',
--- frozen/holdout/statistik_holdout.py
+++ code/analysis/holdout/statistik_holdout.py
@@ -19,7 +19,8 @@
 import numpy as np
 from scipy.stats import fisher_exact
 
-ROOT = '<ALICE_PROJECT>'
+import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
+ROOT = _AR.ROOT
 R = f'{ROOT}/hasil/holdout_20260929'
 sys.path.insert(0, ROOT); sys.path.insert(0, f'{ROOT}/analisis')
 import ETRCP_LE_Alice as A            # noqa: E402
--- frozen/m4_gerbang_bob.py
+++ code/analysis/m4_gerbang_bob.py
@@ -26,7 +26,7 @@
 import numpy as np
 import ascon
 
-BASE = Path(__file__).resolve().parent.parent
+import analysis_root as _AR; BASE = Path(_AR.ROOT)
 HARVEST = BASE / 'hasil' / 'harvest'
 
 BLOCK_SIZE = 50
--- frozen/m4_gerbang_ro.py
+++ code/analysis/m4_gerbang_ro.py
@@ -23,7 +23,7 @@
 from pathlib import Path
 import numpy as np
 
-BASE = Path(__file__).resolve().parent.parent
+import analysis_root as _AR; BASE = Path(_AR.ROOT)
 HARVEST = BASE / 'hasil' / 'harvest'
 
 BLOCK_SIZE = 50
--- frozen/perbaikan/r39_min_entropi_bersyarat.py
+++ code/analysis/perbaikan/r39_min_entropi_bersyarat.py
@@ -38,7 +38,8 @@
 from collections import Counter
 
 M = 8
-ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
+import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
+ROOT = _AR.ROOT
 
 
 # ---------------------------------------------------------------- statistik
--- frozen/r2/t1_inventaris.sh
+++ code/analysis/r2/t1_inventaris.sh
@@ -2,7 +2,7 @@
 # R1-3 / R2-2: cetak ulang baris sumber setiap konfigurasi yang pernah dicoba pada data kampanye pertama.
 # Tabel di revisi/DRAF_ANALISIS_TAMBAHAN.md §1 disusun dari keluaran ini; tidak ada angka ditulis tangan.
 # Pakai: bash hasil/analisis_r2/t1_inventaris.sh > hasil/analisis_r2/t1_keluaran.txt
-cd <ALICE_PROJECT>
+cd "$(python3 "$(dirname "$0")/../analysis_root.py")" || exit 1   # project-shaped root, see code/analysis/analysis_root.py
 echo "### (1) Sebelas entri P236 = baris agregat hasil/jalurC/kurva_tangga_varian.csv (analisis/fig_kurva_tangga_varian.py)"
 tail -n 11 hasil/jalurC/kurva_tangga_varian.csv
 echo; echo "### (2) E36 bagian 2, delapan varian replika (hasil/e36/keluaran_varian.txt; baris sah = dua pertama, Eve = dua berikut)"
--- frozen/r2/t2_cluster_bootstrap.py
+++ code/analysis/r2/t2_cluster_bootstrap.py
@@ -19,7 +19,8 @@
 import numpy as np
 from scipy.stats import beta, norm
 
-ROOT = '<ALICE_PROJECT>'
+import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
+ROOT = _AR.ROOT
 OUT = f'{ROOT}/hasil/analisis_r2'
 LAB = [('A1', 'AULIA_S1'), ('A2', 'AULIA_S2'), ('A3', 'AULIA_S3'), ('B1', 'MITA_S1'), ('B2', 'MITA_S2'),
        ('B3', 'MITA_S3'), ('B4', 'MITA_S4'), ('C', 'IN_LAB1'), ('D', 'IN_KORIDOR'), ('E', 'IN_NLOS1'), ('F', 'IN_NLOS2')]
--- frozen/r2/t3_anggaran_kerja.py
+++ code/analysis/r2/t3_anggaran_kerja.py
@@ -18,7 +18,8 @@
 from pathlib import Path
 import numpy as np
 
-ROOT = Path('<ALICE_PROJECT>')
+import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
+ROOT = Path(_AR.ROOT)
 sys.path.insert(0, str(ROOT / 'analisis'))
 import ablasi_dither_layer1 as X   # noqa: E402  (menyetel HARVEST ke harvest_pra_ablasi_20260828)
 A, B = X.A, X.B
--- frozen/r2/t3b_enumerasi_mean32x.py
+++ code/analysis/r2/t3b_enumerasi_mean32x.py
@@ -10,7 +10,8 @@
 """
 import csv, glob, math, re, statistics as st
 
-ROOT = '<ALICE_PROJECT>'
+import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
+ROOT = _AR.ROOT
 SPACE = math.factorial(8) ** 2
 OK = lambda r: r == 'HASH_VERIFIED' or r.startswith('CORRECTED')
 
@@ -44,7 +45,7 @@
 rate33 = sum(r['tried'] for r in fr) / sum(r['secs'] for r in fr)
 o51 = []
 for i in range(4):
-    for ln in open(f'{ROOT}/analisis/serangan/r51_{i}.out'):
+    for ln in open(f'{ROOT}/hasil/r51_r52/r51_{i}.out'):
         p = ln.split('\t')
         if len(p) >= 8 and p[0] != 'sess':
             o51.append((int(p[4]), float(p[5])))
--- frozen/r2/t4_minentropi_per_strategi.py
+++ code/analysis/r2/t4_minentropi_per_strategi.py
@@ -24,7 +24,8 @@
 import numpy as np
 from scipy.stats import beta
 
-ROOT = '<ALICE_PROJECT>'
+import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
+ROOT = _AR.ROOT
 HV = f'{ROOT}/hasil/harvest_pra_ablasi_20260828'
 HP = f'{ROOT}/hasil/harvest.prev'
 LAB = {'AULIA_S1': 'A1', 'AULIA_S2': 'A2', 'AULIA_S3': 'A3', 'MITA_S1': 'B1', 'MITA_S2': 'B2', 'MITA_S3': 'B3',
--- frozen/r2/t5_sisa_klaster.py
+++ code/analysis/r2/t5_sisa_klaster.py
@@ -10,7 +10,8 @@
 import csv, glob, re, statistics as st
 import numpy as np
 
-ROOT = '<ALICE_PROJECT>'
+import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import analysis_root as _AR
+ROOT = _AR.ROOT
 LAB = [('A1', 'AULIA_S1'), ('A2', 'AULIA_S2'), ('A3', 'AULIA_S3'), ('B1', 'MITA_S1'), ('B2', 'MITA_S2'),
        ('B3', 'MITA_S3'), ('B4', 'MITA_S4'), ('C', 'IN_LAB1'), ('D', 'IN_KORIDOR'), ('E', 'IN_NLOS1'), ('F', 'IN_NLOS2')]
 OK = lambda r: r == 'HASH_VERIFIED' or r.startswith('CORRECTED')
--- frozen/r35_reliabilitas_butir5.py
+++ code/analysis/r35_reliabilitas_butir5.py
@@ -33,7 +33,7 @@
 import math
 import os
 
-BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
+import analysis_root as _AR; BASE = _AR.ROOT
 HARVEST = f"{BASE}/hasil/harvest.prev"
 
 LEGIT = ["AULIA_S1", "AULIA_S2", "AULIA_S3",
--- frozen/r44_falseaccept_butir5.py
+++ code/analysis/r44_falseaccept_butir5.py
@@ -14,7 +14,8 @@
 """
 import csv, os, math, sys
 
-BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
+import analysis_root as _AR
+BASE = os.path.join(_AR.ROOT,
                     "hasil", "harvest.prev")
 
 
--- frozen/r45_resiprositas_mac_butir6.py
+++ code/analysis/r45_resiprositas_mac_butir6.py
@@ -27,7 +27,7 @@
 """
 import csv, os, glob, math, statistics
 
-BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
+import analysis_root as _AR; BASE = _AR.ROOT
 IN = os.path.join(BASE, "files", "indoor")
 
 # Diverifikasi lewat rentang frame.time_epoch lawan PROBING_TIMES di
--- frozen/r45_resiprositas_mac_holdout.py
+++ code/analysis/r45_resiprositas_mac_holdout.py
@@ -33,7 +33,7 @@
 """
 import csv, os, glob, math, statistics
 
-BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
+import analysis_root as _AR; BASE = _AR.ROOT
 IN = os.path.join(BASE, "data_holdout")
 
 # Diverifikasi lewat rentang frame.time_epoch lawan PROBING_TIMES di
--- frozen/r49_biaya_kunci_sesi.py
+++ code/analysis/r49_biaya_kunci_sesi.py
@@ -22,7 +22,8 @@
 """
 import re, math, os, collections
 
-SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
+import analysis_root as _AR
+SRC = os.path.join(_AR.ROOT,
                    "dokumen", "temuan", "R33_hasil.md")
 BUDGET_LOG2 = 26.6          # anggaran 10^8 kandidat
 
--- frozen/r51_enumerasi_tuntas.py
+++ code/analysis/r51_enumerasi_tuntas.py
@@ -59,7 +59,8 @@
 
 # ---------- muat target ----------
 tgt = {}
-with open("targets_r33.tsv") as f:
+import analysis_root as _AR  # frozen: targets_r33.tsv in the working directory
+with open(os.path.join(_AR.ROOT, "hasil", "r33", "targets_r33.tsv")) as f:
     n = int(f.readline().strip())
     for line in f:
         p = line.rstrip("\n").split("\t")
@@ -71,7 +72,7 @@
 
 # ---------- muat hasil R33 terukur ----------
 meas = {}
-md = "../../dokumen/temuan/R33_hasil.md"
+md = os.path.join(_AR.ROOT, "dokumen", "temuan", "R33_hasil.md")  # frozen: ../../dokumen/temuan/R33_hasil.md
 for line in open(md):
     m = re.match(r"\|\s*([A-Z_0-9]+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\S+)\s*\|\s*([\d,]+)\s*\|", line)
     if m:
--- frozen/r52_eve_selaras_asli_holdout.py
+++ code/analysis/r52_eve_selaras_asli_holdout.py
@@ -21,7 +21,7 @@
 """
 import csv, json, os, sys
 import numpy as np
-HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
+HERE=os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT=_AR.ROOT
 sys.path.insert(0,ROOT); sys.path.insert(0,HERE)
 import ETRCP_LE_Alice as A
 import m4_gerbang_bob as B
--- frozen/r55_eve_selaras_v3.py
+++ code/analysis/r55_eve_selaras_v3.py
@@ -22,7 +22,7 @@
 """
 import csv, os, sys
 import numpy as np
-HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
+HERE=os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT=_AR.ROOT
 sys.path.insert(0,ROOT); sys.path.insert(0,HERE)
 import ETRCP_LE_Alice as A
 import m4_gerbang_bob as B
--- frozen/serangan/gen_targets.py
+++ code/analysis/serangan/gen_targets.py
@@ -90,4 +90,4 @@
 
 
 if __name__ == '__main__':
-    main(sys.argv[1] if len(sys.argv) > 1 else '/tmp/<session>/targets.tsv')
+    main(sys.argv[1] if len(sys.argv) > 1 else 'targets.tsv')
--- frozen/serangan/parse_r33.py
+++ code/analysis/serangan/parse_r33.py
@@ -2,7 +2,7 @@
 """R33 — olah keluaran enumerate (r33_full.tsv) jadi dokumen hasil markdown.
 
 Dipanggil pengawas begitu proses enumerate (PID) selesai, atau manual:
-  python3 parse_r33.py /tmp/<session>/r33_full.tsv dokumen/temuan/R33_hasil.md
+  python3 parse_r33.py r33_full.tsv dokumen/temuan/R33_hasil.md
 
 Nol Bob, nol files/. Baca satu TSV, tulis satu markdown.
 """
@@ -96,6 +96,6 @@
 
 
 if __name__ == '__main__':
-    tsv = sys.argv[1] if len(sys.argv) > 1 else '/tmp/<session>/r33_full.tsv'
+    tsv = sys.argv[1] if len(sys.argv) > 1 else 'r33_full.tsv'
     out = sys.argv[2] if len(sys.argv) > 2 else 'dokumen/temuan/R33_hasil.md'
     main(tsv, out)
```

### 7.3 Baseline replicas (`code/baselines/`)

```diff
--- frozen/keycome_diagnostic.py
+++ code/baselines/keycome_diagnostic.py
@@ -41,7 +41,8 @@
 sys.path.insert(0, HERE)
 import keycome_replica as K  # noqa: E402
 
-LOGDIR = os.path.join(os.path.dirname(HERE), "logs", "baseline_paramiko")
+import baselines_paths as BP
+LOGDIR = BP.LOGDIR   # frozen: hasil/logs/baseline_paramiko
 
 VARIANTS = {
     "V0_live":        dict(ma=150, mode="same",  use_pi=True),
--- frozen/keycome_replica.py
+++ code/baselines/keycome_replica.py
@@ -29,8 +29,8 @@
 from scipy.signal import medfilt
 from scipy.ndimage import uniform_filter1d
 
-PTM = "<ALICE_PTM>"
-INPUT_DIR = f"{PTM}/No3/files/hcap_filtered"      # masukan run hidup (dibaca saja)
+import baselines_paths as BP
+INPUT_DIR = BP.HCAP_FILTERED   # frozen: PTM/No3/files/hcap_filtered      # masukan run hidup (dibaca saja)
 
 MA_WINDOW = 150            # [PILIHAN KAMI] paper [5] tidak memuat smoothing
 PI_SEED = 42               # [PILIHAN KAMI] paper: "a random seed" dibagi lewat probe packet
--- frozen/No1/no1_diagnostic.py
+++ code/baselines/No1/no1_diagnostic.py
@@ -43,7 +43,8 @@
 sys.path.insert(0, HERE)
 import no1_replica as R  # noqa: E402
 
-IJIES = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
+sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import baselines_paths as BP
+IJIES = BP.IJIES   # frozen: the IJIES project directory
 LIVE_CSV = os.path.join(IJIES, "hasil", "baseline_paramiko.csv")
 FILES = os.path.join(IJIES, "files")
 EVE = {
--- frozen/No1/no1_replica.py
+++ code/baselines/No1/no1_replica.py
@@ -23,9 +23,9 @@
 import numpy as np
 import pandas as pd
 
-PTM = "<ALICE_PTM>"
-NO1 = f"{PTM}/No1"
-INPUT_DIR = f"{NO1}/files/hcap_filtered"
+sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import baselines_paths as BP
+NO1 = BP.NO1_ORIG              # frozen: PTM/No1 (the four imported modules are shipped in No1/orig/)
+INPUT_DIR = BP.HCAP_FILTERED   # frozen: PTM/No1/files/hcap_filtered
 
 SESSIONS = ["AULIA_S1", "AULIA_S2", "AULIA_S3", "MITA_S1", "MITA_S2", "MITA_S3",
             "MITA_S4", "IN_LAB1", "IN_KORIDOR", "IN_NLOS1", "IN_NLOS2"]
--- frozen/No2/simskg_r2.py
+++ code/baselines/No2/simskg_r2.py
@@ -42,9 +42,10 @@
 from scipy.stats import poisson
 
 HERE = Path(__file__).resolve().parent
-IJIES = HERE.parents[2]
+sys.path.insert(0, str(HERE.parent)); import baselines_paths as BP
+IJIES = Path(BP.IJIES)            # frozen: HERE.parents[2]
 FILES = IJIES / 'files'
-NO2F = IJIES.parent / 'No2' / 'files' / 'hcap_filtered'
+NO2F = Path(BP.HCAP_FILTERED)     # frozen: PTM/No2/files/hcap_filtered
 OUT = HERE / 'keluaran'
 
 SESS = ['AULIA_S1', 'AULIA_S2', 'AULIA_S3', 'MITA_S1', 'MITA_S2', 'MITA_S3', 'MITA_S4',
--- frozen/No3/keycome_no3.py
+++ code/baselines/No3/keycome_no3.py
@@ -52,9 +52,9 @@
 from scipy.signal import medfilt
 
 HERE = os.path.dirname(os.path.abspath(__file__))
-PTM = "<ALICE_PTM>"
-INPUT_DIR = f"{PTM}/No3/files/hcap_filtered"
-LOGDIR = f"{PTM}/IJIES/hasil/logs/baseline_paramiko"
+import sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import baselines_paths as BP
+INPUT_DIR = BP.HCAP_FILTERED   # frozen: PTM/No3/files/hcap_filtered
+LOGDIR = BP.LOGDIR             # frozen: PTM/IJIES/hasil/logs/baseline_paramiko
 
 SESSIONS = ["AULIA_S1", "AULIA_S2", "AULIA_S3", "MITA_S1", "MITA_S2", "MITA_S3", "MITA_S4",
             "IN_LAB1", "IN_KORIDOR", "IN_NLOS1", "IN_NLOS2"]
@@ -344,7 +344,7 @@
 def selftest():
     """Satu pemeriksaan: artefak run hidup terakhir (No3/output, IN_NLOS2_hcap) direproduksi byte demi byte
     dan rho log direproduksi; lalu dekapsulasi pada b_A hidup memulihkan kunci hidup."""
-    O = f"{PTM}/No3/output/"
+    O = BP.NO3_OUTPUT + "/"    # frozen: PTM/No3/output/ (one live No3 run; not shipped)
     a = pd.read_csv(f"{INPUT_DIR}/IN_NLOS2_hcap_alice.csv")["wlan_radio.signal_dbm"].values.astype(float)
     b = pd.read_csv(f"{INPUT_DIR}/IN_NLOS2_hcap_bob.csv")["wlan_radio.signal_dbm"].values.astype(float)
     SA = pd.read_csv(O + "01_Alice_Adjusted_RSSI.csv")["adjusted_rssi"].values
--- frozen/No4/no4_diagnostic.py
+++ code/baselines/No4/no4_diagnostic.py
@@ -38,7 +38,8 @@
 sys.path.insert(0, HERE)
 import no4_replica as R  # noqa: E402
 
-IJIES = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
+sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import baselines_paths as BP
+IJIES = BP.IJIES   # frozen: the IJIES project directory
 LIVE_CSV = os.path.join(IJIES, "hasil", "baseline_paramiko.csv")
 FILES = os.path.join(IJIES, "files")
 EVE = {
--- frozen/No4/no4_replica.py
+++ code/baselines/No4/no4_replica.py
@@ -25,9 +25,8 @@
 import numpy as np
 import pandas as pd
 
-PTM = "<ALICE_PTM>"
-NO4 = f"{PTM}/No4"
-INPUT_DIR = f"{NO4}/files/hcap_filtered"
+import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import baselines_paths as BP
+INPUT_DIR = BP.HCAP_FILTERED   # frozen: PTM/No4/files/hcap_filtered
 
 SESSIONS = ["AULIA_S1", "AULIA_S2", "AULIA_S3", "MITA_S1", "MITA_S2", "MITA_S3",
             "MITA_S4", "IN_LAB1", "IN_KORIDOR", "IN_NLOS1", "IN_NLOS2"]
```
