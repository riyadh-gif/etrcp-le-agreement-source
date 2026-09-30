# Data dictionary

Column names, units and file layouts, read from the files in this repository. Paths
are relative to the repository root. Session labels follow the manuscript: A1–A3
(Scenario A, dual-mobile, outdoor), B1–B4 (Scenario B, mobile-static, outdoor), C–F
(indoor). In file and directory names these appear as `AULIA_S1..S3`, `MITA_S1..S4`,
`IN_LAB1` (C), `IN_KORIDOR` (D), `IN_NLOS1` (E), `IN_NLOS2` (F), and `HO_*` for the
hold-out sessions.

| Manuscript | Pipeline key | Raw folder |
|---|---|---|
| A1, A2, A3 | `AULIA_S1`, `AULIA_S2`, `AULIA_S3` | `data/main/RSSI_ITS_AULIA_preprocessed/` |
| B1, B2, B3, B4 | `MITA_S1` … `MITA_S4` | `data/main/RSSI_ITS_MITA_preprocessed/` |
| C | `IN_LAB1` | `data/main/indoor/LOS_LAB1/` |
| D | `IN_KORIDOR` | `data/main/indoor/LOS_Koridor/` |
| E | `IN_NLOS1` | `data/main/indoor/NLOS_1Tembok/` |
| F | `IN_NLOS2` | `data/main/indoor/NLOS_2Tembok/` |
| hold-out C, D, E | `HO_LAB1`, `HO_KORIDOR`, `HO_NLOS1` | `data/holdout/HO_*/`, originals in `data/holdout/raw/` |
| hold-out A1–A3, B1–B4 | `HO_A1` … `HO_B4` | same |

An `*_EVE_*` pipeline key (for example `AULIA_EVE_S1`, `IN_EVE_LAB1`, `HO_EVE_B1`) runs
the pipeline with the eavesdropper's two capture streams in place of Alice's and Bob's.
Its "key match" therefore compares two Eve streams with each other, not Eve with Alice.
The eavesdropper results in the manuscript come from the aligned analyses listed in
`docs/TABLES.md`, not from those runs.

## 1. Main outdoor campaign (Scenarios A and B)

### 1.1 Legitimate nodes: five-column export

Files: `data/main/RSSI_ITS_{AULIA,MITA}_preprocessed/{Alice,Bob}/*.csv`. One row per
captured frame that carries a signal reading; 1,071 to 1,211 rows per node and session.

| Column | Type | Meaning |
|---|---|---|
| `frame.number` | int | Frame number in the node's own capture |
| `frame.time` | text | Wall-clock capture time as printed by the capture tool, including a time-zone abbreviation. The two nodes' clocks share no reference (the two files of one session carry dates about two weeks and two time zones apart), so this column cannot be used to pair frames across nodes. |
| `ip.src`, `ip.dst` | text | Addresses on the isolated measurement link. Every row of one file has the same `ip.src`. |
| `wlan_radio.signal_dbm` | int, dBm | Received signal strength, integer resolution |

Not present: `icmp.seq`, `wlan.fc.retry`, any MAC-layer address, and any capture log.
Packet-level pairing of Alice and Bob measurements, retransmission filtering and
packet-loss accounting are therefore impossible for this campaign.

File naming: Alice's files end in `_itsjet` / `_itsjet_fix`, Bob's in `_its` / `_its_fix`
(`_fix_2` for B2). The pipeline maps them to sessions in `code/pipeline/run_pipeline_mr.py`
(the `DATASETS` table).

### 1.2 Eavesdropper: raw export and per-direction split

`data/main/RSSI_EVE/{AULIA,MITA}/its_skenario<k>_<aul|mita>_eve.csv` is the
eavesdropper's capture as exported by a different tool from the one the legitimate
nodes used:

| Column | Type | Meaning |
|---|---|---|
| `No.` | int | Frame number |
| `Time` | float, s | Seconds since the start of Eve's capture |
| `Source`, `Destination` | text | IP addresses (both directions of the exchange are present) |
| `Protocol` | text | `ICMP` |
| `Length` | int, bytes | Frame length |
| `Info` | text | Capture tool's summary line, e.g. `Echo (ping) request id=…, seq=…/…, ttl=…` |
| `RSSI` | int, dBm | Received signal strength. Some files write the unit into the value (`-40 dBm`); the pipeline strips it. |

The `Info` text of Eve's export contains the ICMP sequence number; the legitimate
exports of 1.1 do not, so Eve's rows cannot be matched to Alice's or Bob's by sequence
number either.

`data/main/RSSI_EVE/{AULIA,MITA}/{Alice,Bob}/*_eve_{alice,bob}.csv` are the two
directions of that capture, split by source address, in the five-column layout of 1.1
(`frame.time` here is seconds since Eve's capture start). `_eve_alice` holds the rows
whose `ip.src` equals the `ip.src` of Alice's own file for the same session;
`_eve_bob` holds the rows whose `ip.src` equals that of Bob's file. The pipeline reads
`_eve_alice` in place of Alice's trace and `_eve_bob` in place of Bob's in the
`*_EVE_*` runs.

## 2. Main indoor campaign and hold-out campaign: fourteen-column export

Files:
- main indoor: `data/main/indoor/<scenario>/{Alice,Bob,Eve}/*.csv`
- hold-out, pipeline-ready: `data/holdout/HO_*/{Alice,Bob,Eve}/*.csv`
- hold-out, as recorded: `data/holdout/raw/<session folder>/*.csv`

`*_alice_sender.csv`, `*_bob_receiver.csv` and `*_charlie_sniffer.csv` are the full
exports of Alice, Bob and the eavesdropper (named `charlie` at capture time). Each is
filtered at export to ICMP traffic, so apart from the few foreign frames noted under the
hold-out below, the only MAC and IP addresses present are those of the lab devices. The
same export command ran at all three nodes.

| # | Column | Type | Meaning |
|---|---|---|---|
| 1 | `frame.number` | int | Frame number in that node's capture |
| 2 | `frame.time_epoch` | float, s | Unix time of capture at that node |
| 3 | `frame.len` | int, bytes | Frame length |
| 4 | `wlan.fc.type_subtype` | hex | 802.11 frame type/subtype (`0x0020` data, `0x0028` QoS data) |
| 5 | `wlan.ta` | MAC | Transmitter address |
| 6 | `wlan.ra` | MAC | Receiver address |
| 7 | `wlan.fc.retry` | 0/1 | 802.11 retry flag; 1 marks a retransmission |
| 8 | `radiotap.dbm_antsignal` | int, dBm | Received signal strength. Empty on frames the node transmitted itself. |
| 9 | `radiotap.datarate` | Mb/s | PHY data rate |
| 10 | `radiotap.channel.freq` | MHz | Channel centre frequency (2462 = channel 11); empty on own transmissions |
| 11 | `ip.src` | text | Alice is `10.10.0.1`, Bob is `10.10.0.2` |
| 12 | `ip.dst` | text | |
| 13 | `icmp.type` | int | 8 = echo request (sent by Alice), 0 = echo reply (sent by Bob) |
| 14 | `icmp.seq` | int | ICMP sequence number, shared by a request and its reply |

Each node carries a signal value only for frames the other node transmitted: Alice's
signal rows are Bob's replies (`icmp.type` 0), Bob's are Alice's requests
(`icmp.type` 8). One `icmp.seq` therefore names one exchange measured at both ends,
which is what the packet-level reciprocity check pairs on (retries excluded, first
occurrence per side).

Eve's split files:
- `*_eve_alice.csv`: Eve's rows with `ip.src` = 10.10.0.1 (frames Alice transmitted).
- `*_eve_bob.csv`: Eve's rows with `ip.src` = 10.10.0.2 (frames Bob transmitted).

How the pipeline reads these files: it takes every row that has a signal value, in
file order, and uses neither `icmp.seq` nor `wlan.fc.retry`. Retransmitted frames
therefore enter as additional samples; the manuscript reports 5,931 to 7,022 signal
rows per node indoors against 5,881 to 6,931 unique sequence numbers.

Side files next to each indoor and hold-out CSV:

| File | Content |
|---|---|
| `*.dumpcap.log` | Capture tool log: interface, output file, packets captured, packets dropped |
| `*.summary.txt` | Run header written by the capture script: run id, host role, interfaces, addresses |
| `*.ping.txt` | Output of the `ping` process at that node (sequence numbers, round-trip times, loss summary) |
| `catatan_hasil.txt` (main indoor, per scenario) | Session notes: probing summary, RSSI statistics |
| `spesifikasi_perangkat/*.txt` (main indoor) | Device specifications of the three nodes |

Hold-out extras in `data/holdout/`:

| File | Content |
|---|---|
| `MANIFEST.csv` | One row per pipeline-ready file: `sesi` (session), `peran` (role), `keluaran` (file in `HO_*`), `sumber` (recorded original), `sha256_sumber`, `sha256_keluaran`, `baris_data` (data rows) |
| `raw/<session>/gate_report.json` | Field quality gate computed after capture. Top-level keys: `dataset`, `G3`, `G6`, `QC`, `rssi_sd_dB`, `overall` |
| `raw/<session>/run_log*.txt`, `README_*.md`, `STATUS.md` | Field logs and notes of each session |
| `raw/CONFIG_FROZEN.md`, `raw/CODE_FROZEN.md` and their `.sha256` | Preregistration: configuration and code hashes fixed before the hold-out analysis (`CODE_FROZEN.md` has one redacted address; see `docs/DATA_NOTES.md` §3) |
| `raw/CHECKLIST_OUTDOOR.md` | Field checklist for the outdoor hold-out sessions |

Hold-out session notes worth knowing before analysis (from the field records and the
hold-out report):
- Scenario F was not recorded in the hold-out.
- Outdoor A2 and A3 paired 94.9% and 94.6% of probes, below the 95% field threshold
  (distance-related loss). They are analysed with the rest and flagged.
- In B1 and B2 a few ICMP frames from other addresses on the campus network are
  present (B1 Bob 1 frame; B2 Alice 38, Bob 30). The pipeline does not filter them.

Raw `.pcapng` captures are not included (see README).

## 3. Per-round pipeline artefacts ("harvest" directories)

One directory per pipeline key and run. Found in:
- `results/harvest_pra_ablasi_20260828/<KEY>/`: original configuration, main campaigns
  (the run the manuscript's Section 6 numbers come from)
- `results/bagian4/harvest_mean32x/<KEY>_<hhmmss>/`: the configuration of Section 7.7
  (`ETRCP_MODE=mean32x`), main campaigns
- `results/rerun_r2_6_20260929/{orig,mean32x}/harvest_<KEY>/`: re-run of all main
  sessions under the frozen code, both configurations
- `results/holdout_20260929/{orig,mean32x}/harvest/<KEY>/`: hold-out sessions
- `results/*/pra/`: backups of the live harvest and session state taken just before the
  re-run and the hold-out run

The layout is the same everywhere. Integer indices start at 0.

### 3.1 H-CAP output

| File | Columns | Meaning |
|---|---|---|
| `{alice,bob}_hcap_output.csv` | `index`, `hcap_signal_dbm` | The RSSI sequence after H-CAP, in dBm, one row per input sample kept |
| `{alice,bob}_hcap_statelog.csv` | `block_idx`, `state`, `rho` | One row per 50-sample block: H-CAP state (`BYPASS`, `STATIC`, `DYNAMIC`, `DROP`) and the variance ratio ρ = σ²/σ²_ref of that block |

### 3.2 Layer 1 (ETRCP-LE), one row per announced round

`alice_ETRCP_features.csv`: `block_idx`, `num_bins`, `amp_features_dA`, `tv_features_TV`.
The two list-valued columns hold the per-bin features before quantisation. In the
original configuration they are the amplitude range dA and the total variation TV of
each bin after the Layer-1 multiplier. In the `mean32x` configuration the same columns
hold 10 × the window mean and 10 × the window median of eight 32-sample windows
(`mean32_features` in `code/pipeline/ETRCP_LE_Alice.py`).

`alice_groundtruth_PINs.csv`:

| Column | Meaning |
|---|---|
| `block_idx` | Index of the last H-CAP block of the round |
| `block_range` | First–last block index spanned by the round, e.g. `2-6` |
| `original_PIN_binary` | Alice's 256-bit PIN for the round, as a 0/1 string. Drawn from a CSPRNG, so it differs on every run. Experiment ground truth, released so recoveries can be checked; it protects nothing. |
| `PIN_length` | 256 |
| `accumulated_bins` | Bins in the round: 8, or 4 for a truncated final round |
| `RO1`, `RO2` | Alice's two rank strings, comma-separated permutations of 0…(bins−1) |
| `ro_digest_hex` | Rank-order digest of the round (salts HKDF) |

`alice_public_payload.csv` is the public transcript of Layer 1, one row per announced
round:

| Column | Meaning |
|---|---|
| `block_idx`, `block_range`, `accumulated_bins` | As above |
| `valid_block_indices` | The H-CAP blocks whose samples formed the round, comma-separated |
| `masked_PIN_binary` | π(PIN) ⊕ μ, 256-bit 0/1 string |
| `hash_ascon` | Commitment c = Ascon-Hash(str(PIN)), hex |

`bob_decapsulation_results.csv`, one row per announced round, as Bob processed it:

| Column | Meaning |
|---|---|
| `block_idx`, `block_range`, `accumulated_bins` | As above |
| `bob_raw_PIN_binary` | The PIN Bob recovered (compare this column with Alice's `original_PIN_binary`) |
| `bob_unshuffled_PIN_binary` | Intermediate, still permuted; not comparable with Alice's PIN |
| `hash_match` | `YES` if Bob's candidate reproduced the commitment |
| `status` | `SUCCESS` / `FAIL` |
| `corrected` | `YES` if recovery needed the swap search |
| `recovery_attempts` | Swap-search candidates tried |
| `wall_ms_direct`, `wall_ms_safety_net`, `wall_ms_decap_total` | Timing on Bob's host, ms |
| `reason` | `HASH_VERIFIED` (direct inversion), `CORRECTED_DEPTH_1 (…)` / `CORRECTED_DEPTH_2 (…)` (one or two transpositions, with the swapped bins), `EXHAUSTED (n attempts)`, `BLOCK_UNAVAILABLE` (Bob's H-CAP dropped a block the round spans) |
| `ro_digest_hex` | Bob's rank-order digest when recovered |

Bob's rank strings are not stored per round. The analysis scripts recompute them from
`bob_hcap_output.csv` and `bob_hcap_statelog.csv` with the pipeline's own functions and
gate that recomputation against Bob's recorded outcomes (see `docs/TABLES.md`).

### 3.3 Layer 2, key derivation and transcript authentication

| File | Content |
|---|---|
| `{alice,bob}_ro_symbols_scale<s>.csv` | `node`, `scale`, `window_idx`, `symbol`: the per-window integer codes of Layer 2 at scale s |
| `alice_mr_overhead.bin` | 17 bytes: σ_ss (8, big-endian) ‖ nonce (4) ‖ timestamp (4, big-endian Unix time) ‖ scale mask (1). Together with the two tags this is the 392-bit OH_i. |
| `alice_transcript_mac.bin`, `bob_transcript_mac.bin` | 16-byte transcript tags, A→B and B→A. Absent when the session ran without a previous key (first session of a chain). |
| `alice_chain_idx.txt` | Chain index Alice announced for the session (present from the re-run on) |
| `bob_mr_result.json` | Bob's session summary: `key_hex` (final 256-bit session key of the experiment), `encrypted_prepa_hex`, `combined_prepa_count` (pool bits), `etrcp_bits_count` (Layer-1 bits), `mr_bits_count` (Layer-2 bits), `overhead_bits`, `session_seed_int` (σ_ss), `ro_lengths` and `scales_used` (per scale), `n_samples`, `scenario` (quantiser profile), `compute_time`, `stage_ms` (per-stage timing) |
| `perf_log.csv` | `timestamp`, `scenario`, `side`, `stage`, `wall_ms`, `peak_kb`, `cpu_ms`, `extra`: per-stage timing and memory of the run |

Session keys and PINs in these files come from experimental runs. They are released so
every count can be checked and must not be reused for anything.

## 4. Run logs and session state

- `results/*/orig/*.log`, `results/*/mean32x/*.log`, `results/bagian4/{full,gate}/*.log`:
  console output of each pipeline run (per-stage messages, KDR, KGR, SP 800-22 result,
  key match).
- `results/*/pra/session_state/`: forward-secrecy chain state of the experiment runs
  (`prev_k_final_hex`, chain index) as it stood before the re-run and the hold-out run.
