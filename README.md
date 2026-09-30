# ETRCP-LE agreement-source artifact

Code, RSSI traces and per-round results for the manuscript

> R. H. A. Lakadimu, M. Yuliana, T. Karlita, N. Muna, H. Darmawan, M. Z. S. Hadi,
> G. F. Dinata, R. Firgiyanto, M. Attamimi, R. Dikairono, H. Y. Riskiawan,
> D. P. S. Setyohadi, R. Mardiyanto and A. N. Ikhsan, "Where Does the Agreement Come
> From? An Agreement-Source Test for Rank-Order Key Transport on Commodity Wi-Fi RSSI",
> manuscript under review, 2026.

Physical-layer key generation is usually judged by how often two nodes disagree before
correction. The manuscript asks a prior question: when two nodes agree, is the
agreement coming from the wireless channel, or from an input both nodes share by
construction? It answers it for one construction, ETRCP-LE, a rank-order key-transport
scheme on commodity 2.4 GHz Wi-Fi RSSI, with three probes: removing a shared processing
step on both nodes, an adversary who holds only the public parameters and no channel
sample, and an identity control.

This repository holds everything those probes and the rest of the manuscript's tables
were computed from: the pipeline that ran on the two nodes, the recorded traces as CSV,
every per-round record the pipeline wrote, and the analysis scripts with their outputs.

## What the study found, and what it did not

- In the configuration as designed, the rank order the construction commits to is set
  mostly by a public multiplier. Over the eleven sessions of the main campaigns, a
  party holding the public constant and no channel sample recovers 221 of 420 indoor
  rounds against the legitimate receiver's 112. On ten preregistered hold-out sessions
  the same holds in both environments: 136 of 529 outdoor and 105 of 291 indoor
  rounds, against the receiver's 43 and 44.
- A configuration without the multiplier looked channel-gated outdoors on the sessions
  that suggested it (7 of 14 reconstructable rounds, none to the three bounded-search
  attackers), but it did not replicate on the hold-out (receiver 9 of 81, parties with
  no channel 4 each).
- The rank-order space of a round is (8!)² ≈ 2^30.6 and can be enumerated against the
  public commitment. The manuscript claims no security level for either configuration.

ETRCP-LE is studied here as a test case. It is not a scheme we recommend deploying,
and nothing in this repository should be used to protect real data. The PINs and
session keys in `results/` come from experimental runs and are published on purpose so
that every count can be checked.

## Repository layout

```
code/pipeline/     the two-node pipeline as it ran (Alice orchestrator, Alice and Bob
                   halves, H-CAP, NIST SP 800-22 test in C)
code/analysis/     scripts that compute the manuscript's tables from the archived runs
code/baselines/    offline reimplementations of the third-party schemes of Section 7.9
code/reproduce/    sweep runner and round-by-round comparison for re-running the pipeline
data/main/         main campaigns: outdoor Scenarios A and B, indoor sessions C-F (CSV)
data/holdout/      preregistered hold-out campaign: pipeline-ready CSVs, and raw/ with the
                   field folders, capture logs, gate reports and the frozen configuration
results/           per-round artefacts of every reported run, run logs, analysis outputs,
                   and the archived outputs of the Section 7.9 baselines (baseline_r2/)
docs/              REPRODUCE.md, TABLES.md, DATA_DICTIONARY.md, DATA_NOTES.md (provenance
                   of data/ and results/), CHANGES_FROM_FROZEN.md
scripts/           security_scan.sh (pre-release check), join_parts.sh (reassembles
                   split files, verifies MANIFEST.sha256)
requirements.txt   exact Python package versions
config.example.env template for the two-machine configuration (copy to config.env)
MANIFEST.sha256    checksums of every file in data/ and results/
```

## Where to find each item

| Item | Location |
|---|---|
| Source code of the evaluated construction | `code/pipeline/` |
| Dependency versions | `requirements.txt`; compiler and OS in `docs/REPRODUCE.md` |
| Public constants and seeds (c_NP = 137, Π_b seed 42, quantiser steps, merge thresholds, T_max, scales) | `docs/TABLES.md`, Tables 2 and 4, with the variable and file that sets each one |
| How σ_ch is derived | `code/pipeline/MR_ETRCP_SC_Alice.py`; `docs/TABLES.md`, Table 2 |
| Seeds that are not fixed | Alice's 256-bit PIN per round is drawn from the operating system's CSPRNG, so PINs, payloads and keys differ on every run; `docs/REPRODUCE.md` lists what is compared instead. The session-bootstrap scripts use the fixed seed 20260929. |
| H-CAP state log per block (state and ρ) | `*_hcap_statelog.csv` in every harvest directory (`docs/DATA_DICTIONARY.md` §3.1) |
| Block and round indices | `block_idx`, `block_range`, `valid_block_indices` in `alice_groundtruth_PINs.csv`, `alice_public_payload.csv`, `bob_decapsulation_results.csv` |
| Rank strings per round | Alice's: `RO1`, `RO2` in `alice_groundtruth_PINs.csv`. Bob's are recomputed from his H-CAP output by `code/analysis/m4_gerbang_bob.py`, gated against his recorded outcome on every round |
| Public transcript | `alice_public_payload.csv` (masked PIN and commitment per round), `alice_mr_overhead.bin` (session metadata), `*_transcript_mac.bin` (tags); layout in `docs/DATA_DICTIONARY.md` §3 |
| Receiver outcome per round | `bob_decapsulation_results.csv` (outcome, swap depth, attempts, timing) |
| Enumeration order and stopping rule | `code/analysis/serangan/enumerate.c` and `docs/TABLES.md`, Section 5 |
| Configuration behind each table and number | `docs/TABLES.md` |
| RSSI traces | `data/` (CSV); columns in `docs/DATA_DICTIONARY.md` |
| Preregistration of the hold-out | `data/holdout/raw/CONFIG_FROZEN.md`, `CODE_FROZEN.md` and their `.sha256` files (one lab address in `CODE_FROZEN.md` was redacted for release, so that file no longer matches its frozen hash; `docs/DATA_NOTES.md` §3 gives both hashes) |

## Running it

There are two levels.

**Recomputing the tables** needs one machine with Python and the packages in
`requirements.txt`. The analysis scripts in `code/analysis/` read the archived
per-round records in `results/` and the traces in `data/`, and write into a working
directory, `work/analysis_root/`, so the published `results/` are never overwritten.
`docs/TABLES.md` gives the command for each table and names the few inputs that are not
in this repository.

**Re-running the pipeline** needs two Linux machines that reach each other over SSH,
because Alice and Bob run their halves separately and exchange only the public
transcript. `docs/REPRODUCE.md` covers the setup (copy `config.example.env` to
`config.env`, use an SSH key), how to run one session or the full sweep in the order
the reported runs used, and how to compare the new per-round records with the archived
ones. No radio hardware is needed; the traces are replayed from CSV.
`docs/CHANGES_FROM_FROZEN.md` lists every difference between this code and the frozen
code that produced the reported runs.

Check the download first:

```bash
sha256sum -c MANIFEST.sha256
```

## The data, and its limits

Three campaigns, all at 2.4 GHz with Atheros AR9271 USB dongles:

- **Main outdoor** (Scenarios A and B, seven sessions, about 120 s each, paddy field).
  Each node's export has five columns: frame number, capture time, source and
  destination address, signal strength. There is no ICMP sequence number, no retry
  flag, no MAC address and no capture log, and the two nodes' capture clocks share no
  reference. For these sessions it cannot be shown that the two nodes measured the same
  packet exchanges, only that their index-aligned streams covary. The eavesdropper was
  captured with a different tool.
- **Main indoor** (sessions C-F, four sessions of 600-700 s). Same fourteen-column
  export at all three nodes, including `icmp.seq`, `wlan.fc.retry` and MAC addresses,
  with capture and ping logs at every node.
- **Hold-out** (three indoor and seven outdoor sessions, about 600 s each). The
  configuration and every reported quantity were fixed in a dated document before the
  outdoor hold-out sessions were recorded and before any hold-out session was analysed,
  and the code was frozen by hash before analysis. Same capture procedure as the main
  indoor campaign, now also outdoors, in the same field as the main outdoor campaign but
  with different devices. Scenario F was not recorded.
  Outdoor A2 and A3 paired 94.9% and 94.6% of probes, just under the 95% field
  threshold; they are analysed with the rest. B1 and B2 contain a few ICMP frames from
  other campus addresses, which the pipeline did not filter.

Other limits the manuscript states and that apply to anything computed from these
data: eleven main sessions and ten hold-out sessions, with rounds clustered inside
sessions that share a geometry and a device pair; a single eavesdropper position per
session; no software-defined radio and no directional antenna. The pipeline uses every
row that carries a signal value, including retransmissions, and does not pair samples
by sequence number.

## What is not released

- **Raw packet captures (`.pcapng`).** Captured in monitor mode on a channel shared with
  other networks, they contain beacons and frames of third-party networks. The CSVs here
  are the ICMP exchange between the two lab nodes extracted from them. The captures are
  available from the corresponding author on reasonable request.
- Two correlation spreadsheets from the original outdoor archive. The CSVs they were
  computed from are included.
- A few helper files from the authors' working copy that embedded a login for a lab
  machine: the driver script of the hold-out run and four files of the archived copy of
  the live KeyCome code. The pipeline code in `code/pipeline/` reads that login from
  configuration instead.
- For the third-party baselines of Section 7.9: the scripts that ran them live over two
  machines and their Bob-side code (they held the lab network's address and login), the
  live results and logs, and the 58 H-CAP-filtered input traces the reimplementations
  read. The archived outputs in `results/baseline_r2/` are included; recomputing them
  needs those inputs.

## Licence

- Code (`code/`, `scripts/`, and every `.py`, `.c` and `.sh` file wherever it sits,
  including scripts kept next to their outputs in `results/`): MIT, see `LICENSE`.
- Data and results (`data/`, `results/`): CC BY 4.0, see `LICENSE-DATA`.

## Citation

Please cite the manuscript above and this repository. `CITATION.cff` has the metadata
in machine-readable form (GitHub shows it under "Cite this repository"). Journal,
volume and DOI will be added once the manuscript is published.

## Contact

Corresponding author: Mike Yuliana, Politeknik Elektronika Negeri Surabaya,
mieke@pens.ac.id.
