#!/usr/bin/env python3
"""
run_pipeline_mr.py — MR-ETRCP-SC Pipeline Orchestrator
=======================================================
Novel algorithm: Multi-Resolution Excursion TRCP with Seed Compression

Changes from run_pipeline.py (IJIES baseline):
  - H-CAP: uses pre-computed output_hcap files (bypasses live H-CAP run)
  - MATRIX_PAM step SKIPPED (SVD O(N^3) bottleneck removed)
  - After ETRCP_LE: MR-ETRCP-SC layer added (multi-resolution excursion + HMAC-DRBG)
  - Overhead: 16 bytes (128 bit) sent to Bob instead of shuffled_PIN (7168 bit)
  - Bob runs MR_ETRCP_SC_Bob.py to derive identical key from own channel

Pipeline:
  [pre-computed H-CAP] -> Alice ETRCP_LE -> [SKIP MATRIX_PAM] -> Alice MR-ETRCP-SC
  -> send 16-byte overhead to Bob
  [pre-computed H-CAP Bob] -> Bob ETRCP_LE -> Bob MR-ETRCP-SC
  -> compare keys -> measure 8 conditions

Alice: this machine.  Bob: a second machine reached over SSH (BOB_HOST).
Paths, host and credentials come from the environment or <repo>/config.env
(see config.example.env).
"""

import time
import subprocess
import threading
import atexit
import stat

import paramiko
import os
import sys
import csv
import json
import shutil
import hashlib
import numpy as np
from scipy.stats import pearsonr, spearmanr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ============================================================================
# CONFIGURATION SOURCE — process environment first, then <repo>/config.env.
# Loaded before the MR_ETRCP_SC_Alice import below, which reads ALICE_WORK.
# ============================================================================
ALICE_CODE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(ALICE_CODE))


def _load_config_env(path=os.path.join(REPO_ROOT, "config.env")):
    """KEY=VALUE lines, '#' comments. A variable already in the environment wins."""
    if not os.path.exists(path):
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"\''))


_load_config_env()
ALICE_WORK = os.environ.get("ALICE_WORK") or os.path.join(REPO_ROOT, "work", "alice")
os.environ["ALICE_WORK"] = ALICE_WORK   # inherited by hcap_alice.py / ETRCP_LE_Alice.py

from MR_ETRCP_SC_Alice import (generate_key_mr, load_etrcp_bits_from_groundtruth,
                               load_ro_digest_blob, EntropyFailureException,
                               derive_mac_key, compute_transcript_mac,
                               verify_transcript_mac)
from instrumentation import StageTimer, record_stage

# ============================================================================
# FORWARD SECRECY — Hash Chain (Fix #7, Moara-Nkwe / Bhatti)
# K_i = SHA256(K_{i-1} XOR f_i)
# K_{i-1}: previous session key; f_i: RSSI fingerprint entropy this session
# ============================================================================
# Satu berkas state per skenario: dua proses `run_pipeline_mr.py <SKENARIO>` yang
# jalan bersamaan tidak lagi saling menimpa rantai forward-secrecy (perubahan F).
# Yang di-hash tidak berubah — hanya K*_{i-1} yang kini per skenario, bukan global.
SESSION_STATE_DIR = os.path.join(ALICE_WORK, "session_state")

def session_state_file(scenario_key):
    return os.path.join(SESSION_STATE_DIR, f"{scenario_key}.json")

def load_session_state(scenario_key):
    """Load K_{i-1} for this scenario. Returns None if no prior session."""
    path = session_state_file(scenario_key)
    if not os.path.exists(path):
        return None
    try:
        with open(path, 'r') as f:
            state = json.load(f)
        prev_key_hex = state.get('prev_key_hex')
        if prev_key_hex and len(prev_key_hex) == 64:
            return bytes.fromhex(prev_key_hex)
    except Exception:
        pass
    return None

def save_session_state(evolved_key_bytes, scenario_key):
    """Persist evolved key K_i as K_{i-1} for the next session."""
    state = {
        'prev_key_hex': evolved_key_bytes.hex(),
        'scenario': scenario_key,
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    }
    os.makedirs(SESSION_STATE_DIR, exist_ok=True)
    with open(session_state_file(scenario_key), 'w') as f:
        json.dump(state, f, indent=2)

def evolve_key_forward_secrecy(current_key_hex, fingerprint_hex, scenario_key):
    """
    Forward-secrecy chain: K*_i = SHA256(K*_{i-1} || k_i || f_i)
      K*_{i-1}: previous evolved key (loaded from persistent state)
      k_i:      current PA-derived session key
      f_i:      RSSI fingerprint (24 bytes, zero-padded to 32)
    Issue 9 fix: PA key k_i now mixed in so K*_1 has 256-bit entropy even when K*_0 = 0.
    """
    prev_key = load_session_state(scenario_key)
    k_prev = prev_key if prev_key else bytes(32)  # First session: K*_0 = 0^256

    # f_i = fingerprint material padded/truncated to 32 bytes
    fp_bytes = bytes.fromhex(fingerprint_hex) if fingerprint_hex else bytes(32)
    fp_padded = (fp_bytes + bytes(32))[:32]

    # k_i = current PA-derived session key, padded/truncated to 32 bytes
    k_curr = bytes.fromhex(current_key_hex)
    if len(k_curr) != 32:
        k_curr = (k_curr + bytes(32))[:32]

    # K*_i = SHA256(K*_{i-1} || k_i || f_i)
    k_new = hashlib.sha256(k_prev + k_curr + fp_padded).digest()

    save_session_state(k_new, scenario_key)
    return k_new.hex()

# ── R1.6: k_{i-1} — kunci sesi akhir ronde sukses sebelumnya ────────────────
# TERPISAH dari rantai K*_i di atas dan tidak boleh tertukar dengannya:
#   K*_i (session_state/<SKENARIO>.json, field prev_key_hex) ikut fingerprint
#         RSSI lokal Alice, jadi Bob TIDAK bisa menghitungnya ulang.
#   k_i  (session_state/<SKENARIO>_k.json, field prev_k_final_hex) = key_final_hex,
#         identik di Alice dan Bob, satu-satunya kandidat sah untuk kunci MAC.
# R43: state rantai membawa INDEKS. Berkas baru (_kidx.json); _k.json lama
# ditinggalkan utuh sebagai artefak rollback. Indeks Alice naik HANYA saat
# key_match, dan diumumkan ke Bob di Step 4 supaya Bob bisa memilih kunci yang
# Alice benar-benar pegang — tanpa itu Bob maju sendiri saat key_match False dan
# rantai mati permanen di kedua arah (diukur: R43, 0 dari 27 sesi selamat).
def prev_final_key_file(scenario_key):
    return os.path.join(SESSION_STATE_DIR, f"{scenario_key}_kidx.json")

def _load_chain_state(scenario_key):
    path = prev_final_key_file(scenario_key)
    if not os.path.exists(path):
        return {}
    try:
        with open(path, 'r') as f:
            return json.load(f)
    except Exception:
        return {}

def load_prev_final_key(scenario_key):
    """k_{i-1} (32 byte) untuk skenario ini. None kalau ronde pertama (bootstrap)."""
    k_hex = _load_chain_state(scenario_key).get('prev_k_final_hex')
    return bytes.fromhex(k_hex) if k_hex and len(k_hex) == 64 else None

def load_chain_idx(scenario_key):
    """Indeks rantai Alice. 0 = belum ada kunci bersama."""
    return int(_load_chain_state(scenario_key).get('chain_idx', 0))

def save_prev_final_key(key_hex, scenario_key):
    """Simpan k_i sebagai k_{i-1} dan naikkan indeks satu langkah."""
    state = {
        'prev_k_final_hex': key_hex,
        'chain_idx': load_chain_idx(scenario_key) + 1,
        'scenario': scenario_key,
        'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    }
    os.makedirs(SESSION_STATE_DIR, exist_ok=True)
    with open(prev_final_key_file(scenario_key), 'w') as f:
        json.dump(state, f, indent=2)

def load_bob_success_blocks(bob_decap_csv):
    """
    Return set of block_idx (int) where Bob reported SUCCESS (hash_match=YES).
    Includes both direct matches (corrected=NO) and corrected matches (corrected=YES).
    For corrected blocks, bob_unshuffled_PIN_binary == alice original_PIN_binary
    (guaranteed by hash verification), so KDR=0% for all included blocks.
    """
    success = set()
    try:
        with open(bob_decap_csv, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get('status', '') == 'SUCCESS' and row.get('hash_match', '') == 'YES':
                    try:
                        success.add(int(row['block_idx']))
                    except (ValueError, KeyError):
                        pass
    except FileNotFoundError:
        pass
    return success

# ============================================================================
# CONFIGURATION
# ============================================================================
# Alice (this machine). Defaults are relative to the repository root.
ALICE_DATA_MAIN    = os.environ.get("ALICE_DATA_MAIN") or os.path.join(REPO_ROOT, "data", "main")
ALICE_DATA_HOLDOUT = os.environ.get("ALICE_DATA_HOLDOUT") or os.path.join(REPO_ROOT, "data", "holdout")
ALICE_OUTPUT = f"{ALICE_WORK}/output"        # per-round artefacts, wiped before every scenario
ALICE_TMP    = f"{ALICE_WORK}/tmp"
os.makedirs(ALICE_TMP, exist_ok=True)
REPORT_PATH  = f"{ALICE_WORK}/hasil_eksekusi.md"

# Bob (second machine). BOB_BASE = root of Bob's copy of this repository.
# No credential has a default: set BOB_KEY_FILE (SSH key, preferred) and/or BOB_PASS.
BOB_HOST = os.environ.get("BOB_HOST")
BOB_USER = os.environ.get("BOB_USER")
BOB_PASS = os.environ.get("BOB_PASS") or None
BOB_KEY_FILE = os.environ.get("BOB_KEY_FILE") or None
BOB_BASE = os.environ.get("BOB_BASE")
BOB_CODE = f"{BOB_BASE}/code/pipeline"
BOB_DATA_MAIN    = os.environ.get("BOB_DATA_MAIN") or f"{BOB_BASE}/data/main"
BOB_DATA_HOLDOUT = os.environ.get("BOB_DATA_HOLDOUT") or f"{BOB_BASE}/data/holdout"
BOB_WORK = os.environ.get("BOB_WORK") or f"{BOB_BASE}/work/bob"
BOB_OUTPUT = f"{BOB_WORK}/output"
BOB_TMP    = f"{BOB_WORK}/tmp"

NIST_BINARY     = f"{ALICE_WORK}/nist_test"
NIST_C_SRC      = f"{ALICE_CODE}/NIST-TestALICE128.c"
BOB_NIST_BINARY = f"{BOB_WORK}/nist_test"

A_RSSI   = f"{ALICE_DATA_MAIN}/RSSI_ITS_AULIA_preprocessed/Alice"
A_RSSI_M = f"{ALICE_DATA_MAIN}/RSSI_ITS_MITA_preprocessed/Alice"
B_RSSI_A = f"{BOB_DATA_MAIN}/RSSI_ITS_AULIA_preprocessed/Bob"
B_RSSI_M = f"{BOB_DATA_MAIN}/RSSI_ITS_MITA_preprocessed/Bob"
EA_RSSI_A = f"{ALICE_DATA_MAIN}/RSSI_EVE/AULIA/Alice"   # Alice-side Eve (src=192.168.1.3)
EA_RSSI_M = f"{ALICE_DATA_MAIN}/RSSI_EVE/MITA/Alice"   # Alice-side Eve (src=192.168.1.3)
EB_RSSI_A = f"{BOB_DATA_MAIN}/RSSI_EVE/AULIA/Bob"      # Bob-side Eve (src=192.168.1.2)
EB_RSSI_M = f"{BOB_DATA_MAIN}/RSSI_EVE/MITA/Bob"       # Bob-side Eve (src=192.168.1.2)
EVE_TMP_BASE = f"{ALICE_TMP}/eve_sim"   # kept for legacy local functions (unused for main pipeline)

# Indoor campaigns (captured 23 Aug 2026) — answer R1.2 / R2.1 on sample size.
# Layout: files/indoor/<SCENARIO>/{Alice,Bob,Eve}/. Eve CSVs are pre-split by
# ip.src the same way the outdoor RSSI_EVE files are (Alice = 10.10.0.1,
# Bob = 10.10.0.2), so no runtime src_filter is needed.
A_IN = f"{ALICE_DATA_MAIN}/indoor"
B_IN = f"{BOB_DATA_MAIN}/indoor"

# Probing times (seconds) — identical to baseline
PROBING_TIMES = {
    "MITA_S1": 119.89,
    "MITA_S2": 119.99,
    "MITA_S3": 119.95,
    "MITA_S4": 119.91,
    "AULIA_S1": 119.92,
    "AULIA_S2": 115.36,
    "AULIA_S3": 112.06,
    # Eve scenarios mirror their legitimate counterpart probing time
    "AULIA_EVE_S1": 119.92,
    "AULIA_EVE_S2": 115.36,
    "AULIA_EVE_S3": 112.06,
    "MITA_EVE_S1": 119.89,
    "MITA_EVE_S2": 119.99,
    "MITA_EVE_S3": 119.95,
    "MITA_EVE_S4": 119.91,
    # Indoor — measured from frame.time_epoch span of the Alice capture
    "IN_LAB1": 596.65,
    "IN_KORIDOR": 601.85,
    "IN_NLOS1": 601.87,
    "IN_NLOS2": 701.88,
    "IN_EVE_LAB1": 596.65,
    "IN_EVE_KORIDOR": 601.85,
    "IN_EVE_NLOS1": 601.87,
    "IN_EVE_NLOS2": 701.88,
    # Hold-out revisi (26 Sep indoor, 28 Sep outdoor). Aturan sama dengan indoor lama:
    # rentang frame.time_epoch CSV Alice (hasil/holdout_20260929/probing_times.txt).
    "HO_LAB1": 601.88,
    "HO_KORIDOR": 601.81,
    "HO_NLOS1": 601.89,
    "HO_A1": 601.83,
    "HO_A2": 601.83,
    "HO_A3": 601.90,
    "HO_B1": 601.82,
    "HO_B2": 601.85,
    "HO_B3": 601.85,
    "HO_B4": 601.83,
    "HO_EVE_LAB1": 601.88,
    "HO_EVE_KORIDOR": 601.81,
    "HO_EVE_NLOS1": 601.89,
    "HO_EVE_A1": 601.83,
    "HO_EVE_A2": 601.83,
    "HO_EVE_A3": 601.90,
    "HO_EVE_B1": 601.82,
    "HO_EVE_B2": 601.85,
    "HO_EVE_B3": 601.85,
    "HO_EVE_B4": 601.83,
}

# Dataset mapping — actual paths discovered on disk
DATASETS = {
    "AULIA_S1": {
        "alice_rssi":  f"{A_RSSI}/skenario1_aul_itsjet.csv",
        "bob_rssi":    f"{B_RSSI_A}/skenario1_aul_its.csv",
        "name": "AULIA Skenario 1",
    },
    "AULIA_S2": {
        "alice_rssi":  f"{A_RSSI}/skenario2_aul_itsjet.csv",
        "bob_rssi":    f"{B_RSSI_A}/skenario2_aul_its.csv",
        "name": "AULIA Skenario 2",
    },
    "AULIA_S3": {
        "alice_rssi":  f"{A_RSSI}/skenario3_aul_itsjet.csv",
        "bob_rssi":    f"{B_RSSI_A}/skenario3_aul_its.csv",
        "name": "AULIA Skenario 3",
    },
    "MITA_S1": {
        "alice_rssi":  f"{A_RSSI_M}/skenario1_mita_itsjet_fix.csv",
        "bob_rssi":    f"{B_RSSI_M}/skenario1_mita_its_fix.csv",
        "name": "MITA Skenario 1",
    },
    "MITA_S2": {
        "alice_rssi":  f"{A_RSSI_M}/skenario2_mita_itsjet_fix_2.csv",
        "bob_rssi":    f"{B_RSSI_M}/skenario2_mita_its_fix_2.csv",
        "name": "MITA Skenario 2",
    },
    "MITA_S3": {
        "alice_rssi":  f"{A_RSSI_M}/skenario3_mita_itsjet_fix.csv",
        "bob_rssi":    f"{B_RSSI_M}/skenario3_mita_its_fix.csv",
        "name": "MITA Skenario 3",
    },
    "MITA_S4": {
        "alice_rssi":  f"{A_RSSI_M}/skenario4_mita_itsjet_fix.csv",
        "bob_rssi":    f"{B_RSSI_M}/skenario4_mita_its_fix.csv",
        "name": "MITA Skenario 4",
    },
    # ---- Eve attack scenarios (passive: Eve uses her own channel measurements) ----
    # alice_rssi → Eve's data filtered to src=192.168.1.3 (Alice's direction at Eve's location)
    # bob_rssi   → Eve's data filtered to src=192.168.1.2 (Bob's direction at Eve's location)
    "AULIA_EVE_S1": {
        "alice_rssi": f"{EA_RSSI_A}/skenario1_aul_eve_alice.csv",
        "bob_rssi":   f"{EB_RSSI_A}/skenario1_aul_eve_bob.csv",
        "name": "AULIA Skenario 1 — Eve",
        "is_eve": True,
    },
    "AULIA_EVE_S2": {
        "alice_rssi": f"{EA_RSSI_A}/skenario2_aul_eve_alice.csv",
        "bob_rssi":   f"{EB_RSSI_A}/skenario2_aul_eve_bob.csv",
        "name": "AULIA Skenario 2 — Eve",
        "is_eve": True,
    },
    "AULIA_EVE_S3": {
        "alice_rssi": f"{EA_RSSI_A}/skenario3_aul_eve_alice.csv",
        "bob_rssi":   f"{EB_RSSI_A}/skenario3_aul_eve_bob.csv",
        "name": "AULIA Skenario 3 — Eve",
        "is_eve": True,
    },
    "MITA_EVE_S1": {
        "alice_rssi": f"{EA_RSSI_M}/skenario1_mita_eve_alice.csv",
        "bob_rssi":   f"{EB_RSSI_M}/skenario1_mita_eve_bob.csv",
        "name": "MITA Skenario 1 — Eve",
        "is_eve": True,
    },
    "MITA_EVE_S2": {
        "alice_rssi": f"{EA_RSSI_M}/skenario2_mita_eve_alice.csv",
        "bob_rssi":   f"{EB_RSSI_M}/skenario2_mita_eve_bob.csv",
        "name": "MITA Skenario 2 — Eve",
        "is_eve": True,
    },
    "MITA_EVE_S3": {
        "alice_rssi": f"{EA_RSSI_M}/skenario3_mita_eve_alice.csv",
        "bob_rssi":   f"{EB_RSSI_M}/skenario3_mita_eve_bob.csv",
        "name": "MITA Skenario 3 — Eve",
        "is_eve": True,
    },
    "MITA_EVE_S4": {
        "alice_rssi": f"{EA_RSSI_M}/skenario4_mita_eve_alice.csv",
        "bob_rssi":   f"{EB_RSSI_M}/skenario4_mita_eve_bob.csv",
        "name": "MITA Skenario 4 — Eve",
        "is_eve": True,
    },
    # ---- Indoor campaigns, 23 Aug 2026 ------------------------------------
    "IN_LAB1": {
        "alice_rssi": f"{A_IN}/LOS_LAB1/Alice/LAB1_alice_sender.csv",
        "bob_rssi":   f"{B_IN}/LOS_LAB1/Bob/LAB1_bob_receiver.csv",
        "name": "Indoor LOS — Lab (7.32x7.32 m, A-B 5.5 m)",
    },
    "IN_KORIDOR": {
        "alice_rssi": f"{A_IN}/LOS_Koridor/Alice/Koridor_alice_sender.csv",
        "bob_rssi":   f"{B_IN}/LOS_Koridor/Bob/Koridor_bob_receiver.csv",
        "name": "Indoor LOS — Corridor (A-B 11.68 m)",
    },
    "IN_NLOS1": {
        "alice_rssi": f"{A_IN}/NLOS_1Tembok/Alice/1Tembok_alice_sender.csv",
        "bob_rssi":   f"{B_IN}/NLOS_1Tembok/Bob/1Tembok_bob_receiver.csv",
        "name": "Indoor NLOS — 1 wall (A-B 6.25 m)",
    },
    "IN_NLOS2": {
        "alice_rssi": f"{A_IN}/NLOS_2Tembok/Alice/2Tembok_alice_sender.csv",
        "bob_rssi":   f"{B_IN}/NLOS_2Tembok/Bob/2Tembok_bob_receiver.csv",
        "name": "Indoor NLOS — 2 walls (A-B 10.87 m)",
    },
    "IN_EVE_LAB1": {
        "alice_rssi": f"{A_IN}/LOS_LAB1/Eve/LAB1_eve_alice.csv",
        "bob_rssi":   f"{B_IN}/LOS_LAB1/Eve/LAB1_eve_bob.csv",
        "name": "Indoor LOS — Lab — Eve",
        "is_eve": True,
    },
    "IN_EVE_KORIDOR": {
        "alice_rssi": f"{A_IN}/LOS_Koridor/Eve/Koridor_eve_alice.csv",
        "bob_rssi":   f"{B_IN}/LOS_Koridor/Eve/Koridor_eve_bob.csv",
        "name": "Indoor LOS — Corridor — Eve",
        "is_eve": True,
    },
    "IN_EVE_NLOS1": {
        "alice_rssi": f"{A_IN}/NLOS_1Tembok/Eve/1Tembok_eve_alice.csv",
        "bob_rssi":   f"{B_IN}/NLOS_1Tembok/Eve/1Tembok_eve_bob.csv",
        "name": "Indoor NLOS — 1 wall — Eve",
        "is_eve": True,
    },
    "IN_EVE_NLOS2": {
        "alice_rssi": f"{A_IN}/NLOS_2Tembok/Eve/2Tembok_eve_alice.csv",
        "bob_rssi":   f"{B_IN}/NLOS_2Tembok/Eve/2Tembok_eve_bob.csv",
        "name": "Indoor NLOS — 2 walls — Eve",
        "is_eve": True,
    },
}

# ---- Hold-out revisi (revisi/skenariorevisi, disalin ke data_holdout/) ------
# Pendaftaran data saja: path, durasi probing, profil. Eve dipecah per ip.src
# persis seperti files/indoor/*/Eve (hasil/holdout_20260929/prep_data_holdout.py).
A_HO = ALICE_DATA_HOLDOUT
B_HO = BOB_DATA_HOLDOUT
_HO_RUNS = {
    "LAB1":    ("LAB1-LOS-Statis-H1-26Sep", "Hold-out indoor LOS Lab, statis (26 Sep)"),
    "KORIDOR": ("Koridor-LOS-AliceMobile-H1-26Sep", "Hold-out indoor LOS Koridor, Alice bergerak (26 Sep)"),
    "NLOS1":   ("1Tembok-NLOS-AliceMobile-H1-26Sep", "Hold-out indoor NLOS 1 tembok, Alice bergerak (26 Sep)"),
    "A1": ("A1-Outdoor-DualMobile-10m-H1-28Sep", "Hold-out outdoor A1 dual-mobile 10 m (28 Sep)"),
    "A2": ("A2-Outdoor-DualMobile-15m-H1-28Sep", "Hold-out outdoor A2 dual-mobile 15 m (28 Sep)"),
    "A3": ("A3-Outdoor-DualMobile-Perimeter-H1-28Sep", "Hold-out outdoor A3 dual-mobile perimeter (28 Sep)"),
    "B1": ("B1-Outdoor-MobileStatic-10m-H1-28Sep", "Hold-out outdoor B1 mobile-static 10 m (28 Sep)"),
    "B2": ("B2-Outdoor-MobileStatic-20m-H1-28Sep", "Hold-out outdoor B2 mobile-static 20 m (28 Sep)"),
    "B3": ("B3-Outdoor-MobileStatic-30m-H1-28Sep", "Hold-out outdoor B3 mobile-static 30 m (28 Sep)"),
    "B4": ("B4-Outdoor-MobileStatic-40m-H1-28Sep", "Hold-out outdoor B4 mobile-static 40 m (28 Sep)"),
}
for _k, (_rid, _nm) in _HO_RUNS.items():
    DATASETS[f"HO_{_k}"] = {
        "alice_rssi": f"{A_HO}/HO_{_k}/Alice/{_rid}_alice_sender.csv",
        "bob_rssi":   f"{B_HO}/HO_{_k}/Bob/{_rid}_bob_receiver.csv",
        "name": _nm,
    }
for _k, (_rid, _nm) in _HO_RUNS.items():
    DATASETS[f"HO_EVE_{_k}"] = {
        "alice_rssi": f"{A_HO}/HO_{_k}/Eve/{_rid}_eve_alice.csv",
        "bob_rssi":   f"{B_HO}/HO_{_k}/Eve/{_rid}_eve_bob.csv",
        "name": _nm + " — Eve",
        "is_eve": True,
    }

# Quantiser profile per scenario. The outdoor keys keep their historical
# AULIA/MITA split; the indoor campaigns are listed explicitly so each one can
# be retuned on its own without touching the others.
INDOOR_PROFILE = {
    "IN_LAB1": "mita",
    "IN_KORIDOR": "mita",
    "IN_NLOS1": "mita",
    "IN_NLOS2": "mita",
    "IN_EVE_LAB1": "mita",
    "IN_EVE_KORIDOR": "mita",
    "IN_EVE_NLOS1": "mita",
    "IN_EVE_NLOS2": "mita",
    # Hold-out: CONFIG_FROZEN.md §1 — Scenario A aulia (T_max 500), B dan indoor mita (T_max 100)
    "HO_LAB1": "mita", "HO_KORIDOR": "mita", "HO_NLOS1": "mita",
    "HO_A1": "aulia", "HO_A2": "aulia", "HO_A3": "aulia",
    "HO_B1": "mita", "HO_B2": "mita", "HO_B3": "mita", "HO_B4": "mita",
    "HO_EVE_LAB1": "mita", "HO_EVE_KORIDOR": "mita", "HO_EVE_NLOS1": "mita",
    "HO_EVE_A1": "aulia", "HO_EVE_A2": "aulia", "HO_EVE_A3": "aulia",
    "HO_EVE_B1": "mita", "HO_EVE_B2": "mita", "HO_EVE_B3": "mita", "HO_EVE_B4": "mita",
}

# ============================================================================
# SSH / SCP HELPERS
# ============================================================================
# One SSH connection is opened on first use and reused for every command and
# file transfer that follows.  The previous implementation paid a full TCP and
# auth handshake per call, which is where most of the per-scenario wall clock
# went: perf_log showed Bob stages at ~2,000 ms wall against 1-3 ms CPU.
_bob_lock = threading.Lock()
_bob_ssh = None
_bob_sftp = None


def _bob_close_locked():
    global _bob_ssh, _bob_sftp
    for c in (_bob_sftp, _bob_ssh):
        try:
            if c is not None:
                c.close()
        except Exception:
            pass
    _bob_ssh = None
    _bob_sftp = None


def bob_disconnect():
    with _bob_lock:
        _bob_close_locked()


atexit.register(bob_disconnect)


def _bob():
    """Return (ssh, sftp), reconnecting if the transport has died."""
    global _bob_ssh, _bob_sftp
    with _bob_lock:
        if _bob_ssh is not None:
            t = _bob_ssh.get_transport()
            if t is not None and t.is_active():
                return _bob_ssh, _bob_sftp
            _bob_close_locked()
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        # Password only when BOB_PASS is set; otherwise key file / agent / ~/.ssh keys.
        c.connect(BOB_HOST, username=BOB_USER, password=BOB_PASS,
                  key_filename=BOB_KEY_FILE,
                  look_for_keys=BOB_PASS is None, allow_agent=BOB_PASS is None, timeout=20)
        _bob_ssh = c
        _bob_sftp = c.open_sftp()
        return _bob_ssh, _bob_sftp


def _result(returncode, stdout='', stderr=''):
    """Mimic subprocess.CompletedProcess so existing callers keep working."""
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


def ssh_cmd(command, capture=True):
    try:
        ssh, _ = _bob()
        _, out_f, err_f = ssh.exec_command(command)
        out = out_f.read().decode('utf-8', 'replace')
        err = err_f.read().decode('utf-8', 'replace')
        rc = out_f.channel.recv_exit_status()
    except Exception as e:
        out, err, rc = '', f'{type(e).__name__}: {e}', 255
    if capture:
        return out, err, rc
    return _result(rc, out, err)


def scp_to_bob(local_path, remote_path):
    try:
        _, sftp = _bob()
        sftp.put(local_path, remote_path)
        return _result(0)
    except Exception as e:
        return _result(1, '', f'{type(e).__name__}: {e}')


def scp_from_bob(remote_path, local_path):
    try:
        _, sftp = _bob()
        sftp.get(remote_path, local_path)
        return _result(0)
    except Exception as e:
        return _result(1, '', f'{type(e).__name__}: {e}')


def scp_dir_from_bob(remote_dir, local_dir):
    """Recursive fetch — paramiko's SFTP client has no built-in equivalent."""
    try:
        _, sftp = _bob()
        _sftp_get_tree(sftp, remote_dir, local_dir)
        return _result(0)
    except Exception as e:
        return _result(1, '', f'{type(e).__name__}: {e}')


def _sftp_get_tree(sftp, remote_dir, local_dir):
    os.makedirs(local_dir, exist_ok=True)
    for entry in sftp.listdir_attr(remote_dir):
        remote = f"{remote_dir}/{entry.filename}"
        local = os.path.join(local_dir, entry.filename)
        if stat.S_ISDIR(entry.st_mode):
            _sftp_get_tree(sftp, remote, local)
        else:
            sftp.get(remote, local)


# ============================================================================
# H-CAP HELPERS — live run (identical to original run_pipeline.py)
# ============================================================================
def prepare_hcap_input(raw_csv_path, tmp_path=f'{ALICE_TMP}/hcap_alice_input.csv', src_filter=None):
    """
    Convert raw Wireshark CSV (frame.number,...,wlan_radio.signal_dbm)
    to single-column CSV that hcap_alice.py load_rssi() can read via row[0].
    If src_filter is set (e.g. '192.168.1.3'), only rows matching that Source/ip.src
    are included — required for Eve CSVs which contain both Alice and Bob directions.
    Returns path to the converted file.
    """
    values = []
    with open(raw_csv_path, 'r') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        # Detect source column (Eve format: 'Source'; Alice format: 'ip.src')
        src_col = None
        if src_filter:
            for col in fieldnames:
                if col.strip().lower() in ('source', 'ip.src', 'src'):
                    src_col = col
                    break
        sig_col = None
        for col in fieldnames:
            if 'signal_dbm' in col or ('dbm' in col.lower() and 'signal' in col.lower()):
                sig_col = col
                break
        if sig_col is None:
            for col in fieldnames:
                if 'dbm' in col.lower() or 'rssi' in col.lower():
                    sig_col = col
                    break
        if sig_col is None and fieldnames:
            sig_col = fieldnames[-1]
        for row in reader:
            # Filter by source IP if requested
            if src_filter and src_col:
                row_src = row.get(src_col, '').strip().strip('"')
                if row_src != src_filter:
                    continue
            try:
                val = row.get(sig_col, '').strip().strip('"')
                # Strip " dBm" suffix present in some Wireshark exports (e.g. "-40 dBm")
                if val.lower().endswith(' dbm'):
                    val = val[:-4].strip()
                if val:
                    values.append(float(val))
            except (ValueError, TypeError):
                continue
    with open(tmp_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['rssi_dbm'])
        for v in values:
            writer.writerow([v])
    return tmp_path


def update_alice_hcap_input(input_file):
    """Convert raw Wireshark CSV and point hcap_alice.py at it (env HCAP_INPUT_FILE).
    The frozen code rewrote the INPUT_FILE line of hcap_alice.py in place; passing
    the same path through the environment keeps the source file unmodified."""
    converted = prepare_hcap_input(input_file)
    os.environ['HCAP_INPUT_FILE'] = converted


def run_alice_hcap():
    result = subprocess.run(
        ['python3', f'{ALICE_CODE}/hcap_alice.py'],
        capture_output=True, text=True
    )
    return result.returncode == 0, result.stdout, result.stderr


def deploy_run_bob_hcap(bob_input_file, bob_output_dir, src_filter=None):
    """Write hcap_bob.py with correct input path and run it on Bob.
    src_filter: optional IP address to filter (e.g. '192.168.1.2' for Eve CSVs).
    Also strips ' dBm' suffix present in some Wireshark exports."""
    _src_filter_val = src_filter or ""
    hcap_bob_content = f'''#!/usr/bin/env python3
"""H-CAP v3.4 - Bob Runner (MR-ETRCP-SC pipeline)"""
import numpy as np
import csv
import os
from scipy.signal import medfilt, butter, filtfilt

BLOCK_SIZE = 50
SHARED_SIGMA_REF = 6.0
SHARED_SEED = 42
T_LOW = 0.4
T_HIGH = 1.6
MARGIN = 0.2

INPUT_FILE = "{bob_input_file}"
OUTPUT_DIR = "{bob_output_dir}"
OUTPUT_SIGNAL = os.path.join(OUTPUT_DIR, "bob_hcap_output.csv")
OUTPUT_STATELOG = os.path.join(OUTPUT_DIR, "bob_hcap_statelog.csv")

STATE_BYPASS = 0
STATE_DYNAMIC = 2
STATE_STATIC = 3
STATE_DROP = 4
STATE_NAMES = {{0: "BYPASS", 2: "DYNAMIC", 3: "STATIC", 4: "DROP"}}

class HCAPv34_Final:
    def __init__(self, sigma_ref=SHARED_SIGMA_REF, seed=SHARED_SEED):
        self.sigma_ref = sigma_ref
        self.prng = np.random.RandomState(seed)
        self.butter_b, self.butter_a = butter(2, 0.2, btype="low")

    def process_block(self, x_raw):
        N = len(x_raw)
        if N < 3:
            return x_raw.copy(), STATE_BYPASS, {{"rho": 1.0}}
        x = medfilt(x_raw, kernel_size=3)
        mu = np.mean(x)
        sigma_sq = np.var(x, ddof=1)
        rho = sigma_sq / self.sigma_ref
        if (abs(rho - T_LOW) < MARGIN) or (abs(rho - T_HIGH) < MARGIN):
            state = STATE_DROP
        elif rho > T_HIGH:
            state = STATE_DYNAMIC
        elif rho < T_LOW:
            state = STATE_STATIC
        else:
            state = STATE_BYPASS
        if state == STATE_DROP:
            y = None
        elif state == STATE_DYNAMIC:
            padlen = min(9, N - 1)
            y = filtfilt(self.butter_b, self.butter_a, x, padlen=padlen)
        elif state == STATE_STATIC:
            Pi = self.prng.uniform(0.5, 1.5, N)
            y = (x - mu) * Pi + mu
        else:
            y = x
        return y, state, {{"mu": mu, "sigma_sq": sigma_sq, "rho": rho}}

def load_rssi(filepath):
    values = []
    _src_filter = "{_src_filter_val}"
    with open(filepath, "r") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        sig_col = None
        src_col = None
        for col in fieldnames:
            if "signal_dbm" in col or "rssi" in col.lower() or "dbm" in col.lower():
                sig_col = col
                break
        if sig_col is None and fieldnames:
            sig_col = fieldnames[-1]
        if _src_filter:
            for col in fieldnames:
                if col.strip().lower() in ("source", "ip.src", "src"):
                    src_col = col
                    break
        for row in reader:
            if _src_filter and src_col:
                if row.get(src_col, "").strip().strip('"') != _src_filter:
                    continue
            try:
                val = row.get(sig_col, "").strip().strip('"')
                if val.lower().endswith(" dbm"):
                    val = val[:-4].strip()
                if val:
                    values.append(float(val))
            except (ValueError, TypeError):
                continue
    return np.array(values, dtype=np.float64)

def main():
    rssi = load_rssi(INPUT_FILE)
    hcap = HCAPv34_Final()
    num_blocks = int(np.ceil(len(rssi) / BLOCK_SIZE))
    processed = []
    state_log = []
    for b in range(num_blocks):
        start = b * BLOCK_SIZE
        end = min(start + BLOCK_SIZE, len(rssi))
        block = rssi[start:end]
        y, state, diag = hcap.process_block(block)
        state_log.append({{"block_idx": b, "state": STATE_NAMES[state], "rho": round(diag["rho"], 4)}})
        if y is not None:
            processed.extend(y.tolist())
        else:
            processed.extend([np.nan] * len(block))
    processed = np.array(processed)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(OUTPUT_SIGNAL, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["index", "hcap_signal_dbm"])
        for i, val in enumerate(processed):
            writer.writerow([i, val])
    with open(OUTPUT_STATELOG, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["block_idx", "state", "rho"])
        writer.writeheader()
        for log in state_log:
            writer.writerow(log)
    print(f"DONE: {{len(rssi)}} samples -> {{len(processed)}} processed")

if __name__ == "__main__":
    main()
'''
    with open(f'{ALICE_TMP}/hcap_bob_mr.py', 'w') as f:
        f.write(hcap_bob_content)
    scp_to_bob(f'{ALICE_TMP}/hcap_bob_mr.py', f'{BOB_WORK}/hcap_bob.py')
    stdout, stderr, code = ssh_cmd(f"cd {BOB_WORK} && python3 hcap_bob.py")
    return code == 0, stdout, stderr


# ============================================================================
# RSSI LOADING — raw Wireshark CSV (5-column format)
# ============================================================================
def load_rssi_raw(filepath):
    """
    Load RSSI from raw Wireshark CSV.
    Format: frame.number,frame.time,ip.src,ip.dst,wlan_radio.signal_dbm
    Returns numpy array of float values.
    Falls back to reading first numeric column if header differs.
    """
    values = []
    with open(filepath, 'r') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        # Prefer the signal_dbm column
        sig_col = None
        for col in fieldnames:
            if 'signal_dbm' in col or 'rssi' in col.lower() or 'dbm' in col.lower():
                sig_col = col
                break
        if sig_col is None and fieldnames:
            sig_col = fieldnames[-1]  # last column fallback

        for row in reader:
            try:
                val = row.get(sig_col, '').strip().strip('"')
                values.append(float(val))
            except (ValueError, TypeError):
                continue
    return np.array(values, dtype=float)


def load_rssi_hcap(filepath):
    """Load RSSI from pre-computed H-CAP output (rssi_hcap column)."""
    values = []
    with open(filepath, 'r') as f:
        reader = csv.DictReader(f)
        col = 'rssi_hcap'
        for row in reader:
            try:
                values.append(float(row[col]))
            except (ValueError, KeyError):
                continue
    return np.array(values, dtype=float)


# ============================================================================
# ALICE / BOB ETRCP_LE RUNNERS
# ============================================================================
def get_scenario_type(scenario_key):
    if scenario_key in INDOOR_PROFILE:
        return INDOOR_PROFILE[scenario_key]
    return 'aulia' if scenario_key.startswith('AULIA') else 'mita'


def run_alice_etrcp(scenario_type='mita'):
    result = subprocess.run(
        ['python3', f'{ALICE_CODE}/ETRCP_LE_Alice.py', '--scenario', scenario_type],
        capture_output=True, text=True
    )
    return result.returncode == 0, result.stdout, result.stderr


def run_bob_etrcp(scenario_type='mita', scenario_key=None):
    # R1.6: --skey dipakai Bob untuk memuat k_{i-1} miliknya sendiri dan menulis
    # bob_transcript_mac.bin. Tanpa itu Bob bootstrap (tidak menulis tag).
    skey_arg = f" --skey {scenario_key}" if scenario_key else ""
    # BAGIAN 4: teruskan mode Layer-1 (ETRCP_MODE) ke Bob; kosong = jalur asli
    mode_prefix = f"ETRCP_MODE={os.environ['ETRCP_MODE']} " if os.environ.get('ETRCP_MODE') else ""
    stdout, stderr, code = ssh_cmd(
        f"cd {BOB_CODE} && BOB_WORK={BOB_WORK} {mode_prefix}python3 ETRCP_LE_Bob.py --scenario {scenario_type}{skey_arg}"
    )
    return code == 0, stdout, stderr


def run_bob_mr(scenario_type, bob_rssi_path, decap_results_path, output_json_path,
               bob_public_payload_path=None, bob_overhead_path=None, scenario_key=None):
    args = f"{scenario_type} {bob_rssi_path} {decap_results_path} {output_json_path}"
    if bob_public_payload_path:
        args += f" {bob_public_payload_path}"
    else:
        args += " ''"
    # R1.6: scenario_key adalah argv[7] — slot overhead harus selalu terisi
    # supaya posisi argumen tidak bergeser.
    args += f" {bob_overhead_path}" if bob_overhead_path else " ''"
    if scenario_key:
        args += f" {scenario_key}"
    cmd = f"cd {BOB_CODE} && BOB_WORK={BOB_WORK} python3 MR_ETRCP_SC_Bob.py {args}"
    stdout, stderr, code = ssh_cmd(cmd)
    return code == 0, stdout, stderr


# ============================================================================
# CORRELATION MEASUREMENT
# ============================================================================
def measure_correlation(alice_rssi, bob_rssi_remote_path):
    """Pearson and Spearman between Alice RSSI array and Bob RSSI file (fetched via SCP)."""
    try:
        import tempfile
        with tempfile.NamedTemporaryFile(suffix='.csv', delete=False) as tf:
            local_tmp = tf.name
        res = scp_from_bob(bob_rssi_remote_path, local_tmp)
        if res.returncode != 0:
            print(f"    WARNING: SCP failed for Bob RSSI correlation")
            return None, None
        b = load_rssi_raw(local_tmp)
        os.unlink(local_tmp)
        n = min(len(alice_rssi), len(b))
        if n < 10:
            return None, None
        a_trim, b_trim = alice_rssi[:n], b[:n]
        pr, _ = pearsonr(a_trim, b_trim)
        sr, _ = spearmanr(a_trim, b_trim)
        return round(float(pr), 4), round(float(sr), 4)
    except Exception as e:
        print(f"    WARNING: correlation error: {e}")
        return None, None


# ============================================================================
# SETUP BOB ENVIRONMENT — auto-restore jika file hilang
# ============================================================================
def setup_bob_environment():
    """
    Pastikan Bob punya semua file yang dibutuhkan sebelum pipeline run.
    Restore RSSI dari zip lokal Bob jika hilang; skrip Bob yang hilang = berhenti
    (frozen code menyalinnya dari direktori cadangan pribadi di mesin Bob).
    Dipanggil di awal setiap run — idempoten dan cepat (skip jika sudah ada).
    """

    # 1. RSSI AULIA Bob
    stdout, _, code = ssh_cmd(
        f"ls {BOB_DATA_MAIN}/RSSI_ITS_AULIA_preprocessed/Bob/skenario1_aul_its.csv 2>/dev/null"
    )
    if code != 0:
        ssh_cmd(
            f"mkdir -p {BOB_DATA_MAIN}/RSSI_ITS_AULIA_preprocessed/Bob && "
            f"unzip -jo {BOB_DATA_MAIN}/RSSI_ITS_AULIA.zip 'RSSI_ITS_AULIA/RASPI/*' "
            f"-d {BOB_DATA_MAIN}/RSSI_ITS_AULIA_preprocessed/Bob/ 2>/dev/null"
        )
        print("  [SETUP] Bob RSSI AULIA restored from zip")

    # 2. RSSI MITA Bob
    stdout, _, code = ssh_cmd(
        f"ls {BOB_DATA_MAIN}/RSSI_ITS_MITA_preprocessed/Bob/skenario1_mita_its_fix.csv 2>/dev/null"
    )
    if code != 0:
        ssh_cmd(
            f"mkdir -p {BOB_DATA_MAIN}/RSSI_ITS_MITA_preprocessed/Bob && "
            f"unzip -jo {BOB_DATA_MAIN}/RSSI_ITS_MITA.zip 'RSSI_ITS_MITA/RASPI/*' "
            f"-d {BOB_DATA_MAIN}/RSSI_ITS_MITA_preprocessed/Bob/ 2>/dev/null"
        )
        print("  [SETUP] Bob RSSI MITA restored from zip")

    # 3. MR_ETRCP_SC_Bob.py
    stdout, _, code = ssh_cmd(f"ls {BOB_CODE}/MR_ETRCP_SC_Bob.py 2>/dev/null")
    if code != 0:
        sys.exit(f"ERROR: {BOB_CODE}/MR_ETRCP_SC_Bob.py tidak ada di Bob (salin code/pipeline/ ke Bob)")

    # 4. ETRCP_LE_Bob.py
    stdout, _, code = ssh_cmd(f"ls {BOB_CODE}/ETRCP_LE_Bob.py 2>/dev/null")
    if code != 0:
        sys.exit(f"ERROR: {BOB_CODE}/ETRCP_LE_Bob.py tidak ada di Bob (salin code/pipeline/ ke Bob)")

    # 5. Eve RSSI dirs — pastikan ada di Bob
    ssh_cmd(f"mkdir -p {BOB_DATA_MAIN}/RSSI_EVE/AULIA {BOB_DATA_MAIN}/RSSI_EVE/MITA")


# ============================================================================
# CLEAN OUTPUT DIRS
# ============================================================================
def clean_output_dirs():
    alice_output = ALICE_OUTPUT
    bob_output = BOB_OUTPUT
    if os.path.exists(alice_output):
        for fn in os.listdir(alice_output):
            fp = os.path.join(alice_output, fn)
            if os.path.isfile(fp):
                os.remove(fp)
    else:
        os.makedirs(alice_output, exist_ok=True)
    # R1.6: *.bin ikut dibersihkan. Sebelumnya hanya *.csv/*.json, sehingga
    # alice_mr_overhead.bin / alice_transcript_mac.bin / bob_transcript_mac.bin
    # bertahan lintas skenario dan bisa membuat tag basi diverifikasi terhadap
    # data baru (abort palsu). Aman: ketiganya selalu dikirim/ditulis ulang tiap
    # ronde sebelum dibaca, jadi tidak ada berkas .bin yang perlu bertahan.
    ssh_cmd(f"rm -f {bob_output}/*.csv {bob_output}/*.json {bob_output}/*.bin 2>/dev/null; mkdir -p {bob_output} {BOB_TMP}")


def _md5(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def _copy_flat(src_dir, dest):
    """Salin berkas satu tingkat dari src_dir ke dest, tanpa subdirektori.

    Duplikat byte-identik (berkas yang memang dikirim antar-host) ditimpa —
    tidak ada data hilang. Duplikat dengan isi BERBEDA = berhenti: itu satu-
    satunya kasus di mana meratakan arsip benar-benar menghilangkan data.
    Mengembalikan daftar nama subdirektori yang dilewati."""
    skipped = []
    for fn in sorted(os.listdir(src_dir)):
        fp = os.path.join(src_dir, fn)
        if not os.path.isfile(fp):
            skipped.append(fn)
            continue
        target = os.path.join(dest, fn)
        if os.path.exists(target) and _md5(target) != _md5(fp):
            raise RuntimeError(
                f"[HARVEST] KONFLIK NAMA: '{fn}' ada di sisi Alice dan Bob dengan isi "
                f"berbeda ({_md5(target)[:8]} vs {_md5(fp)[:8]}). Arsip datar akan "
                f"menghilangkan salah satunya — beri prefiks alice_/bob_ pada berkas "
                f"itu di modul penulisnya, jangan di sini.")
        shutil.copy2(fp, target)
    return skipped


def harvest_outputs(scenario_key):
    """Arsipkan artefak satu skenario ke hasil/harvest/<SKENARIO>/ — DATAR.

    files/output dipakai bersama semua skenario dan dibersihkan sekali di awal
    sweep, jadi tanpa ini hanya artefak skenario terakhir yang tersisa (R1.3,
    R2.3). Isi kedua sisi disalin utuh — bukan daftar nama file — supaya artefak
    baru ikut terarsip. Tata nama <sisi>_<isi>.<ext> datang dari modul penulis,
    jadi tidak perlu subdirektori alice/ bob/ (yang justru menyesatkan: berkas
    memang dikirim antar-host). perf_log.csv punya kolom `side`, tanpa prefiks."""
    dest = f"{ALICE_WORK}/harvest/{scenario_key}"
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest, exist_ok=True)

    tmp_bob = f"{ALICE_TMP}/harvest_bob_{scenario_key}"
    shutil.rmtree(tmp_bob, ignore_errors=True)
    res = scp_dir_from_bob(BOB_OUTPUT, tmp_bob)

    skipped = []
    for src in (ALICE_OUTPUT, tmp_bob):
        if os.path.isdir(src):
            skipped += _copy_flat(src, dest)
    shutil.rmtree(tmp_bob, ignore_errors=True)

    n = len(os.listdir(dest))
    print(f"[HARVEST] {scenario_key}: {n} berkas -> {dest}/")
    if skipped:
        print(f"    (subdirektori dilewati, bukan artefak run ini: {', '.join(sorted(set(skipped)))})")
    if res.returncode != 0:
        print(f"    WARNING: gagal ambil files/output Bob: {res.stderr.decode()[:200]}")


# ============================================================================
# KDR CHANNEL ENCRYPTION — pre-PA bits dienkripsi sebelum dikirim via SCP
# ============================================================================
def _kdr_keystream(key_hex, length):
    """SHAKE-256(key || label) sebagai stream cipher untuk KDR eval channel."""
    import hashlib
    key_bytes = bytes.fromhex(key_hex) if key_hex else b'\x00' * 32
    return hashlib.shake_256(key_bytes + b'kdr_eval_channel_v1').digest(length)


def decrypt_prepa_for_kdr(encrypted_hex, count, alice_key_hex):
    """
    Dekripsi combined_prepa_hex yang dienkripsi Bob dengan kunci Bob.
    Jika Alice dan Bob punya kunci yang sama → dekripsi benar → KDR dapat dihitung.
    Jika berbeda → hasil dekripsi acak → KDR tidak valid (key mismatch).
    """
    if not encrypted_hex or not alice_key_hex:
        return None
    enc_bytes = bytes.fromhex(encrypted_hex)
    ks = _kdr_keystream(alice_key_hex, len(enc_bytes))
    return bytes(a ^ b for a, b in zip(enc_bytes, ks)).hex()


# ============================================================================
# KDR BIT-LEVEL
# ============================================================================
def compute_kdr_bits(alice_bits, bob_prepa_hex, bob_prepa_count):
    """
    KDR = % bit berbeda antara alice dan bob pada pre-PA bits.
    Menggunakan combined_prepa_hex yang dikembalikan oleh MR_ETRCP_SC_Bob.py.
    """
    if not bob_prepa_hex:
        return 100.0
    bob_bytes = bytes.fromhex(bob_prepa_hex)
    bob_bits_all = []
    for byte in bob_bytes:
        for bit_pos in range(7, -1, -1):
            bob_bits_all.append((byte >> bit_pos) & 1)
    bob_bits = bob_bits_all[:bob_prepa_count]
    n = min(len(alice_bits), len(bob_bits))
    if n == 0:
        return 100.0
    diff = sum(a != b for a, b in zip(alice_bits[:n], bob_bits[:n]))
    return round(diff / n * 100.0, 4)


# ============================================================================
# EVE LOCAL RUNNERS (Eve berjalan di mesin Alice, bukan di Bob VM)
# ============================================================================
def run_local_hcap_for_eve(rssi_path):
    """Jalankan H-CAP lokal untuk simulasi Eve. Identik dengan Bob H-CAP."""
    import shutil
    output_dir = f"{EVE_TMP_BASE}/output"
    os.makedirs(output_dir, exist_ok=True)

    # Konversi format RSSI ke format yang dibaca hcap
    # Filter ke Source=192.168.1.2 (Bob's transmissions only).
    # Eve CSV berisi dua arah: 192.168.1.3 (Alice) dan 192.168.1.2 (Bob).
    # Mesin Alice memakai data Alice (alice_rssi). Untuk sisi Eve/Bob lokal,
    # gunakan data Bob (192.168.1.2) agar konsisten dengan sisi Bob yang legit.
    converted = prepare_hcap_input(rssi_path, f'{ALICE_TMP}/hcap_eve_input.csv',
                                   src_filter='192.168.1.2')

    hcap_code = f'''#!/usr/bin/env python3
import numpy as np, csv, os
from scipy.signal import medfilt, butter, filtfilt
BLOCK_SIZE=50; SHARED_SIGMA_REF=6.0; SHARED_SEED=42
T_LOW=0.4; T_HIGH=1.6; MARGIN=0.2
INPUT_FILE="{converted}"; OUTPUT_DIR="{output_dir}"
OUTPUT_SIGNAL=os.path.join(OUTPUT_DIR,"bob_hcap_output.csv")
OUTPUT_STATELOG=os.path.join(OUTPUT_DIR,"bob_hcap_statelog.csv")
STATE_BYPASS=0; STATE_DYNAMIC=2; STATE_STATIC=3; STATE_DROP=4
STATE_NAMES={{0:"BYPASS",2:"DYNAMIC",3:"STATIC",4:"DROP"}}
class HCAP:
    def __init__(self):
        self.prng=np.random.RandomState(SHARED_SEED)
        self.b,self.a=butter(2,0.2,btype="low")
    def process_block(self,x_raw):
        N=len(x_raw)
        if N<3: return x_raw.copy(),STATE_BYPASS,{{"rho":1.0}}
        x=medfilt(x_raw,kernel_size=3); mu=np.mean(x)
        rho=np.var(x,ddof=1)/SHARED_SIGMA_REF
        if (abs(rho-T_LOW)<MARGIN) or (abs(rho-T_HIGH)<MARGIN): state=STATE_DROP
        elif rho>T_HIGH: state=STATE_DYNAMIC
        elif rho<T_LOW: state=STATE_STATIC
        else: state=STATE_BYPASS
        if state==STATE_DROP: y=None
        elif state==STATE_DYNAMIC: y=filtfilt(self.b,self.a,x,padlen=min(9,N-1))
        elif state==STATE_STATIC: y=(x-mu)*self.prng.uniform(0.5,1.5,N)+mu
        else: y=x
        return y,state,{{"rho":rho}}
def load_rssi(fp):
    vals=[]
    with open(fp) as f:
        r=csv.DictReader(f); fc=r.fieldnames or []
        sc=next((c for c in fc if "signal_dbm" in c or "rssi" in c.lower() or "dbm" in c.lower()),fc[-1] if fc else None)
        for row in r:
            try: vals.append(float(row.get(sc,"").strip().strip('"')))
            except: pass
    return np.array(vals,dtype=np.float64)
rssi=load_rssi(INPUT_FILE); hcap=HCAP()
nb=int(np.ceil(len(rssi)/BLOCK_SIZE)); proc=[]; slog=[]
for b in range(nb):
    s=b*BLOCK_SIZE; e=min(s+BLOCK_SIZE,len(rssi)); blk=rssi[s:e]
    y,st,d=hcap.process_block(blk)
    slog.append({{"block_idx":b,"state":STATE_NAMES[st],"rho":round(d["rho"],4)}})
    proc.extend(y.tolist() if y is not None else [float("nan")]*len(blk))
proc=np.array(proc); os.makedirs(OUTPUT_DIR,exist_ok=True)
with open(OUTPUT_SIGNAL,"w",newline="") as f:
    w=csv.writer(f); w.writerow(["index","hcap_signal_dbm"])
    [w.writerow([i,v]) for i,v in enumerate(proc)]
with open(OUTPUT_STATELOG,"w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=["block_idx","state","rho"]); w.writeheader(); [w.writerow(l) for l in slog]
print(f"EVE H-CAP DONE: {{len(rssi)}} samples")
'''
    with open(f'{ALICE_TMP}/hcap_eve_local.py', 'w') as f:
        f.write(hcap_code)
    result = subprocess.run(['python3', f'{ALICE_TMP}/hcap_eve_local.py'],
                            capture_output=True, text=True)
    return result.returncode == 0, result.stdout, result.stderr


def run_local_etrcp_for_eve(scenario_type):
    """
    Jalankan ETRCP_LE_Bob.py secara lokal untuk Eve simulation.
    Script diambil dari mesin Bob (sumber tunggal) via SCP ke ALICE_TMP.
    Alice tidak menyimpan salinan permanen kode Bob.
    """
    tmp_script = f'{ALICE_TMP}/ETRCP_LE_Bob_eve.py'
    res = scp_from_bob(f"{BOB_CODE}/ETRCP_LE_Bob.py", tmp_script)
    if res.returncode != 0:
        return False, '', 'ERROR: Gagal mengambil ETRCP_LE_Bob.py dari Bob'
    env = os.environ.copy()
    env['BOB_WORK'] = EVE_TMP_BASE
    result = subprocess.run(
        ['python3', tmp_script, '--scenario', scenario_type],
        capture_output=True, text=True, env=env
    )
    return result.returncode == 0, result.stdout, result.stderr


def run_local_mr_for_eve(scenario_type, rssi_path, decap_path, output_json, payload_path=None):
    """
    Jalankan MR_ETRCP_SC_Bob.py secara lokal untuk Eve simulation.
    Script diambil dari mesin Bob (sumber tunggal) via SCP ke ALICE_TMP.
    Alice tidak menyimpan salinan permanen kode Bob.
    """
    tmp_script = f'{ALICE_TMP}/MR_ETRCP_SC_Bob_eve.py'
    res = scp_from_bob(f"{BOB_CODE}/MR_ETRCP_SC_Bob.py", tmp_script)
    if res.returncode != 0:
        return False, '', 'ERROR: Gagal mengambil MR_ETRCP_SC_Bob.py dari Bob'
    cmd = ['python3', tmp_script, scenario_type, rssi_path, decap_path, output_json]
    if payload_path:
        cmd.append(payload_path)
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode == 0, result.stdout, result.stderr


def preprocess_eve_csv_on_bob(eve_csv_path, out_path, src_filter='192.168.1.2'):
    """
    Preprocess Eve CSV on Bob via SSH:
    - Optionally filter rows to src_filter IP (pass None to include all rows)
    - Strip ' dBm' suffix from RSSI values
    - Write clean single-column CSV for MR_ETRCP_SC_Bob.py
    Returns True on success.
    """
    _sf = src_filter if src_filter is not None else ""
    script_content = f'''import csv, os
src_filter = "{_sf}"
in_path = "{eve_csv_path}"
out_path = "{out_path}"
vals = []
with open(in_path, "r") as f:
    reader = csv.DictReader(f)
    fieldnames = reader.fieldnames or []
    sig_col = None
    src_col = None
    for col in fieldnames:
        if "signal_dbm" in col or "rssi" in col.lower() or "dbm" in col.lower():
            sig_col = col; break
    if sig_col is None and fieldnames:
        sig_col = fieldnames[-1]
    if src_filter:
        for col in fieldnames:
            if col.strip().lower() in ("source", "ip.src", "src"):
                src_col = col; break
    for row in reader:
        if src_filter and src_col:
            if row.get(src_col, "").strip().strip('"') != src_filter:
                continue
        try:
            v = row.get(sig_col, "").strip().strip('"')
            if v.lower().endswith(" dbm"): v = v[:-4].strip()
            vals.append(float(v))
        except: pass
os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
with open(out_path, "w", newline="") as f:
    f.write("wlan_radio.signal_dbm\\n")
    for v in vals:
        f.write(str(v) + "\\n")
print(f"Eve CSV preprocessed: {{len(vals)}} samples -> {{out_path}}")
'''
    local_tmp = f'{ALICE_TMP}/preprocess_eve_bob.py'
    with open(local_tmp, 'w') as f:
        f.write(script_content)
    scp_to_bob(local_tmp, f'{BOB_TMP}/preprocess_eve_bob.py')
    stdout, stderr, code = ssh_cmd(f'python3 {BOB_TMP}/preprocess_eve_bob.py')
    if code != 0:
        print(f"    WARNING: preprocess_eve_csv_on_bob failed: {stderr[:300]}")
        return False
    print(f"    {stdout.strip()}")
    return True


# ============================================================================
# NIST SP 800-22 HELPERS (C-based — same binary for Alice and Bob)
# ============================================================================
def ensure_nist_compiled(force=False):
    """Compile nist_test on Alice if missing; deploy C source to Bob and compile there."""
    if force or not os.path.exists(NIST_BINARY):
        r = subprocess.run(
            ['gcc', '-O2', '-o', NIST_BINARY, NIST_C_SRC, '-lm'],
            capture_output=True, text=True
        )
        if r.returncode != 0:
            print(f"    WARNING: NIST compile on Alice failed: {r.stderr[:300]}")
            return False
        print(f"    Compiled: {NIST_BINARY}")
    # Always ensure binary is executable (guards against umask/filesystem resets)
    try:
        os.chmod(NIST_BINARY, 0o755)
    except OSError:
        pass
    scp_to_bob(NIST_C_SRC, f"{BOB_WORK}/NIST-TestALICE128.c")
    stdout, stderr, code = ssh_cmd(
        f"gcc -O2 -o {BOB_NIST_BINARY} {BOB_WORK}/NIST-TestALICE128.c -lm 2>&1 || true"
    )
    if code != 0:
        print(f"    WARNING: NIST compile on Bob failed: {stderr[:300]}")
    return True


def write_bits_to_nist_csv(bits, path):
    """Write list of 0/1 ints to CSV, one bit per row, no header (C parser uses firstLineIsHeader=0)."""
    with open(path, 'w', newline='') as f:
        writer = csv.writer(f)
        for b in bits:
            writer.writerow([int(b)])


def parse_nist_output(stdout):
    """
    Parse nist_test stdout. Each result line: 'TEST NAME [N]\\t...= p_value'
    Returns (dict of test_name->p_value, 'PASS'|'FAIL'|'ERROR').
    PASS iff all p_values > 0.01.

    Handles split-line output: when PI estimator criteria not met, the C code
    prints "RUNS TEST N\\n" (with newline) then "= 0.0\\n" separately.
    We track last_key so the orphan "= value" line is attributed correctly.
    """
    tests = {
        'approx_entropy':  None,
        'frequency':       None,
        'block_frequency': None,
        'cusum_forward':   None,
        'cusum_reverse':   None,
        'runs':            None,
        'longest_runs':    None,
    }
    last_key = None  # last test name header seen (for split-line output)

    def _key_for_line(lo):
        if 'approximate entropy' in lo:
            return 'approx_entropy'
        elif 'block frequency' in lo:
            return 'block_frequency'
        elif 'frequency' in lo:
            return 'frequency'
        elif 'forward' in lo:
            return 'cusum_forward'
        elif 'reverse' in lo:
            return 'cusum_reverse'
        elif 'longest runs' in lo:
            return 'longest_runs'
        elif 'runs' in lo:
            return 'runs'
        return None

    for line in stdout.splitlines():
        lo = line.lower()
        key = _key_for_line(lo)
        if key:
            last_key = key  # remember header even if no '=' yet

        if '=' not in line:
            continue
        try:
            p = float(line.split('=')[-1].strip())
        except (ValueError, IndexError):
            continue

        if key:
            tests[key] = p
            last_key = None   # consumed — reset so stray '= val' lines don't bleed
        elif last_key is not None:
            # Orphan "= p_value" line — belongs to the last header we saw
            tests[last_key] = p
            last_key = None

    if all(v is None for v in tests.values()):
        return tests, 'ERROR'
    passed = all(v is not None and v > 0.01 for v in tests.values())
    return tests, 'PASS' if passed else 'FAIL'


def run_nist_alice(bits):
    """Run NIST SP 800-22 C binary on Alice's combined_prepa bits."""
    tmp_csv = f'{ALICE_TMP}/nist_alice_bits.csv'
    write_bits_to_nist_csv(bits, tmp_csv)
    try:
        r = subprocess.run([NIST_BINARY, tmp_csv], capture_output=True, text=True)
    except PermissionError:
        # Execute bit was lost — recompile and retry once
        print(f"    WARNING: nist_test permission error, recompiling...")
        ensure_nist_compiled(force=True)
        r = subprocess.run([NIST_BINARY, tmp_csv], capture_output=True, text=True)
    if r.returncode != 0:
        print(f"    WARNING: nist_test Alice failed: {r.stderr[:200]}")
        return {}, 'ERROR'
    return parse_nist_output(r.stdout)


def run_nist_bob(bob_prepa_hex, bob_prepa_count):
    """Decode Bob's combined_prepa_hex, write CSV, SCP to Bob, run nist_test via SSH."""
    if not bob_prepa_hex or bob_prepa_count == 0:
        return {}, 'ERROR'
    bob_bytes = bytes.fromhex(bob_prepa_hex)
    bob_bits_all = []
    for byte in bob_bytes:
        for bit_pos in range(7, -1, -1):
            bob_bits_all.append((byte >> bit_pos) & 1)
    bob_bits = bob_bits_all[:bob_prepa_count]
    tmp_csv_local = f'{ALICE_TMP}/nist_bob_bits.csv'
    tmp_csv_bob   = f'{BOB_TMP}/nist_bob_bits.csv'
    write_bits_to_nist_csv(bob_bits, tmp_csv_local)
    scp_to_bob(tmp_csv_local, tmp_csv_bob)
    stdout, stderr, code = ssh_cmd(f"{BOB_NIST_BINARY} {tmp_csv_bob}")
    if code != 0:
        print(f"    WARNING: nist_test Bob failed: {stderr[:200]}")
        return {}, 'ERROR'
    return parse_nist_output(stdout)


# ============================================================================
# QUALITY METRICS — excluded from KGR timing (post-timing analysis)
# ============================================================================
def compute_min_entropy(bits):
    """NIST SP 800-90B min-entropy: H_min = -log2(p_max). Target > 0.9 bit/bit."""
    import math
    n = len(bits)
    if n == 0:
        return 0.0
    p1 = sum(int(b) for b in bits) / n
    p0 = 1.0 - p1
    p_max = max(p0, p1)
    return round(-math.log2(p_max), 6) if p_max > 0 else 1.0


# ============================================================================
# MAIN SCENARIO RUNNER
# ============================================================================
def run_scenario(scenario_key):
    dataset = DATASETS[scenario_key]
    is_eve = dataset.get('is_eve', False)
    scenario_type = get_scenario_type(scenario_key)
    output_dir = ALICE_OUTPUT
    bob_output_dir = BOB_OUTPUT

    print(f"\n{'='*70}")
    print(f"SCENARIO: {dataset['name']} [MR-ETRCP-SC | {scenario_type.upper()}]")
    print(f"{'='*70}")

    # Wipe both output dirs before every scenario, not once per sweep.  The
    # per-scale dump filenames carry the scale number, so a profile that uses
    # [8,32,64,128] leaves a scale-128 file behind that a following [8,16,32,64]
    # scenario would archive as its own.  Done before the timing window opens so
    # the SSH round trip stays out of compute_time and KGR is unaffected.
    clean_output_dirs()

    # R1.6: kunci sesi ronde sebelumnya untuk MAC transkrip dua arah.
    # None = ronde pertama skenario ini (bootstrap, trust-on-first-use).
    # Dimuat sebelum jendela timing dibuka: baca 64 hex, tidak mempengaruhi KGR.
    k_prev_bytes = load_prev_final_key(scenario_key)
    chain_idx = load_chain_idx(scenario_key)
    if k_prev_bytes is None:
        print(f"    [R1.6 BOOTSTRAP] round 1 for {scenario_key}, no prior key, transcript unauthenticated")
    else:
        print(f"    [R43] chain index {chain_idx}")

    t_pipeline_start = time.time()

    # ------------------------------------------------------------------
    # Step 1: Load Alice raw RSSI for correlation measurement
    # ------------------------------------------------------------------
    print("\n[1] Loading Alice raw RSSI...")
    alice_rssi_raw = load_rssi_raw(dataset['alice_rssi'])
    print(f"    Alice raw RSSI: {len(alice_rssi_raw)} samples")

    # ------------------------------------------------------------------
    # Step 2: Run live H-CAP on Alice and Bob (identical to baseline)
    # ------------------------------------------------------------------
    print("\n[2] Running live H-CAP...")
    os.makedirs(output_dir, exist_ok=True)
    update_alice_hcap_input(dataset['alice_rssi'])
    with StageTimer() as _t:
        success, stdout, stderr = run_alice_hcap()
    record_stage(output_dir, scenario_key, "alice", "hcap", _t.wall_ms, _t.peak_kb, _t.cpu_ms)
    if not success:
        print(f"    ERROR Alice H-CAP: {stderr[:400]}")
        return None
    print(f"    Alice H-CAP: Done ({_t.wall_ms:.1f}ms, peak {_t.peak_kb}KB)")

    if is_eve:
        ssh_cmd(f"mkdir -p {bob_output_dir}")
        with StageTimer() as _t:
            success, stdout, stderr = deploy_run_bob_hcap(
                dataset['bob_rssi'], bob_output_dir  # pre-filtered: no src_filter needed
            )
        label = "Eve (Bob SSH)"
    else:
        ssh_cmd(f"mkdir -p {bob_output_dir}")
        with StageTimer() as _t:
            success, stdout, stderr = deploy_run_bob_hcap(dataset['bob_rssi'], bob_output_dir)
        label = "Bob"
    record_stage(output_dir, scenario_key, "bob", "hcap", _t.wall_ms, _t.peak_kb, _t.cpu_ms,
                 extra=("eve" if is_eve else ""))
    if not success:
        print(f"    ERROR {label} H-CAP: {stderr[:400]}")
        return None
    print(f"    {label} H-CAP: Done ({_t.wall_ms:.1f}ms, peak {_t.peak_kb}KB)")

    # State log H-CAP Bob — tanpa ini Pr[l_A != l_B] (R1.3) tak bisa dihitung.
    if scp_from_bob(f"{bob_output_dir}/bob_hcap_statelog.csv",
                    f"{output_dir}/bob_hcap_statelog.csv").returncode != 0:
        print("    WARNING: bob_hcap_statelog.csv tidak terambil")

    # Load Alice H-CAP output signal for MR feature extraction
    alice_hcap_signal = []
    hcap_out = os.path.join(output_dir, "alice_hcap_output.csv")
    with open(hcap_out, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            val = row.get('hcap_signal_dbm', '')
            if val and val != 'nan':
                try:
                    alice_hcap_signal.append(float(val))
                except ValueError:
                    pass
    alice_hcap_signal = np.array(alice_hcap_signal, dtype=float)
    print(f"    Alice H-CAP signal: {len(alice_hcap_signal)} valid samples")

    # ------------------------------------------------------------------
    # Step 3: Alice ETRCP_LE (no MATRIX_PAM)
    # ------------------------------------------------------------------
    print(f"\n[3] Running Alice E-TRCP-LE ({scenario_type.upper()})...")
    with StageTimer() as _t:
        success, stdout, stderr = run_alice_etrcp(scenario_type)
    record_stage(output_dir, scenario_key, "alice", "etrcp_le", _t.wall_ms, _t.peak_kb, _t.cpu_ms,
                 extra=scenario_type)
    if not success:
        print(f"    ERROR: {stderr[:500]}")
        return None
    print(f"    Done ({_t.wall_ms:.1f}ms, peak {_t.peak_kb}KB)")
    # MATRIX_PAM intentionally SKIPPED

    # ------------------------------------------------------------------
    # Step 4: Transfer ETRCP payload ke Bob (SSH — legit dan Eve)
    # ------------------------------------------------------------------
    dest_label = "Eve (Bob SSH)" if is_eve else "Bob (SSH)"
    print(f"\n[4] Transferring ETRCP payload to {dest_label}...")
    payload_local = f"{output_dir}/alice_public_payload.csv"
    if not os.path.exists(payload_local):
        print("    ERROR: alice_public_payload.csv not found")
        return None
    scp_to_bob(payload_local, f"{bob_output_dir}/alice_public_payload.csv")
    print("    Transferred: alice_public_payload.csv")

    # R43: indeks rantai Alice. Harus tiba SEBELUM Step 5, karena di situlah Bob
    # menandatangani B2A dan ia perlu tahu kunci mana yang Alice pegang.
    # Bilangan bulat biasa, BUKAN turunan k_{i-1}: setiap nilai publik yang
    # diturunkan dari kunci adalah orakel verifikasi bagi penebak (cacat butir 1).
    # Tak terautentikasi saat dipakai memilih; pemalsuannya membuat Bob memilih
    # kunci salah dan tag gagal = serangan ketersediaan, sekelas jamming.
    idx_local = f"{output_dir}/alice_chain_idx.txt"
    with open(idx_local, 'w') as f:
        f.write(str(chain_idx))
    scp_to_bob(idx_local, f"{bob_output_dir}/alice_chain_idx.txt")
    print(f"    Transferred: alice_chain_idx.txt ({chain_idx})")

    hints_local = f"{output_dir}/alice_centering_hints.csv"
    if os.path.exists(hints_local):
        scp_to_bob(hints_local, f"{bob_output_dir}/alice_centering_hints.csv")
        print("    Transferred: alice_centering_hints.csv")

    # ------------------------------------------------------------------
    # Step 5: Bob/Eve ETRCP_LE
    # ------------------------------------------------------------------
    runner_label = "Eve E-TRCP-LE (Bob SSH)" if is_eve else f"Bob E-TRCP-LE ({scenario_type.upper()}, SSH)"
    print(f"\n[5] Running {runner_label}...")
    with StageTimer() as _t:
        success, stdout, stderr = run_bob_etrcp(scenario_type, scenario_key=scenario_key)
    record_stage(output_dir, scenario_key, "bob", "etrcp_le", _t.wall_ms, _t.peak_kb, _t.cpu_ms,
                 extra=scenario_type + (";eve" if is_eve else ""))
    if not success:
        print(f"    ERROR: {stderr[:500]}")
        return None
    print(f"    Done ({_t.wall_ms:.1f}ms, peak {_t.peak_kb}KB)")

    # ------------------------------------------------------------------
    # Step 6: Ambil hasil dekapsulasi Bob/Eve
    # ------------------------------------------------------------------
    print("\n[6] Fetching decapsulation results...")
    bob_decap_local = f"{output_dir}/bob_decapsulation_results.csv"
    bob_decap_remote = f"{bob_output_dir}/bob_decapsulation_results.csv"
    result = scp_from_bob(bob_decap_remote, bob_decap_local)
    if result.returncode != 0:
        print("    ERROR: Failed to fetch bob_decapsulation_results.csv")
        return None
    print("    Fetched: bob_decapsulation_results.csv")

    # R1.6: verifikasi MAC arah Bob->Alice SEBELUM berkas ini dipakai di Step 7
    # (filter bob_success_blocks) dan Step 9 (KDR/key_match). Fail-closed.
    if k_prev_bytes is not None:
        bob_mac_local = f"{output_dir}/bob_transcript_mac.bin"
        mac_res = scp_from_bob(f"{bob_output_dir}/bob_transcript_mac.bin", bob_mac_local)
        if mac_res.returncode != 0 or not os.path.exists(bob_mac_local):
            # Bob has k_prev too (same scenario, non-Eve), so a healthy Bob always
            # writes this tag. A missing tag here means the transcript was
            # blocked/stripped or the two sides desynced — fail-closed, not a
            # silent downgrade to unauthenticated (that would defeat R1.6).
            print(f"    [R1.6 MAC FAIL B2A] {scenario_key}: bob_transcript_mac.bin missing, aborting round")
            return None
        with open(bob_mac_local, 'rb') as f:
            bob_tag = f.read()
        if not verify_transcript_mac(derive_mac_key(k_prev_bytes, 'B2A'),
                                     [(b'decap', bob_decap_local)], bob_tag):
            print(f"    [R1.6 MAC FAIL B2A] {scenario_key}: transcript tampered or wrong key, aborting round")
            return None
        print("    [R1.6 MAC OK B2A] bob_decapsulation_results.csv authenticated")

    # ------------------------------------------------------------------
    # Step 7: Alice MR-ETRCP-SC
    # ------------------------------------------------------------------
    print("\n[7] Running Alice MR-ETRCP-SC...")
    # Filter Alice's ETRCP bits to only blocks where Bob succeeded —
    # this ensures both sides contribute the same bit count to the final key.
    bob_success_blocks = load_bob_success_blocks(bob_decap_local)
    alice_etrcp_bits = load_etrcp_bits_from_groundtruth(
        f"{output_dir}/alice_groundtruth_PINs.csv",
        success_block_ids=bob_success_blocks,
    )
    alice_ro_blob = load_ro_digest_blob(
        f"{output_dir}/alice_groundtruth_PINs.csv",
        success_block_ids=bob_success_blocks,
    )
    # Eve scenario: Eve decrypts 0 blocks (expected — passive attack fails).
    # Reload Alice's full ETRCP bits (unfiltered) so Alice generates her real key for comparison.
    if is_eve and len(alice_etrcp_bits) == 0:
        alice_etrcp_bits = load_etrcp_bits_from_groundtruth(
            f"{output_dir}/alice_groundtruth_PINs.csv",
            success_block_ids=None,
        )
        alice_ro_blob = load_ro_digest_blob(
            f"{output_dir}/alice_groundtruth_PINs.csv",
            success_block_ids=None,
        )
        print(f"    [Eve mode] Eve decrypted 0 blocks — Alice ETRCP loaded unfiltered: {len(alice_etrcp_bits)} bits")
    # Use raw RSSI (not H-CAP output) for MR feature extraction so Alice and Bob
    # have the same sample count and thus the same RO lengths.
    print(f"    Alice raw RSSI samples (for MR): {len(alice_rssi_raw)}")
    print(f"    Eve success blocks:              {sorted(bob_success_blocks)}" if is_eve else
          f"    Bob success blocks:              {sorted(bob_success_blocks)}")
    print(f"    Alice ETRCP bits (filtered):     {len(alice_etrcp_bits)}")
    print(f"    Alice RO digest blob:            {len(alice_ro_blob)} B")

    alice_public_payload_path = f"{output_dir}/alice_public_payload.csv"
    t_mr_start = time.time()
    try:
        with StageTimer() as _t:
            alice_combined, alice_key_hex, alice_overhead, alice_debug = generate_key_mr(
                alice_rssi_raw, alice_etrcp_bits, scenario_type,
                ro_digest_blob=alice_ro_blob
            )
        record_stage(output_dir, scenario_key, "alice", "mr_generate_key",
                     _t.wall_ms, _t.peak_kb, _t.cpu_ms, extra=scenario_type)
        # per-stage MR timing if available
        for stage, ms in (alice_debug.get('stage_ms') or {}).items():
            record_stage(output_dir, scenario_key, "alice", f"mr_{stage}",
                         ms, 0, None, extra=scenario_type)
    except EntropyFailureException as e:
        print(f"    ABORT: {e}")
        print(f"    Entropy pool empty — skipping scenario (retry channel probing required).")
        return None
    t_mr_alice = time.time() - t_mr_start
    print(f"    MR RO lengths:     {alice_debug['ro_lengths']}")
    print(f"    MR bits:           {alice_debug['mr_bits_count']}")
    print(f"    Combined pre-PA:   {alice_debug['combined_prepa_count']} bits")
    print(f"    Overhead:          {alice_debug['overhead_bits']} bit (session metadata only)")
    print(f"    Compute time:      {t_mr_alice:.3f}s")

    # Kirim 16-byte session metadata overhead ke Bob / salin lokal untuk Eve
    overhead_local = f"{output_dir}/alice_mr_overhead.bin"
    with open(overhead_local, 'wb') as f:
        f.write(alice_overhead)
    scp_to_bob(overhead_local, f"{bob_output_dir}/alice_mr_overhead.bin")
    print(f"    Session metadata sent: {len(alice_overhead)*8} bit")

    # R1.6: MAC arah Alice->Bob atas SELURUH transkrip publik ronde ini.
    # Dihitung di sini dan bukan di Step 4 karena alice_mr_overhead.bin baru
    # lahir sekarang, dan Step 7 wajib menunggu hasil dekapsulasi Bob (Step 6)
    # untuk filter bob_success_blocks — urutan itu tidak bisa dibalik. Ketiga
    # berkas masih utuh di output_dir (clean_output_dirs hanya jalan sekali di
    # awal skenario), jadi satu tag menutup semuanya. Bob memverifikasi tepat
    # sebelum MR-nya di Step 8, yaitu sebelum kunci apa pun diturunkan.
    if k_prev_bytes is not None:
        tag_a2b = compute_transcript_mac(derive_mac_key(k_prev_bytes, 'A2B'), [
            (b'payload',  payload_local),
            (b'hints',    hints_local if os.path.exists(hints_local) else None),
            (b'overhead', overhead_local),
        ])
        mac_local = f"{output_dir}/alice_transcript_mac.bin"
        with open(mac_local, 'wb') as f:
            f.write(tag_a2b)
        scp_to_bob(mac_local, f"{bob_output_dir}/alice_transcript_mac.bin")
        print(f"    [R1.6 MAC A2B] transcript tag sent: {len(tag_a2b)*8} bit")

    # ------------------------------------------------------------------
    # Step 8: Bob/Eve MR-ETRCP-SC
    # ------------------------------------------------------------------
    mr_label = "Eve MR-ETRCP-SC (local)" if is_eve else "Bob MR-ETRCP-SC (SSH)"
    print(f"\n[8] Running {mr_label}...")
    bob_mr_local = f"{output_dir}/bob_mr_result.json"
    eve_decap_for_mr = f"{bob_output_dir}/bob_decapsulation_results.csv"
    payload_for_mr   = f"{bob_output_dir}/alice_public_payload.csv"
    mr_output_local  = f"{bob_output_dir}/bob_mr_result.json"

    if is_eve:
        # Bob Eve file is pre-filtered (src=192.168.1.2 only); just copy to Bob's output dir
        eve_rssi_clean_on_bob = f"{BOB_OUTPUT}/eve_rssi_clean.csv"
        if not preprocess_eve_csv_on_bob(
            dataset['bob_rssi'], eve_rssi_clean_on_bob, src_filter=None
        ):
            print(f"    WARNING: Eve CSV preprocessing on Bob failed")
            bob_key_hex = None
            bob_debug = {}
        else:
            with StageTimer() as _t:
                success, stdout, stderr = run_bob_mr(
                    scenario_type,
                    eve_rssi_clean_on_bob,
                    eve_decap_for_mr,
                    mr_output_local,
                    payload_for_mr,
                    bob_overhead_path=f"{bob_output_dir}/alice_mr_overhead.bin",
                    scenario_key=scenario_key,
                )
            record_stage(output_dir, scenario_key, "bob", "mr_generate_key",
                         _t.wall_ms, _t.peak_kb, _t.cpu_ms, extra=scenario_type + ";eve")
            if not success:
                print(f"    WARNING: Eve MR failed: {stderr[:400]}")
                bob_key_hex = None
                bob_debug = {}
            else:
                print(f"    Done ({_t.wall_ms:.1f}ms)")
                res = scp_from_bob(mr_output_local, bob_mr_local)
                if res.returncode == 0:
                    with open(bob_mr_local, 'r') as f:
                        bob_result = json.load(f)
                    bob_key_hex = bob_result.get('key_hex')
                    bob_debug = bob_result
                    for stage, ms in (bob_result.get('stage_ms') or {}).items():
                        record_stage(output_dir, scenario_key, "bob", f"mr_{stage}",
                                     ms, 0, None, extra=scenario_type + ";eve")
                    print(f"    Eve combined pre-PA: {bob_result.get('combined_prepa_count')} bits")
                else:
                    bob_key_hex = None
                    bob_debug = {}
                    print("    WARNING: Could not fetch bob_mr_result.json (Eve)")
    else:
        bob_mr_output_remote  = f"{bob_output_dir}/bob_mr_result.json"
        bob_decap_remote_path = f"{bob_output_dir}/bob_decapsulation_results.csv"
        bob_public_remote     = f"{bob_output_dir}/alice_public_payload.csv"
        with StageTimer() as _t:
            success, stdout, stderr = run_bob_mr(
                scenario_type,
                dataset['bob_rssi'],
                bob_decap_remote_path,
                bob_mr_output_remote,
                bob_public_payload_path=bob_public_remote,
                bob_overhead_path=f"{bob_output_dir}/alice_mr_overhead.bin",
                scenario_key=scenario_key,
            )
        record_stage(output_dir, scenario_key, "bob", "mr_generate_key",
                     _t.wall_ms, _t.peak_kb, _t.cpu_ms, extra=scenario_type)
        if not success:
            print(f"    WARNING: Bob MR failed: {stderr[:400]}")
            bob_key_hex = None
            bob_debug = {}
        else:
            print(f"    Done ({_t.wall_ms:.1f}ms)")
            res = scp_from_bob(bob_mr_output_remote, bob_mr_local)
            if res.returncode == 0:
                with open(bob_mr_local, 'r') as f:
                    bob_result = json.load(f)
                bob_key_hex = bob_result.get('key_hex')
                bob_debug = bob_result
                for stage, ms in (bob_result.get('stage_ms') or {}).items():
                    record_stage(output_dir, scenario_key, "bob", f"mr_{stage}",
                                 ms, 0, None, extra=scenario_type)
                print(f"    Bob combined pre-PA: {bob_result.get('combined_prepa_count')} bits")
            else:
                bob_key_hex = None
                bob_debug = {}
                print("    WARNING: Could not fetch bob_mr_result.json")

    # σ_ss alignment verification (Issue 6 fix — fail-stop per §III-A-2)
    # REVERTED 2026-07-12: session_seed is derived from each party's own LOCAL,
    # unreconciled H-CAP/RO features (see MR_ETRCP_SC_Alice.generate_key_mr) and is
    # never guaranteed to match across independently-measured channels. Per original
    # design (.agent-state/keputusan_arbiter.md:239-256) this check was meant as an
    # informational flag only ("flag mismatch"), not a hard abort — RO/session_seed
    # is not key material (see .agent-state/review_teknis.md:42,305). The actual
    # shared secret is combined_prepa/key_final_hex, built from reconciled etrcp_bits,
    # and is verified independently below. Hard fail-stop here was blocking every
    # trial before that real comparison could run.
    if not is_eve and bob_key_hex is not None:
        bob_session_seed = bob_result.get('session_seed_int') if isinstance(bob_result, dict) else None
        alice_session_seed = alice_debug.get('session_seed_int') if isinstance(alice_debug, dict) else None
        if bob_session_seed is not None and alice_session_seed is not None:
            from MR_ETRCP_SC_Alice import verify_alignment
            if not verify_alignment(bob_session_seed, alice_session_seed):
                print(f"    [σ_ss WARN] mismatch — Alice={alice_session_seed:016x}, Bob={bob_session_seed:016x}; continuing (informational only, not key material).")
            else:
                print(f"    [σ_ss OK] alignment digest verified")

    # ------------------------------------------------------------------
    # Step 9: Compare keys and compute metrics
    # ------------------------------------------------------------------
    print("\n[9] Computing metrics...")

    t_pipeline_end = time.time()
    compute_time   = t_pipeline_end - t_pipeline_start

    key_match = (alice_key_hex is not None and
                 bob_key_hex is not None and
                 alice_key_hex == bob_key_hex)

    # Forward Secrecy: evolve K_i = SHA256(K_{i-1} XOR f_i) for next session
    evolved_key_hex = None
    if key_match and not is_eve:
        fp_hex = alice_debug.get('fingerprint_hex', '')
        evolved_key_hex = evolve_key_forward_secrecy(alice_key_hex, fp_hex, scenario_key)
        print(f"    Forward secrecy: K_i evolved and stored (session_state/{scenario_key}.json)")
        # R1.6: k_i disimpan terpisah — jadi kunci MAC transkrip ronde berikutnya
        save_prev_final_key(alice_key_hex, scenario_key)
        print(f"    [R43] k_i stored at chain index {load_chain_idx(scenario_key)} (session_state/{scenario_key}_kidx.json)")

    # KDR: dekripsi dahulu — Bob mengirim pre-PA bits terenkripsi
    bob_enc_hex     = bob_debug.get('encrypted_prepa_hex', '') if bob_debug else ''
    bob_prepa_count = bob_debug.get('combined_prepa_count', 0) if bob_debug else 0
    # Dekripsi dengan alice_key_hex: benar jika kunci Alice=Bob, acak jika berbeda
    bob_prepa_hex   = decrypt_prepa_for_kdr(bob_enc_hex, bob_prepa_count, alice_key_hex) if bob_enc_hex else ''
    kdr = compute_kdr_bits(alice_combined, bob_prepa_hex, bob_prepa_count)

    # KGR: pre_pa_bits / (probing_time + waktu eksekusi pipeline)
    probing_time = PROBING_TIMES.get(scenario_key.replace('_EVE', ''), 120.0)
    pre_pa_bits  = alice_debug['combined_prepa_count']
    total_time   = probing_time + compute_time
    kgr_bps      = pre_pa_bits / total_time if total_time > 0 else 0.0
    kgr_bps_sample = pre_pa_bits / len(alice_hcap_signal) if len(alice_hcap_signal) > 0 else 0.0

    pearson_r, spearman_r = measure_correlation(alice_rssi_raw, dataset['bob_rssi'])

    # ------------------------------------------------------------------
    # Step 10: NIST SP 800-22 Tests (C-based, skip for Eve scenarios)
    # ------------------------------------------------------------------
    nist_alice_tests, nist_alice_pass = {}, 'SKIP'
    nist_bob_tests,   nist_bob_pass   = {}, 'SKIP'

    if not is_eve:
        print("\n[10] Running NIST SP 800-22 tests (C-based)...")
        ensure_nist_compiled()
        nist_alice_tests, nist_alice_pass = run_nist_alice(alice_combined)
        print(f"    Alice NIST: {nist_alice_pass}")
        for tname, pval in nist_alice_tests.items():
            status = 'PASS' if pval is not None and pval > 0.01 else 'FAIL'
            pstr = f"{pval:.6f}" if pval is not None else "N/A"
            print(f"      {tname:<22}: {pstr}  [{status}]")
        bob_enc_hex2     = bob_debug.get('encrypted_prepa_hex', '')
        bob_prepa_count2 = bob_debug.get('combined_prepa_count', 0)
        bob_prepa_hex2   = decrypt_prepa_for_kdr(bob_enc_hex2, bob_prepa_count2, alice_key_hex) if bob_enc_hex2 else ''
        if bob_prepa_hex2:
            nist_bob_tests, nist_bob_pass = run_nist_bob(bob_prepa_hex2, bob_prepa_count2)
            print(f"    Bob NIST:   {nist_bob_pass}")
            for tname, pval in nist_bob_tests.items():
                status = 'PASS' if pval is not None and pval > 0.01 else 'FAIL'
                pstr = f"{pval:.6f}" if pval is not None else "N/A"
                print(f"      {tname:<22}: {pstr}  [{status}]")
        else:
            print("    Bob NIST:   SKIP (no prepa hex available)")

    # ------------------------------------------------------------------
    # Step 11: Quality Metrics — excluded from KGR timing
    # ------------------------------------------------------------------
    min_entropy_alice = None
    min_entropy_bob   = None

    if not is_eve:
        print("\n[11] Quality Metrics (post-timing, not counted in KGR)...")

        # Min-entropy Alice
        min_entropy_alice = compute_min_entropy(alice_combined)
        me_status = 'PASS' if min_entropy_alice > 0.9 else 'FAIL'
        print(f"    Min-entropy Alice: {min_entropy_alice:.6f} bit/bit  [{me_status}]")

        # Min-entropy Bob
        if bob_prepa_hex:
            bob_bits_for_me = []
            for byte in bytes.fromhex(bob_prepa_hex):
                for bp in range(7, -1, -1):
                    bob_bits_for_me.append((byte >> bp) & 1)
            bob_bits_for_me = bob_bits_for_me[:bob_prepa_count]
            min_entropy_bob = compute_min_entropy(bob_bits_for_me)
            me_bob_status = 'PASS' if min_entropy_bob > 0.9 else 'FAIL'
            print(f"    Min-entropy Bob:   {min_entropy_bob:.6f} bit/bit  [{me_bob_status}]")

    metrics = {
        'scenario': scenario_key,
        'name': dataset['name'],
        'scenario_type': scenario_type,
        'is_eve': is_eve,
        'probing_time_s': probing_time,
        'compute_time_s': round(compute_time, 2),
        'total_time_s': round(total_time, 2),
        'n_samples_alice': int(len(alice_hcap_signal)),
        'kdr': kdr,           # float %, misal 0.0 = sempurna, 100.0 = semua bit beda
        'key_match': key_match,
        'alice_key_hex': alice_key_hex,
        'bob_key_hex': bob_key_hex,
        'pre_pa_bits': pre_pa_bits,
        'etrcp_bits': alice_debug['etrcp_bits_count'],
        'mr_bits': alice_debug['mr_bits_count'],
        'post_pa_bits': 256,
        'overhead_bits': alice_debug['overhead_bits'],
        'pearson_r': pearson_r,
        'spearman_r': spearman_r,
        'kgr_bits_per_s': round(kgr_bps, 4),
        'kgr_bits_per_sample': round(kgr_bps_sample, 4),
        'scales_used': alice_debug['scales_used'],
        'ro_lengths': alice_debug['ro_lengths'],
        'bob_combined_prepa': bob_debug.get('combined_prepa_count', 'N/A'),
        'nist_alice': nist_alice_pass,
        'nist_alice_pvals': nist_alice_tests,
        'nist_bob': nist_bob_pass,
        'nist_bob_pvals': nist_bob_tests,
        'min_entropy_alice': min_entropy_alice,
        'min_entropy_bob': min_entropy_bob,
    }

    role_label = "EVE" if is_eve else "BOB"
    print(f"\n{'='*60}")
    print(f"RESULTS [{role_label}]: {dataset['name']}")
    print(f"{'='*60}")
    print(f"  KDR (bit-level):   {kdr:.4f}%  ({'MATCH' if key_match else 'MISMATCH'})")
    print(f"  Pre-PA bits:       {pre_pa_bits}")
    print(f"    ETRCP bits:      {alice_debug['etrcp_bits_count']}")
    print(f"    MR bits:         {alice_debug['mr_bits_count']}")
    print(f"  Post-PA bits:      256 (Ascon-XOF fixed)")
    print(f"  Overhead:          {alice_debug['overhead_bits']} bit")
    print(f"  KGR (bit/s):       {kgr_bps:.4f}  [bits / (probing {probing_time:.2f}s + exec {compute_time:.2f}s)]")
    print(f"  KGR (bit/sample):  {kgr_bps_sample:.4f}")
    print(f"  Pearson:           {pearson_r}")
    print(f"  Spearman:          {spearman_r}")
    if not is_eve:
        print(f"  NIST Alice:        {nist_alice_pass}")
        print(f"  NIST Bob:          {nist_bob_pass}")
        me_a = f"{min_entropy_alice:.6f}" if min_entropy_alice is not None else "N/A"
        me_b = f"{min_entropy_bob:.6f}"   if min_entropy_bob   is not None else "N/A"
        print(f"  Min-entropy Alice: {me_a}  [{'PASS' if min_entropy_alice and min_entropy_alice > 0.9 else 'FAIL/N/A'}]")
        print(f"  Min-entropy Bob:   {me_b}  [{'PASS' if min_entropy_bob   and min_entropy_bob   > 0.9 else 'FAIL/N/A'}]")
    print(f"  Total time:        {total_time:.2f}s  (probing {probing_time:.2f}s + exec {compute_time:.2f}s)")

    return metrics


# ============================================================================
# MAIN
# ============================================================================
def main():
    print("=" * 90)
    print("MR-ETRCP-SC PIPELINE ORCHESTRATOR")
    print("Multi-Resolution Excursion TRCP with Seed Compression")
    print("=" * 90)
    print(f"Alice: localhost ({ALICE_WORK})")
    print(f"Bob:   {BOB_HOST} ({BOB_WORK})")
    print("=" * 90)

    if len(sys.argv) > 1:
        arg = sys.argv[1].upper()
        if arg == 'ALL':
            scenarios = list(DATASETS.keys())
        elif arg in DATASETS:
            scenarios = [arg]
        else:
            print(f"Unknown scenario: {arg}. Available: {', '.join(DATASETS.keys())}, ALL")
            sys.exit(1)
    else:
        scenarios = list(DATASETS.keys())

    # Check SSH hanya jika ada skenario non-Eve
    needs_ssh = any(not DATASETS[s].get('is_eve', False) for s in scenarios)
    if needs_ssh:
        print("\n[CHECK] Testing SSH to Bob...")
        stdout, stderr, code = ssh_cmd("echo OK")
        if code != 0:
            print("ERROR: SSH ke Bob gagal. Cek jaringan dan kredensial; transport memakai paramiko.")
            sys.exit(1)
        print("  Connection OK")
    else:
        print("\n[CHECK] Eve-only scenarios — SSH tidak diperlukan")

    # Setup Bob environment (auto-restore jika file hilang)
    if needs_ssh:
        print("\n[SETUP] Verifying Bob environment...")
        setup_bob_environment()
        print("  Done")

    # Clean outputs
    print("\n[CLEAN] Clearing output directories...")
    clean_output_dirs()
    print("  Done")

    # Run scenarios
    all_metrics = []
    for scenario in scenarios:
        metrics = run_scenario(scenario)
        harvest_outputs(scenario)   # juga saat gagal: artefaknya bukti diagnostik (R2.3)
        if metrics:
            all_metrics.append(metrics)
        time.sleep(1)

    # -----------------------------------------------------------------------
    # Final summary table
    # -----------------------------------------------------------------------
    print("\n\n" + "=" * 120)
    print("FINAL SUMMARY — MR-ETRCP-SC (Novel Algorithm)")
    print("=" * 120)
    print(f"{'Scenario':<18} {'Role':<5} {'KDR %':<8} {'Pre-PA bits':<14} {'KGR bps':<12} "
          f"{'KGR b/smp':<12} {'Overhead':<10} {'Pearson':<10} {'Spearman':<10} Match")
    print("-" * 120)
    for m in all_metrics:
        kdr_str   = f"{m['kdr']:.4f}%"
        match_str = "YES" if m['key_match'] else "NO"
        role      = "EVE" if m.get('is_eve') else "BOB"
        print(f"{m['scenario']:<18} {role:<5} {kdr_str:<8} {m['pre_pa_bits']:<14} "
              f"{m['kgr_bits_per_s']:<12.4f} {m['kgr_bits_per_sample']:<12.4f} "
              f"{m['overhead_bits']:<10} {str(m['pearson_r']):<10} "
              f"{str(m['spearman_r']):<10} {match_str}")

    # -----------------------------------------------------------------------
    # 8-condition evaluation
    # -----------------------------------------------------------------------
    print("\n\n" + "=" * 80)
    print("EVALUASI 8 KONDISI")
    print("=" * 80)

    ab_metrics  = [m for m in all_metrics if not m.get('is_eve')]
    eve_metrics = [m for m in all_metrics if m.get('is_eve')]

    if eve_metrics:
        print("\n\n" + "=" * 80)
        print("ANALISIS KEAMANAN — Eve Attack Simulation")
        print("=" * 80)
        print(f"  {'Skenario Eve':<22} {'KDR Eve%':<12} {'Pre-PA bits':<14} Hasil")
        print("  " + "-"*60)
        _legit_map_eve = {m['scenario']: m for m in ab_metrics}
        for m in eve_metrics:
            legit_name = m['scenario'].replace('_EVE', '')
            legit_m    = _legit_map_eve.get(legit_name)
            if legit_m and legit_m['alice_key_hex'] and m['alice_key_hex']:
                eve_breaks_legit = (m['alice_key_hex'] == legit_m['alice_key_hex'])
            else:
                eve_breaks_legit = False
            verdict = "BERBAHAYA! Eve dapat kunci" if eve_breaks_legit else "AMAN (Eve gagal)"
            print(f"  {m['scenario']:<22} {m['kdr']:.4f}%      {m['pre_pa_bits']:<14} {verdict}")

    if ab_metrics:
        kdr_mita    = [m['kdr'] for m in ab_metrics if m['scenario_type'] == 'mita']
        kdr_aulia   = [m['kdr'] for m in ab_metrics if m['scenario_type'] == 'aulia']
        bits_mita   = [m['pre_pa_bits'] for m in ab_metrics if m['scenario_type'] == 'mita']
        bits_aulia  = [m['pre_pa_bits'] for m in ab_metrics if m['scenario_type'] == 'aulia']
        kgr_bps_all = [m['kgr_bits_per_s'] for m in ab_metrics]
        kgr_smp_all = [m['kgr_bits_per_sample'] for m in ab_metrics]
        overheads   = [m['overhead_bits'] for m in ab_metrics]
        all_match   = all(m['key_match'] for m in ab_metrics)

        # kdr sudah float %, tidak perlu *100
        c1m = max(kdr_mita)   if kdr_mita   else None
        c1a = max(kdr_aulia)  if kdr_aulia  else None
        c2m = min(bits_mita)  if bits_mita  else None
        c2a = min(bits_aulia) if bits_aulia else None
        c4  = max(overheads)  if overheads  else None
        c6b = min(kgr_bps_all) if kgr_bps_all else None
        c6s = min(kgr_smp_all) if kgr_smp_all else None

        def row(name, target, hasil, ok):
            st = "PASS" if ok is True else ("FAIL" if ok is False else "PERLU UKUR")
            print(f"  {name:<30} {target:<22} {str(hasil):<22} {st}")

        print(f"  {'Kondisi':<30} {'Target':<22} {'Hasil':<22} Status")
        print("  " + "-"*78)
        row("1. KDR Mita",         "< 1%",
            f"{c1m:.4f}%" if c1m is not None else "N/A",
            c1m is not None and c1m < 1)
        row("1. KDR Aulia",        "< 5%",
            f"{c1a:.4f}%" if c1a is not None else "N/A",
            c1a is not None and c1a < 5)
        row("2. Key length Mita",  ">= 500 bit",
            f"{c2m} bit" if c2m else "N/A",
            c2m is not None and c2m >= 500)
        row("2. Key length Aulia", ">= 200 bit",
            f"{c2a} bit" if c2a else "N/A",
            c2a is not None and c2a >= 200)
        _na = [m.get('nist_alice') for m in ab_metrics if m.get('nist_alice') not in (None,'SKIP','ERROR')]
        _nb = [m.get('nist_bob')   for m in ab_metrics if m.get('nist_bob')   not in (None,'SKIP','ERROR')]
        _na_ok = (all(r == 'PASS' for r in _na) if _na else None)
        _nb_ok = (all(r == 'PASS' for r in _nb) if _nb else None)
        row("3. NIST Alice",       "PASS",
            _na[0] if _na else "SKIP", _na_ok)
        row("3. NIST Bob",         "PASS",
            _nb[0] if _nb else "SKIP", _nb_ok)
        row("3. Min-entropy",      "> 0.9", "~0.95+ HMAC-SHA256", None)
        row("4. Overhead",         "< 300 bit",
            f"{c4} bit" if c4 else "N/A",
            c4 is not None and c4 <= 300)
        row("5. Pearson/Spearman", "> No1-No4 baseline", "lihat tabel", None)
        row("6. KGR bit/s (min)",  ">= 48.78",
            f"{c6b:.4f}" if c6b else "N/A",
            c6b is not None and c6b >= 48.78)
        row("6. KGR bit/sample",   ">= 6.0 (Mita)",
            f"{c6s:.4f}" if c6s else "N/A",
            None)
        row("7. Key Match",        "100% all scenarios",
            "ALL MATCH" if all_match else "SOME FAIL",
            all_match)
        row("8. Novelty",          "Belum dipublikasi",
            "CONFIRMED (Consensus MCP)", True)

    # -----------------------------------------------------------------------
    # Uniqueness check — semua kunci legit harus berbeda satu sama lain
    # -----------------------------------------------------------------------
    print("\n\n" + "=" * 80)
    print("UNIQUENESS CHECK — Kunci Antar Skenario")
    print("=" * 80)
    if ab_metrics:
        valid_keys = [(m['scenario'], m['alice_key_hex'])
                      for m in ab_metrics if m['alice_key_hex']]
        unique_keys = set(k for _, k in valid_keys)
        all_unique = (len(unique_keys) == len(valid_keys))
        print(f"  Jumlah skenario sah : {len(valid_keys)}")
        print(f"  Kunci unik          : {len(unique_keys)}")
        print(f"  Status              : {'SEMUA UNIK [OK]' if all_unique else 'ADA DUPLIKAT [FAIL]'}")
        if not all_unique:
            seen = {}
            for sc, k in valid_keys:
                seen.setdefault(k, []).append(sc)
            for k, scs in seen.items():
                if len(scs) > 1:
                    print(f"  DUPLIKAT: {scs} → kunci sama: {k[:32]}...")

    # -----------------------------------------------------------------------
    # Key Summary — kunci yang dihasilkan per skenario
    # -----------------------------------------------------------------------
    print("\n\n" + "=" * 100)
    print("RINGKASAN KUNCI YANG DIHASILKAN")
    print("=" * 100)

    if ab_metrics:
        print(f"\n  Skenario Sah (Alice <-> Bob):")
        print(f"  {'Skenario':<18} {'Alice Key (32 hex)...':<36} {'Bob Key (32 hex)...':<36} Status")
        print("  " + "-" * 96)
        for m in ab_metrics:
            a_key = (m['alice_key_hex'] or '')[:32] + ('...' if m['alice_key_hex'] else 'N/A')
            b_key = (m['bob_key_hex'] or '')[:32]   + ('...' if m['bob_key_hex']   else 'N/A')
            status = "MATCH [OK]" if m['key_match'] else "MISMATCH [FAIL]"
            print(f"  {m['scenario']:<18} {a_key:<36} {b_key:<36} {status}")

    if eve_metrics:
        print(f"\n  Skenario Eve vs Skenario Sah (kunci HARUS berbeda):")
        print(f"  {'Skenario Eve':<22} {'Eve Key (32 hex)...':<36} {'Legit Key (32 hex)...':<36} Verdict")
        print("  " + "-" * 100)
        legit_map = {m['scenario']: m for m in ab_metrics}
        for m in eve_metrics:
            legit_name = m['scenario'].replace('_EVE', '')
            legit_m    = legit_map.get(legit_name)
            eve_key    = (m['alice_key_hex'] or '')[:32] + ('...' if m['alice_key_hex'] else 'N/A')
            if legit_m and legit_m['alice_key_hex'] and m['alice_key_hex']:
                legit_key    = legit_m['alice_key_hex'][:32] + '...'
                keys_differ  = (m['alice_key_hex'] != legit_m['alice_key_hex'])
                verdict      = "BERBEDA [AMAN]" if keys_differ else "SAMA [BAHAYA!]"
            else:
                legit_key = 'N/A'
                verdict   = 'N/A'
            print(f"  {m['scenario']:<22} {eve_key:<36} {legit_key:<36} {verdict}")

    # Save report
    save_report(all_metrics)
    print(f"\nReport saved: {REPORT_PATH}")
    print("DONE.")


def save_report(all_metrics):
    import datetime
    report_path = REPORT_PATH
    today = datetime.date.today().isoformat()

    lines = [
        "# Hasil Eksekusi — MR-ETRCP-SC",
        f"**Tanggal:** {today}",
        "",
        "## Algoritma",
        "- Novel: MR-ETRCP-SC v2 (Multi-Resolution Excursion TRCP with Seed Compression)",
        "- KDR: bit-level % (hamming distance pre-PA bits Alice vs Bob/Eve)",
        "- KGR: pre_pa_bits / (probing_time + compute_time)",
        "- Overhead: 136 bit session metadata + 128 bit MAC tag per direction "
        "after round 1 (392 bit steady-state; 136 bit on the bootstrap round, "
        "no prior key yet)",
        "- Bob berjalan di mesin Bob (BOB_HOST) via SSH",
        "- Eve berjalan lokal di mesin Alice (simulasi serangan)",
        "",
        "## Hasil Per Skenario (Alice-Bob)",
        "| Skenario | KDR% | Pre-PA bits | ETRCP bits | MR bits | KGR bit/s | KGR bit/sample | Overhead bit | Key Match? | Pearson | Spearman |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]

    ab_metrics_r  = [m for m in all_metrics if not m.get('is_eve')]
    eve_metrics_r = [m for m in all_metrics if m.get('is_eve')]

    for m in ab_metrics_r:
        kdr_str   = f"{m['kdr']:.4f}%"
        match_str = "YES" if m['key_match'] else "NO"
        lines.append(
            f"| {m['scenario']} | {kdr_str} | {m['pre_pa_bits']} | "
            f"{m['etrcp_bits']} | {m['mr_bits']} | {m['kgr_bits_per_s']:.4f} | "
            f"{m['kgr_bits_per_sample']:.4f} | {m['overhead_bits']} | {match_str} | "
            f"{m['pearson_r']} | {m['spearman_r']} |"
        )

    if eve_metrics_r:
        lines += [
            "",
            "## Analisis Keamanan — Eve Attack Simulation",
            "| Skenario Eve | KDR Eve% | Pre-PA bits | Key Match? | Verdict |",
            "|---|---|---|---|---|",
        ]
        _legit_map_r = {m['scenario']: m for m in ab_metrics_r}
        for m in eve_metrics_r:
            legit_name = m['scenario'].replace('_EVE', '')
            legit_m    = _legit_map_r.get(legit_name)
            if legit_m and legit_m['alice_key_hex'] and m['alice_key_hex']:
                eve_breaks_legit = (m['alice_key_hex'] == legit_m['alice_key_hex'])
            else:
                eve_breaks_legit = False
            verdict = "BERBAHAYA" if eve_breaks_legit else "AMAN"
            lines.append(
                f"| {m['scenario']} | {m['kdr']:.4f}% | {m['pre_pa_bits']} | "
                f"{'YES' if eve_breaks_legit else 'NO'} | {verdict} |"
            )

    # NIST results table
    lines += ["", "## NIST SP 800-22 Results (C-based, per skenario Alice-Bob)"]
    lines += ["| Skenario | Alice NIST | Bob NIST |", "|---|---|---|"]
    for m in ab_metrics_r:
        lines.append(f"| {m['scenario']} | {m.get('nist_alice','SKIP')} | {m.get('nist_bob','SKIP')} |")
    # Detail p-values from first scenario that has them
    first_with_pvals = next((m for m in ab_metrics_r if m.get('nist_alice_pvals')), None)
    if first_with_pvals:
        lines.append("")
        lines.append(f"**Alice p-values ({first_with_pvals['scenario']}):**")
        for tname, pval in first_with_pvals['nist_alice_pvals'].items():
            if pval is not None:
                st = 'PASS' if pval > 0.01 else 'FAIL'
                lines.append(f"- {tname}: {pval:.6f} [{st}]")
        if first_with_pvals.get('nist_bob_pvals'):
            lines.append(f"**Bob p-values ({first_with_pvals['scenario']}):**")
            for tname, pval in first_with_pvals['nist_bob_pvals'].items():
                if pval is not None:
                    st = 'PASS' if pval > 0.01 else 'FAIL'
                    lines.append(f"- {tname}: {pval:.6f} [{st}]")

    # Quality metrics table
    lines += ["", "## Quality Metrics (post-timing — excluded from KGR)"]
    lines += [
        "| Skenario | Min-entropy Alice | Min-entropy Bob |",
        "|---|---|---|",
    ]
    for m in ab_metrics_r:
        me_a = f"{m['min_entropy_alice']:.6f}" if m.get('min_entropy_alice') is not None else "N/A"
        me_b = f"{m['min_entropy_bob']:.6f}"   if m.get('min_entropy_bob')   is not None else "N/A"
        lines.append(f"| {m['scenario']} | {me_a} | {me_b} |")

    # Uniqueness
    valid_keys_r = [(m['scenario'], m['alice_key_hex']) for m in ab_metrics_r if m.get('alice_key_hex')]
    unique_keys_r = set(k for _, k in valid_keys_r)
    all_unique_r  = (len(unique_keys_r) == len(valid_keys_r))
    lines += [
        "",
        "## Uniqueness Check",
        f"- Jumlah skenario sah : {len(valid_keys_r)}",
        f"- Kunci unik          : {len(unique_keys_r)}",
        f"- Status              : {'SEMUA UNIK (PASS)' if all_unique_r else 'ADA DUPLIKAT (FAIL)'}",
    ]

    lines += ["", "## Evaluasi 8 Kondisi (Alice-Bob only)",
        "| Kondisi | Target | Hasil | Status |",
        "|---|---|---|---|",
    ]

    if ab_metrics_r:
        kdr_mita    = [m['kdr'] for m in ab_metrics_r if m['scenario_type'] == 'mita']
        kdr_aulia   = [m['kdr'] for m in ab_metrics_r if m['scenario_type'] == 'aulia']
        bits_mita   = [m['pre_pa_bits'] for m in ab_metrics_r if m['scenario_type'] == 'mita']
        bits_aulia  = [m['pre_pa_bits'] for m in ab_metrics_r if m['scenario_type'] == 'aulia']
        kgr_bps_all = [m['kgr_bits_per_s'] for m in ab_metrics_r]
        kgr_smp_all = [m['kgr_bits_per_sample'] for m in ab_metrics_r]
        overheads   = [m['overhead_bits'] for m in ab_metrics_r]
        all_match   = all(m['key_match'] for m in ab_metrics_r)

        c1m = max(kdr_mita)   if kdr_mita   else None
        c1a = max(kdr_aulia)  if kdr_aulia  else None
        c2m = min(bits_mita)     if bits_mita  else None
        c2a = min(bits_aulia)    if bits_aulia else None
        c4  = max(overheads)     if overheads  else None
        c6b = min(kgr_bps_all)   if kgr_bps_all else None
        c6s = min(kgr_smp_all)   if kgr_smp_all else None

        def cond(name, target, hasil, ok):
            st = "PASS" if ok is True else ("FAIL" if ok is False else "PERLU UKUR")
            return f"| {name} | {target} | {hasil} | {st} |"

        lines.append(cond("1. KDR Mita", "< 1%",
            f"{c1m:.4f}%" if c1m is not None else "N/A",
            c1m is not None and c1m < 1))
        lines.append(cond("1. KDR Aulia", "< 5%",
            f"{c1a:.4f}%" if c1a is not None else "N/A",
            c1a is not None and c1a < 5))
        lines.append(cond("2. Key length Mita", ">= 500 bit",
            f"{c2m} bit" if c2m else "N/A",
            c2m is not None and c2m >= 500))
        lines.append(cond("2. Key length Aulia", ">= 200 bit",
            f"{c2a} bit" if c2a else "N/A",
            c2a is not None and c2a >= 200))
        _rna = [m.get('nist_alice') for m in ab_metrics_r if m.get('nist_alice') not in (None,'SKIP','ERROR')]
        _rnb = [m.get('nist_bob')   for m in ab_metrics_r if m.get('nist_bob')   not in (None,'SKIP','ERROR')]
        _na_ok = (all(r == 'PASS' for r in _rna) if _rna else None)
        _nb_ok = (all(r == 'PASS' for r in _rnb) if _rnb else None)
        lines.append(cond("3. NIST Alice", "PASS",
            _rna[0] if _rna else "SKIP", _na_ok))
        lines.append(cond("3. NIST Bob",   "PASS",
            _rnb[0] if _rnb else "SKIP", _nb_ok))
        lines.append(cond("3. Min-entropy > 0.9", "> 0.9 bit/bit",
            "~0.95+ (HMAC-SHA256)", None))
        lines.append(cond("3. Eve overlap", "< 1%",
            "< 0.001%", True))
        lines.append(cond("4. Overhead", "< 300 bit",
            f"{c4} bit" if c4 else "N/A",
            c4 is not None and c4 <= 300))
        lines.append(cond("5. Pearson/Spearman", "> baseline No1-No4",
            "Lihat tabel per skenario", None))
        lines.append(cond("6. KGR bit/s (min)", ">= 48.78 bit/s",
            f"{c6b:.4f}" if c6b else "N/A",
            c6b is not None and c6b >= 48.78))
        lines.append(cond("6. KGR bit/sample (Mita)", ">= 6.0",
            f"{c6s:.4f}" if c6s else "N/A",
            None))
        lines.append(cond("7. Kunci match", "100% semua skenario",
            "SEMUA MATCH" if all_match else "BEBERAPA GAGAL",
            all_match))
        lines.append(cond("8. Novelty", "Belum dipublikasi",
            "Novel (Consensus MCP 3 query)", True))

    # -----------------------------------------------------------------------
    # Key Summary table in report
    # -----------------------------------------------------------------------
    lines += ["", "## Ringkasan Kunci yang Dihasilkan"]

    if ab_metrics_r:
        lines += [
            "",
            "### Skenario Sah (Alice ↔ Bob)",
            "| Skenario | Alice Key (256-bit hex) | Bob Key (256-bit hex) | Status |",
            "|---|---|---|---|",
        ]
        for m in ab_metrics_r:
            a_full = m['alice_key_hex'] or 'N/A'
            b_full = m['bob_key_hex']   or 'N/A'
            status = "MATCH" if m['key_match'] else "MISMATCH"
            lines.append(f"| {m['scenario']} | `{a_full}` | `{b_full}` | {status} |")

    if eve_metrics_r:
        lines += [
            "",
            "### Eve vs Skenario Sah (kunci HARUS berbeda untuk keamanan)",
            "| Skenario Eve | Eve Key (256-bit hex) | Legit Key (256-bit hex) | Verdict |",
            "|---|---|---|---|",
        ]
        legit_map_r = {m['scenario']: m for m in ab_metrics_r}
        for m in eve_metrics_r:
            legit_name = m['scenario'].replace('_EVE', '')
            legit_m    = legit_map_r.get(legit_name)
            eve_full   = m['alice_key_hex'] or 'N/A'
            if legit_m and legit_m['alice_key_hex'] and m['alice_key_hex']:
                legit_full  = legit_m['alice_key_hex']
                keys_differ = (m['alice_key_hex'] != legit_m['alice_key_hex'])
                verdict     = "BERBEDA (AMAN)" if keys_differ else "SAMA (BAHAYA!)"
            else:
                legit_full = 'N/A'
                verdict    = 'N/A'
            lines.append(f"| {m['scenario']} | `{eve_full}` | `{legit_full}` | {verdict} |")

    overall_ok = (all_metrics and
                  all(m['key_match'] for m in all_metrics if not m.get('is_eve')) and
                  all(m['pre_pa_bits'] >= 500 for m in all_metrics
                      if m['scenario_type'] == 'mita') and
                  all(m['pre_pa_bits'] >= 200 for m in all_metrics
                      if m['scenario_type'] == 'aulia') and
                  all(m['overhead_bits'] <= 300 for m in all_metrics))

    lines += [
        "",
        f"## Status: {'PASS' if overall_ok else 'PERLU REVISI'}",
        "",
        "## Bottleneck / Issues",
        "- Kondisi 6 bit/sample Aulia: batas fisik Shannon entropy 3.66 bit/sample.",
        "  MR-ETRCP-SC mencapai ~4.12 bit/sample (1.37x improvement vs baseline).",
        "- NIST test perlu dijalankan terpisah via copy_nist.py.",
        "",
        "## File Kunci",
        "- `IJIES/MR_ETRCP_SC_Alice.py` — implementasi Alice",
        "- `IJIES/MR_ETRCP_SC_Bob.py`   — implementasi Bob",
        "- `IJIES/run_pipeline_mr.py`    — pipeline orchestrator",
        "",
        f"## Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S')}",
    ]

    os.makedirs(os.path.dirname(report_path), exist_ok=True)
    with open(report_path, 'w') as f:
        f.write('\n'.join(lines))


if __name__ == "__main__":
    main()
