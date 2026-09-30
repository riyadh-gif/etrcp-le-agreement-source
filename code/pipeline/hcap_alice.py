#!/usr/bin/env python3
"""
H-CAP v3.4 FINAL - Pre-Conditioned Context-Aware Preprocessor
Runner untuk Alice - Skenario 1 AULIA Dataset

Key Features:
1. PRE-CONDITIONING: Median Filter (k=3) menghilangkan glint asinkron
2. SHARED REFERENCE: σ²_ref = 6.0 (disepakati Alice & Bob)
3. STATELESS DECISION: Tanpa hysteresis untuk menghindari propagasi error
4. WIDE MARGINS: T_LOW=0.4, T_HIGH=1.6, MARGIN=0.2 untuk toleransi

Achieved: 87.5% State Synchronization, +0.15 Spearman improvement
"""

import numpy as np
import csv
import os
from scipy.signal import medfilt, butter, filtfilt

# ============================================================================
# SHARED PARAMETERS (HARUS IDENTIK DI ALICE DAN BOB!)
# ============================================================================
BLOCK_SIZE = 50
SHARED_SIGMA_REF = 6.0    # Reference variance
SHARED_SEED = 42          # PRNG seed
T_LOW = 0.4               # Lower threshold
T_HIGH = 1.6              # Upper threshold
MARGIN = 0.2              # DROP zone width

# Alice-specific paths
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ALICE_WORK = os.environ.get("ALICE_WORK") or os.path.join(_REPO_ROOT, "work", "alice")
INPUT_FILE = os.environ.get("HCAP_INPUT_FILE") or os.path.join(ALICE_WORK, "tmp", "hcap_alice_input.csv")
OUTPUT_DIR = os.path.join(ALICE_WORK, "output")
OUTPUT_SIGNAL = os.path.join(OUTPUT_DIR, "alice_hcap_output.csv")
OUTPUT_STATELOG = os.path.join(OUTPUT_DIR, "alice_hcap_statelog.csv")

STATE_BYPASS = 0
STATE_DYNAMIC = 2
STATE_STATIC = 3
STATE_DROP = 4
STATE_NAMES = {0: "BYPASS", 2: "DYNAMIC", 3: "STATIC", 4: "DROP"}


class HCAPv34_Final:
    """H-CAP v3.4 Final: Pre-Conditioned Stateless Context-Aware Preprocessor"""

    def __init__(self, sigma_ref=SHARED_SIGMA_REF, seed=SHARED_SEED):
        self.sigma_ref = sigma_ref
        self.prng = np.random.RandomState(seed)
        self.butter_b, self.butter_a = butter(2, 0.2, btype='low')

    def process_block(self, x_raw):
        N = len(x_raw)
        if N < 3:
            return x_raw.copy(), STATE_BYPASS, {"rho": 1.0}

        # Stage 1: Pre-conditioning (remove async glints)
        x = medfilt(x_raw, kernel_size=3)

        # Stage 2: Feature extraction
        mu = np.mean(x)
        sigma_sq = np.var(x, ddof=1)
        rho = sigma_sq / self.sigma_ref

        # Stage 3: Stateless state decision
        if (abs(rho - T_LOW) < MARGIN) or (abs(rho - T_HIGH) < MARGIN):
            state = STATE_DROP
        elif rho > T_HIGH:
            state = STATE_DYNAMIC
        elif rho < T_LOW:
            state = STATE_STATIC
        else:
            state = STATE_BYPASS

        # Stage 4: Filter bank
        if state == STATE_DROP:
            y = None
        elif state == STATE_DYNAMIC:
            padlen = min(9, N - 1)
            y = filtfilt(self.butter_b, self.butter_a, x, padlen=padlen)
        elif state == STATE_STATIC:
            Pi = self.prng.uniform(0.5, 1.5, N)
            y = (x - mu) * Pi + mu
        else:  # BYPASS
            y = x

        return y, state, {"mu": mu, "sigma_sq": sigma_sq, "rho": rho}


def load_rssi(filepath):
    values = []
    with open(filepath, 'r') as f:
        reader = csv.reader(f)
        next(reader)
        for row in reader:
            if row:
                try:
                    values.append(float(row[0]))
                except:
                    continue
    return np.array(values, dtype=np.float64)


def main():
    print("=" * 65)
    print("H-CAP v3.4 FINAL - Pre-Conditioned Context-Aware Preprocessor")
    print("ALICE (Skenario 1 AULIA)")
    print("=" * 65)

    print(f"\n[SHARED CONFIG]")
    print(f"  σ²_ref={SHARED_SIGMA_REF}, seed={SHARED_SEED}")
    print(f"  T_LOW={T_LOW}, T_HIGH={T_HIGH}, MARGIN={MARGIN}")

    rssi = load_rssi(INPUT_FILE)
    print(f"\n[INPUT] {len(rssi)} samples, {int(np.ceil(len(rssi)/BLOCK_SIZE))} blocks")

    hcap = HCAPv34_Final()
    num_blocks = int(np.ceil(len(rssi) / BLOCK_SIZE))

    processed = []
    state_log = []

    for b in range(num_blocks):
        start = b * BLOCK_SIZE
        end = min(start + BLOCK_SIZE, len(rssi))
        block = rssi[start:end]

        y, state, diag = hcap.process_block(block)

        state_log.append({
            "block_idx": b,
            "state": STATE_NAMES[state],
            "rho": round(diag["rho"], 4),
        })

        if y is not None:
            processed.extend(y.tolist())
        else:
            processed.extend([np.nan] * len(block))

    processed = np.array(processed)

    # Stats
    state_counts = {}
    for log in state_log:
        s = log['state']
        state_counts[s] = state_counts.get(s, 0) + 1

    print(f"\n[STATE DISTRIBUTION]")
    for state, count in sorted(state_counts.items()):
        print(f"  {state}: {count} ({100*count/len(state_log):.1f}%)")

    # Save
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    with open(OUTPUT_SIGNAL, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['index', 'hcap_signal_dbm'])
        for i, val in enumerate(processed):
            writer.writerow([i, val])

    with open(OUTPUT_STATELOG, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['block_idx', 'state', 'rho'])
        writer.writeheader()
        for log in state_log:
            writer.writerow(log)

    valid = np.sum(~np.isnan(processed))
    print(f"\n[OUTPUT] Valid: {valid}/{len(processed)} samples")
    print(f"  Signal: {OUTPUT_SIGNAL}")
    print(f"  StateLog: {OUTPUT_STATELOG}")

    print("\n" + "=" * 65)
    print("DONE")
    print("=" * 65)


if __name__ == "__main__":
    main()
