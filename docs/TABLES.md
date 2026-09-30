# Where every table and headline number comes from

For each table of the manuscript, and for the numbers quoted in the abstract and in
Sections 5, 6, 7.3, 7.7.5 and 7.9, this page names the script that computes it, the
data it reads, the archived output that holds the number, and the command that
regenerates it.

Conventions:
- Paths are relative to the repository root, and every command is run from there.
  `data/main/` holds the main campaigns, `data/holdout/` the hold-out campaign,
  `results/` every archived run and analysis output.
- Scripts: `code/analysis/` (the t1–t5 analyses in `code/analysis/r2/`, the hold-out
  statistics in `code/analysis/holdout/`, the enumerator in `code/analysis/serangan/`)
  and `code/baselines/` (the reimplementations of Section 7.9). Copies of some of these
  scripts also sit next to their outputs in `results/` as part of the archive; their root
  paths are placeholders, so run the versions in `code/`.
- An analysis script never writes into `results/`. On first use
  `code/analysis/analysis_root.py` builds `work/analysis_root/`, a working directory with
  the layout the scripts were written for (the traces linked from `data/`, a copy of
  `results/` as `hasil/`), and every output lands there. Compare a re-run with
  `diff -r results work/analysis_root/hasil`. Path changes made for release, and which
  scripts were re-run before release, are listed in `docs/CHANGES_FROM_FROZEN.md`,
  sections 5 and 6.
- Pipeline runs need two machines; how to set them up and how to re-run the pipeline
  is in `docs/REPRODUCE.md`. The analysis scripts below need only one machine: they
  read the archived per-round artefacts and the CSV traces.
- Scripts that read "the harvest" read the per-round artefacts of the original
  configuration, archived in `results/harvest_pra_ablasi_20260828/` (set `ETRCP_HARVEST`
  to point them at a harvest from your own pipeline run). Scripts for the configuration
  of Section 7.7 read `results/bagian4/harvest_mean32x/`.
- Session labels: A1–A3, B1–B4 outdoor; C–F indoor. `docs/DATA_DICTIONARY.md` maps
  them to file and pipeline names.
- "Analytic" means the number follows from the construction and needs no data.
- "Source not verified" marks a number whose producing script or output file could not
  be pinned down when this page was written. It is listed rather than guessed.
- A number that depends on a random PIN (keys, payloads, KGR timing) changes on every
  pipeline run. Every other per-round quantity reproduces exactly; see
  `docs/REPRODUCE.md` for the columns that are compared.

## Tables

### Table 1: related schemes, shared inputs, whether the agreement source was tested

A reading of the cited papers; no data or script. The row "This work" summarises
Sections 5 and 7, whose numbers are traced below (Tables 7, 8 and 10).

### Table 2: H-CAP and dither parameters

Constants of the code, no data. Where they are set:

| Parameter | Value | Location |
|---|---|---|
| N (block), σ²_ref, T_L, T_H, m | 50, 6.0, 0.4, 1.6, 0.2 | `code/pipeline/hcap_alice.py` (`BLOCK_SIZE`, `SHARED_SIGMA_REF`, `T_LOW`, `T_HIGH`, `MARGIN`) |
| median filter, dynamic filter | kernel 3; `butter(2, 0.2)` with `filtfilt` | `code/pipeline/hcap_alice.py` |
| Π_b seed | 42 | `code/pipeline/hcap_alice.py` (`SHARED_SEED`) |
| c_NP (Layer-1 multiplier) | 137, `RandomState(c_NP + b)` | `code/pipeline/ETRCP_LE_Alice.py` (`NP_CONST`, `noise_perturbation`) |
| σ_ch | SHA-256 of the first 10 valid samples (float32, little-endian), bytes [0:4] | `code/pipeline/MR_ETRCP_SC_Alice.py` (seed derivation) |

Bob's copies of the same constants are in `ETRCP_LE_Bob.py` and `MR_ETRCP_SC_Bob.py`;
Bob's H-CAP script is generated from a template inside `run_pipeline_mr.py`.

### Table 3: per-session outcome, original configuration

| Column | Script | Reads | Archived output |
|---|---|---|---|
| Acc. blk, M/R | `code/analysis/compute_yield.py` | `results/harvest_pra_ablasi_20260828/*/{alice_hcap_statelog,alice_groundtruth_PINs,bob_decapsulation_results}.csv` | `results/yield_stats.csv` |
| Probe (s), Pool (bit), Pool (b/s), Deliv. (b/s), outdoor/indoor means; execution time 5.48 ± 0.63 s and 21.16 ± 2.49 s (Section 4) | `code/analysis/c6_tabel.py` | the run log of the reported sweep, `results/sweep_final_20260825.log`. The script also tabulates the live baseline runs from `hasil/baseline_paramiko.csv`, which is not included, so it does not run from this repository alone. | `results/c6_tabel_keluaran.txt` |
| PIN frac. | arithmetic: M × 256 / Pool | Table 3 itself | – |

```bash
python3 code/analysis/compute_yield.py
python3 code/analysis/c6_tabel.py
```

### Table 4: Layer-1, Layer-2 and key-derivation parameters

Constants of the code, no data: `AMP_QUANTUM`, `TV_QUANTUM`, `FUZZY_AMP_THRESHOLD`,
`FUZZY_TV_THRESHOLD`, `PIN_LENGTH`, `derive_shuffle_pattern` (π, SHAKE-256) and the
`|PINMASK|v1` mask in `code/pipeline/ETRCP_LE_Alice.py`; the per-profile scales,
quanta and merge thresholds (`'aulia'` = profile A, `'mita'` = profile M) in
`code/pipeline/MR_ETRCP_SC_Alice.py`; T_max (`SAFETY_NET_MAX_ATTEMPTS`, 500 for profile
A and 100 for profile M) in `code/pipeline/ETRCP_LE_Bob.py`. Which sessions use which
profile is set in `code/pipeline/run_pipeline_mr.py` (`INDOOR_PROFILE` and the dataset
table).

### Table 5: conditional min-entropy of the rank strings

- Script: `code/analysis/r2/t4_minentropi_per_strategi.py` (a re-implementation of
  `code/analysis/perbaikan/r39_min_entropi_bersyarat.py` that also reports the
  cluster-aware bounds).
- Reads: Alice's rank strings (`RO1`, `RO2` in `alice_groundtruth_PINs.csv`) of the 22
  scenarios in `results/harvest_pra_ablasi_20260828/`; the eavesdropper rows use the
  `*_EVE_*` scenarios. Before computing, the script checks that these rank strings are
  identical to those of the earlier harvest snapshot the table was first computed on
  (`results/harvest.prev/`).
- Output: `results/analisis_r2/t4_keluaran.txt` (the script's standard output), `t4_per_sesi.csv`.

```bash
python3 code/analysis/r2/t4_minentropi_per_strategi.py > work/t4_keluaran.txt
diff work/t4_keluaran.txt results/analisis_r2/t4_keluaran.txt
```

### Table 6: paired Pearson coefficients

| Column | Script | Output |
|---|---|---|
| ρ_AB (paired; outdoor by relative capture time within 50 ms, indoor by `icmp.seq`) | `code/analysis/e20_reciprocity_table.py` | printed to stdout |
| ρ_AE, ρ_BE (same pairing and de-duplication rules) | `code/analysis/e28_rho_ae_conventions.py` (`--csv` for machine-readable output) | printed to stdout |
| ρ_AB^MAC (indoor, `icmp.seq`, retries excluded, first occurrence per side) | `code/analysis/r45_resiprositas_mac_butir6.py` | printed; the hold-out re-run of this script on the main indoor data is `results/holdout_20260929/r45_mac_lama_indoor.txt` |

All three read `data/main/` (raw traces) and, for post-H-CAP values, the harvest.
`e20_reciprocity_table.py` also checks itself against the earlier unpaired values in
`reciprocity_stats*.csv`, which are not included (see the end of this page).

```bash
python3 code/analysis/e20_reciprocity_table.py
python3 code/analysis/e28_rho_ae_conventions.py --csv
python3 code/analysis/r45_resiprositas_mac_butir6.py
```

### Table 7: decapsulator recovery

Upper panel, conditions (a)–(d):
- Script: `code/analysis/e40_hcap_static.py`. `gerbang` first checks that its offline
  H-CAP replica reproduces the archived H-CAP output and state logs of all 22 scenarios;
  `empat` then runs the four conditions.
- Reads: `data/main/` and `results/harvest_pra_ablasi_20260828/`.
- Output: `results/e40/empat_kondisi.txt` (per-session breakdown included).
- The Layer-1 ablation alone (rows a and b), with the Cayley-distance histograms quoted
  in Section 7.2 (median 3 → 6, share at d ≥ 3 60.8% → 87.3%), is also produced by
  `code/analysis/ablasi_dither_layer1.py`, output `results/ablasi_dither_layer1/keluaran_skrip.txt`.

```bash
python3 code/analysis/e40_hcap_static.py gerbang
python3 code/analysis/e40_hcap_static.py empat
```

Lower panel, inputs against Alice's live payloads:

| Rows | Script | Output |
|---|---|---|
| identity permutation, constant −50 dBm, best of six levels, six levels on Eve payloads | `code/analysis/e35_penentu_ro.py` | `results/e35/legit_rounds.csv` (514 legitimate rounds) and `results/e35/eve_rounds.csv` (626 eavesdropper rounds): one row per round with the distance and outcome of every input |
| Bob, own trace; Eve, own trace | `code/analysis/e36_seed_pengali.py` (variant `hidup_137`, the live configuration) | `results/e36/keluaran_varian.txt` |
| random permutation, d̄ = 10.56 | analytic: expected Cayley distance between two independent uniform permutations of 8 elements, 2(8 − H₈) | – |

The counts of Section 7.3 and of the eavesdropper re-reading are sums over these two
CSVs: Eve's 45 of 626 rounds are the rows of `eve_rounds.csv` with `bob_ok` = 1 (in that
file the receiver is Eve), 44 of them also recovered by a channel-free input; the −50 dBm
guess against Eve's own trace compares `d_const_-50` with `d_rx` on the 478 rows where
both are defined (closer on 212, equal on 144, worse on 122).

The session-level differences quoted in Section 7.3 (indoor −26.0 points, 95% interval
[−37.6, −12.0]; outdoor +4.3, [−11.7, +21.8]) are in `results/analisis_r2/t2_keluaran.txt`,
from `code/analysis/r2/t2_cluster_bootstrap.py` (sessions resampled within
campaign, 10,000 replicates, seed 20260929).

```bash
python3 code/analysis/e35_penentu_ro.py
python3 code/analysis/e36_seed_pengali.py
python3 code/analysis/r2/t2_cluster_bootstrap.py > work/t2_keluaran.txt
```

### Table 8: search work per round

- Scripts: `code/analysis/r2/t3_anggaran_kerja.py` (candidate-test counts and times
  of Bob, the identity control and the no-channel attackers, re-run without pruning;
  about 13 minutes), `code/analysis/r2/t3b_enumerasi_mean32x.py` (enumeration rows and
  Bob under the configuration of Section 7.7), `code/analysis/r2/t2_cluster_bootstrap.py`
  (success rates and intervals). Their outputs are their standard output.
- Reads: `results/e35/legit_rounds.csv`, the two harvests, and the per-round enumeration
  counts described under Section 5 below.
- Outputs: `results/analisis_r2/t3_keluaran.txt`, `t3_ronde.csv`, `t3b_keluaran.txt`,
  `t2_keluaran.txt`.
- Candidate counts per input (213 in Scenario A, 101 elsewhere; 2^30.6 = (8!)² for the
  enumerator) are analytic.

### Table 9: blocks that entered a round, by attacker outcome

- Script: `code/analysis/e41_varians_state.py` (`kumpul` writes one row per block,
  `analisis` computes the splits).
- Reads: `data/main/`, `results/harvest_pra_ablasi_20260828/`, `results/e35/legit_rounds.csv`.
- Outputs: `results/e41/blok.csv`; variance medians and p10–p90 in
  `results/e41/analisis.txt`; the multiplier-to-channel ratio in `results/e41/dominasi.txt`.
- The within-class gradient of Section 7.4 (86.0% against 76.1% in STATIC, and so on) is
  in `results/e41/analisis.txt`. The per-session split quoted in Section 7.4 is in
  `results/analisis_r2/t5_keluaran.txt`, part (c), from `code/analysis/r2/t5_sisa_klaster.py`.

```bash
python3 code/analysis/e41_varians_state.py kumpul
python3 code/analysis/e41_varians_state.py analisis
```

### Table 10: multiplier variants on the replica

- Script: `code/analysis/e36_seed_pengali.py`.
- Reads: `data/main/`, the harvest, and for the row "seeded from k_{i−1}" the previous
  session key of each scenario from the session-state files (`<scenario>_k.json`,
  field `prev_k_final_hex`).
- Output: `results/e36/keluaran_varian.txt` (one block per variant, outdoor and indoor);
  the block-mean row at live bins is also in `results/e36/fitur_alternatif.txt` from
  `code/analysis/e36_fitur_alternatif.py`.
- The "seeded from k_{i−1}" row depends on which session keys the state files held
  when the variant was run; the script reads them from the directory named by
  `ETRCP_SESSION_STATE`. Which of the released session-state snapshots
  (`results/*/pra/session_state/`) matches that run: source not verified. The other
  rows do not depend on session state.

### Table 11: round recovery against Cayley distance

- Script: `code/analysis/m4_kurva_recovery.py`. It uses Alice's rank strings from
  `alice_groundtruth_PINs.csv` and recomputes Bob's with
  `code/analysis/m4_gerbang_bob.py`, whose gate requires the recomputation to reproduce
  Bob's recorded outcome on all 514 rounds (`code/analysis/m4_gerbang_ro.py` gates
  Alice's side the same way).
- Reads: `results/harvest_pra_ablasi_20260828/`.
- Output: printed (about 25 s).
- The ten-configuration comparison of Section 7.6 is collected by
  `code/analysis/fig_kurva_tangga_varian.py` from `results/e36/keluaran_varian.txt`,
  `results/ablasi_dither_layer1/keluaran_skrip.txt`, `results/e37/keluaran.txt` and
  `results/bagian4/harvest_mean32x/`; output `results/jalurC/kurva_tangga_varian.csv`.

```bash
python3 code/analysis/m4_kurva_recovery.py
python3 code/analysis/fig_kurva_tangga_varian.py
```

### Table 12: configuration of Section 7.7, seven outdoor sessions

| Column | Source |
|---|---|
| R, R_B, M | `code/analysis/bagian4_ukur.py` over `results/bagian4/harvest_mean32x/` → `results/bagian4/ukur_sah_outdoor.txt`; also `results/analisis_r2/t2_keluaran.txt` (section "mean/bin-32") |
| L1 bits, Pre-PA, KDR, KGR, SP 800-22, Key | the live runs' console logs, `results/bagian4/gate/mean32x_{AULIA,MITA}_S*.log` |

The re-run under the frozen code (`results/rerun_r2_6_20260929/`, summary in its
`HASIL.md`) reproduces R, R_B and M round for round; KGR and keys differ by design.

```bash
python3 code/analysis/bagian4_ukur.py results/bagian4/harvest_mean32x/{AULIA,MITA}_S*
```

## Headline numbers

### Abstract and Introduction

| Number | Source |
|---|---|
| 221 of 420 indoor rounds (no-channel adversary) against the receiver's 112; 100 in common; outdoor 20 of 94 against 24, 3 in common; identity control 3 of 514 | `results/e35/legit_rounds.csv` (Table 7, lower panel) |
| Hold-out, original configuration: 136 of 529 outdoor against 43; 105 of 291 indoor against 44 | `results/holdout_20260929/e35_holdout/legit_rounds.csv` and `keluaran.txt`, from `code/analysis/e35_penentu_ro_holdout.py`; totals and intervals in `results/holdout_20260929/statistik_holdout.txt` |
| 7 of 14 reconstructable outdoor rounds (Section 7.7) | Table 12 |
| Hold-out, Section 7.7 configuration: receiver 9 of 81; identity, constant and Eve 4 each | `results/holdout_20260929/penyerang_mean32x.txt`, `ukur_sah_mean32x.txt`, `eve_rinci_mean32x.txt`, `statistik_holdout.txt` |
| 136 of 514 announced rounds recovered | `results/harvest_pra_ablasi_20260828/*/bob_decapsulation_results.csv`; counted by `code/analysis/r35_reliabilitas_butir5.py` |
| 28 of the 82 indoor rounds that built Bob's pool at in-range placements | Section 6.2.1 below |
| 30.6 bit per round | analytic: log₂((8!)²) |

### Section 3 and 4 figures that are measured

| Number | Source |
|---|---|
| 666 aligned H-CAP block pairs, 134 with different labels (0.2012) | `code/analysis/align_hcap_blocks.py` → `results/hcap_agreement_aligned.csv` (sum of `pairs` and `disagree`) |
| Rounds with a differently labelled block, both configurations (2 of 14, 20 of 61, 17 of 91, 66 of 420) | `code/analysis/e42_hcap_disagreement_bin32.py` → `results/e41/r13_bin32.txt` |
| Candidate counts 212 (β = 8) and 78 (β = 4) | analytic, from the candidate generator in `code/pipeline/ETRCP_LE_Bob.py` |
| Roughly 8 bit of input min-entropy of σ_ch | source not verified |
| 17,039 reciprocal events indoors, 18–36 ms median spacing | `code/analysis/r45_resiprositas_mac_butir6.py` |
| 23,253 reciprocal events outdoors on the hold-out, ρ_AB^MAC 0.871–0.996 | `code/analysis/r45_resiprositas_mac_holdout.py` → `results/holdout_20260929/r45_mac_holdout.txt` / `.csv` |
| Packet loss 1.07%, 0.40%, 0.27%, 0.73% (C–F) | the loss summary printed by `ping` at the sender, `data/main/indoor/*/Alice/*_alice_sender.ping.txt` |
| 36–52 beaconing BSSIDs, 80.2% of 93,657 frames from other networks | computed from the raw monitor captures, which are not released; not reproducible from this repository |

### Section 5

| Number | Source |
|---|---|
| Enumeration of all 78 announced rounds of the Section 7.7 configuration; 57 within 10⁸ candidate tests, median 2^19.7 over those 57; the other 21 at 2^28.1–2^30.58 | Enumerator `code/analysis/serangan/enumerate.c` (candidate order: pairs (RO1, RO2) by increasing Cayley distance between the two, lexicographic within a distance; stops at the first candidate whose unmasked PIN hashes to the commitment; a recovered PIN is checked against ground truth). Targets built by `code/analysis/serangan/gen_targets.py` from `results/bagian4/harvest_mean32x/`; results parsed by `code/analysis/serangan/parse_r33.py`. The index at which each of the 21 remaining rounds is found is computed without cryptography by `code/analysis/r51_enumerasi_tuntas.py` (validated on the 57) → `results/r51_r52/r51_enumerasi.txt`. Enumerator input: `results/r33/targets_r33.tsv`. Per-round candidate counts of all 78 rounds: `results/r33/R33_hasil.md` (written by `parse_r33.py`; the enumerator's raw TSV no longer exists, so this table is the most detailed surviving record). Summary in `results/analisis_r2/t3b_keluaran.txt`. Build: `gcc -O2 -o enumerate code/analysis/serangan/enumerate.c -lm -lcrypto`. |
| Whole-session key cost 2^14.0 … 2^27.2 in 7 of 11 sessions | `code/analysis/r49_biaya_kunci_sesi.py`, from the per-round counts in `results/r33/R33_hasil.md` |
| Table 5 values, "32 of 453, all in session F" | Table 5 |
| Adv bounds, 2^−128 terms, 512R + 392 bit | analytic |

### Section 6

| Number | Source |
|---|---|
| Admission 136/514 = 26.46%, session bootstrap [10.6, 41.2]%; abort 73.54% [58.8, 89.4]%; outdoor 25.5% [17.7, 35.4]%, indoor 26.7% [7.3, 43.6]% | `results/analisis_r2/t2_keluaran.txt` |
| 136 + 320 + 58 = 514 (admitted, attempted and failed, never attempted) | `code/analysis/r35_reliabilitas_butir5.py` |
| No false accept: 136 of 136 PINs identical, 0 of 34,816 Layer-1 bits; Clopper–Pearson 2.18 × 10⁻², 5.81 × 10⁻³, session level 23.8% | `code/analysis/r44_falseaccept_butir5.py`; bounds also in `results/analisis_r2/t5_keluaran.txt` (a) |
| 124,928 compared key bits | source not verified |
| 84 of 136 admitted through the swap search, 52 by direct inversion | `results/yield_stats.csv` (`l1_recov_direct`, `l1_recov_safetynet`) |
| Admitted at d ∈ {0,1,2}, rejected at 2–13; at d = 2, 22 admitted against 51 rejected | Table 11 script |
| Breakdown of the 51 rejected d = 2 rounds (45 / 5 / 1) and rank-sum separation 0.987 | source not verified |
| SP 800-90B min-entropy: raw median 0.961 bit/symbol, post-H-CAP 0.843; per-scale values | `code/analysis/compute_entropy_raw.py` and `code/analysis/compute_entropy.py` (both call NIST's SP 800-90B `ea_non_iid` tool, which is not included; point `EA_NON_IID` at a local build) → `results/entropy_90b_raw.csv`, `results/entropy_90b.csv` |
| SP 800-22 rejections (B4 longest-runs p = 0.005033, D runs test) | the console logs of the reported sweep; the five B4 reruns: source not verified |
| Eve at the six in-range placements: 47 of 350 rounds, 28 of them Bob's (28 of his 82 indoor rounds); 118 rounds not evaluable; 3 of 94 outdoor counting the compressed placements | `code/analysis/r55_eve_selaras_v3.py` → `results/r51_r52/r55_out.txt` (rows A1–A3, D, E, F for the in-range placements) |
| Transcript 3,464 to 67,464 bit per session | arithmetic: 512R + 392 with R from Table 3 |

### Section 7.3

Covered under Table 7. The level sensitivity (−16 dBm 22 rounds, −50 dBm 124,
−75 dBm 146 indoors) is in `results/e35/legit_rounds.csv` (`ok_grid_<level>` columns).

### Section 7.7.3 (indoor, Section 7.7 configuration)

| Number | Source |
|---|---|
| Bob 1 of 63, identity and constant 5, Eve 3 | `results/bagian4/penyerang_indoor.txt` (`code/analysis/bagian4_penyerang.py`), `results/bagian4/eve_rinci.txt` (`code/analysis/bagian4_eve_rinci.py`) |
| −6.3 points [−11.4, 0.0] and −3.2 points [−10.0, 0.0] | `results/analisis_r2/t5_keluaran.txt` (b) |
| Fisher p = 0.207 and 0.619 | recomputable from the counts (1/63 against 5/63 and 3/63) with any exact test, e.g. `scipy.stats.fisher_exact` |
| Mean Cayley distance 7.86 indoors, 2.86 outdoors | `results/bagian4/ukur_sah_indoor.txt`, `ukur_sah_outdoor.txt` |

### Section 7.7.5 (preregistered hold-out)

- Preregistration: `data/holdout/raw/CONFIG_FROZEN.md` and `CODE_FROZEN.md`, with
  their `.sha256` files. One lab address in `CODE_FROZEN.md` was redacted for release,
  so it no longer matches its frozen hash; `docs/DATA_NOTES.md` §3 records both hashes.
- Pipeline runs: `results/holdout_20260929/{orig,mean32x}/` (logs and harvests).
- Section 7.7 configuration, attackers: `code/analysis/bagian4_penyerang_holdout.py`
  (the main-campaign script with hold-out paths) →
  `results/holdout_20260929/penyerang_mean32x.txt`; per-round attacker detail
  `code/analysis/bagian4_eve_rinci_holdout.py` → `eve_rinci_mean32x.txt`; receiver
  distances `code/analysis/bagian4_ukur.py` → `ukur_sah_mean32x.txt`.
- Original configuration, no-channel adversary and multiplier ratio (about twelve
  times): `code/analysis/e35_penentu_ro_holdout.py` → `results/holdout_20260929/e35_holdout/`;
  Eve: `code/analysis/r52_eve_selaras_asli_holdout.py` → `r52_orig.txt`.
- All totals and session-bootstrap intervals (+5.8 points [−1.2, 13.5]; −17.6 points
  [−21.1, −15.3] outdoors; −21.0 points [−34.0, −14.3] indoors):
  `code/analysis/holdout/statistik_holdout.py` → `results/holdout_20260929/statistik_holdout.txt`.
- How the pipeline-ready hold-out files were built from the recorded sessions:
  `code/analysis/holdout/prep_data_holdout.py` (rebuilds them under
  `work/analysis_root/data_holdout_rebuilt/` for comparison with `data/holdout/`).
- The exploratory Eve analysis in the Alice direction (not preregistered):
  `results/holdout_20260929/eksploratori/`.

```bash
mkdir -p work
HOLDOUT_JSON=work/penyerang_mean32x.json \
  python3 code/analysis/bagian4_penyerang_holdout.py \
  results/holdout_20260929/mean32x/harvest_sfx/HO_{A1,A2,A3,B1,B2,B3,B4,LAB1,KORIDOR,NLOS1}_run1
python3 code/analysis/bagian4_eve_rinci_holdout.py
python3 code/analysis/e35_penentu_ro_holdout.py
HOLDOUT_JSON=work/r52_orig.json python3 code/analysis/r52_eve_selaras_asli_holdout.py
python3 code/analysis/holdout/statistik_holdout.py
HOLDOUT_CSV=work/r45_mac_holdout.csv python3 code/analysis/r45_resiprositas_mac_holdout.py
```

### Section 7.9 (third-party constructions)

The runnable reimplementations are in `code/baselines/`; their archived outputs (and an
archive copy of the scripts) are in `results/baseline_r2/`. Each runner first checks that
it reproduces the stored run of its scheme. The runners read the H-CAP-filtered traces
every baseline was run on from `data/baselines/hcap_filtered/` (override
`ETRCP_HCAP_FILTERED`); those 58 input files, the live baseline results and the live-run
logs are not included in this release, so the numbers below can be checked against the
archived outputs but not recomputed from this repository alone (see
`docs/CHANGES_FROM_FROZEN.md`, section 6). The live baseline automation and the Bob-side
baseline code are not included either.

| Scheme | Numbers | Runner | Output |
|---|---|---|---|
| MCQSG with Cascade [1] | channel attribution in 9 of 11 sessions; median difference −6.9 points [−12.3, −1.0] | `code/baselines/No1/no1_diagnostic.py --no-rank`, `no1_rank_outdoor.py`, then `code/baselines/ringkas_no1_no4.py` | `No1/no1_gerbang.csv`, `no1_per_sesi.csv`, `no1_transkrip_outdoor.csv`, `ringkas_no1_no4.csv` |
| SIM-SKG [6] | 8 of 1,579 rank positions outdoors, 8 of 4,910 indoors | `code/baselines/No2/simskg_r2.py` (`--uji` self-tests, `--sintetis`, then the full run, about 30 min) | `No2/keluaran/keluaran.txt`, `per_sesi.csv`, `sapuan_L.csv` |
| KeyCome [5] | 0 of 330 keys as published; 220 of 220 with the smoothing step; 840 of 1,320 and 36 of 55 to channel-free parties; 0 of 2,275 without the zero-padded edge | `code/baselines/No3/keycome_no3.py` (`--selftest`, then eight parallel session groups, about 25 min on 12 cores), `pf_sapuan_korelasi.py`, `ringkas_no3.py` | `No3/no3_gerbang.csv`, `no3_per_sesi.csv`, `no3_klaster.csv`, `no3_konstanta_per_level.csv`, `no3_mekanisme.csv`, `log/` |
| TRCP–BCH (controlled construction) | every party obtains Alice's key after decoding | `code/baselines/No4/no4_diagnostic.py` | `No4/no4_gerbang.csv`, `no4_per_sesi.csv` |
| SIM-SKG, earlier variant with a shared seed (controlled construction) | receiver and seed holder recover every key in 11 of 11 sessions | `code/analysis/e39_simskg_tanpa_kanal.py` (needs the SIM-SKG input traces, `ETRCP_NO2_HCAP_FILTERED`; not included) | `results/e39/keluaran.txt`, `per_sesi.csv` |

```bash
python3 code/baselines/No1/no1_diagnostic.py --no-rank
python3 code/baselines/No1/no1_rank_outdoor.py
python3 code/baselines/No4/no4_diagnostic.py
python3 code/baselines/ringkas_no1_no4.py
( cd code/baselines/No2 && python3 simskg_r2.py --uji && python3 simskg_r2.py )
( cd code/baselines/No3 && python3 keycome_no3.py --selftest )   # full run: see the header of keycome_no3.py
```

Only our reimplementations were tested, on our traces. None of these results says that
a published specification leaks.

## Inputs that are not in this repository

Every path above exists in this repository, with these exceptions, each named where it
is needed:

- the live baseline results `hasil/baseline_paramiko.csv` and the live baseline run logs
  (read by `code/analysis/c6_tabel.py` and the No3 scripts);
- the 58 H-CAP-filtered traces the baselines were run on (`data/baselines/hcap_filtered/`)
  and the SIM-SKG traces read by `e39_simskg_tanpa_kanal.py`;
- `reciprocity_stats.csv` and `reciprocity_stats_indoor.csv`, which
  `e20_reciprocity_table.py` reads only for its self-check against the unpaired values;
- NIST's SP 800-90B `ea_non_iid` tool;
- the raw `.pcapng` captures (see README).

Top-level files under `results/` (for example `results/yield_stats.csv`) and directories
not produced by a pipeline run (`results/ablasi_dither_layer1/`, `results/r33/`,
`results/r51_r52/`, `results/jalurC/`, `results/harvest.prev/`) are analysis outputs
copied from the authors' working directory under the same names; `docs/DATA_NOTES.md`
lists their provenance.
