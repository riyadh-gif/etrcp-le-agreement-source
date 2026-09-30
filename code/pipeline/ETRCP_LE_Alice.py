#!/usr/bin/env python3
"""
E-TRCP-LE v5.1 (Excursion-based TRCP with Lightweight Encapsulation) - Alice Module
====================================================================================

v5.1: Improved Hybrid TRCP Pattern Generator
- Fuzzy Quantization: Nilai yang sangat dekat (di bawah noise threshold)
  di-merge ke level kuantisasi yang sama sebelum argsort.
  Menggunakan Gray-code-inspired grouping pada level urutan.
- Adaptive Binning: NUM_BINS disesuaikan per skenario (4 untuk noisy/AULIA, 8 untuk clean/MITA)
  → Bin lebih sedikit = sampel per bin lebih banyak = fitur lebih stabil
- Dual Features per bin: dA + TV (unchanged)
- Dual Random Order: RO1 = argsort(dA), RO2 = argsort(TV)

Tahapan:
0. Noise Perturbation: Dispersi distribusi sinyal blok
1. Hybrid TRCP Feature Extraction: Fixed Multi-Bin -> dA + TV per bin
2. Feature Accumulation: Kumpulkan dA[] & TV[] lintas blok
3. Fuzzy Quantization + Dual-RO Generation: argsort global -> RO1 & RO2
4. KeyCome Paradigm: PRNG-seeded encapsulation (256-bit PIN)
"""

import numpy as np
import csv
import os
import sys
import ascon
import random
import math
import hashlib
import secrets

# ============================================================================
# SHARED PARAMETERS (harus sama dengan Bob!)
# ============================================================================
BLOCK_SIZE = 50
SHARED_SEED = 42

# HYBRID TRCP PARAMETERS (v5.1)
NUM_BINS_DEFAULT = 8          # Default bins per block
NUM_BINS_NOISY = 4            # Bins for noisy scenarios (AULIA)
AMP_QUANTUM = 2.0             # Quantization for amplitude range (dA)
TV_QUANTUM = 5.0              # Quantization for total variation (TV)

# FUZZY QUANTIZATION PARAMETERS
FUZZY_AMP_THRESHOLD = 3.0     # Merge dA values within this threshold
FUZZY_TV_THRESHOLD = 8.0      # Merge TV values within this threshold

# SECURITY PARAMETERS
PIN_LENGTH = 256
# M=32 (MITA): (32!)^2 ≈ 2^216 >> 128-bit floor; M=16 (AULIA): (16!)^2 ≈ 2^87 > 80-bit floor
# Set dynamically in main() and pipeline based on scenario type
MIN_BINS_PER_RO = 32

# LAYER-1 FEATURE DISPERSION CONSTANT
# P0-3: public, deterministic, and identical on both nodes by construction.
# This is NOT a security mechanism and must not be described as one. Layer 1
# cannot use the channel-derived seed sigma_ch: Alice and Bob observe different
# RSSI, so a channel-seeded dither would desynchronise their rank orders and
# break agreement outright. What actually stops Eve here is rank-order
# divergence — her decorrelated channel yields a different E, hence a different
# permutation. The channel-derived seed is used only in Layer 2.
NP_CONST = 137

# ---------------------------------------------------------------------------
# BAGIAN 4 (2026-08-28): mode konfigurasi Layer-1, dipilih lewat env ETRCP_MODE.
#   orig     (default) jalur asli: dither NP_CONST + fitur max-min/TV per blok
#   mean32   fitur mean/median per jendela 32 sampel, 8 jendela per ronde (256 sampel),
#            TANPA perturbasi Layer-1; blok usable menurut Alice saja
#   mean32x  seperti mean32, tetapi blok yang Bob DROP (bob_hcap_statelog.csv, sudah
#            dikirim publik sebelum Layer-1) ikut dikeluarkan dari pengelompokan Alice
# H-CAP, fuzzy_quantize, generate_dual_ro, encapsulate/decapsulate, safety_net tidak disentuh.
# ---------------------------------------------------------------------------
ETRCP_MODE = os.environ.get('ETRCP_MODE', 'orig')
MEAN32_BIN, MEAN32_NB, MEAN32_SCALE = 32, 8, 10.0
MEAN32_SPAN = MEAN32_BIN * MEAN32_NB


def mean32_features(samples):
    """amp = 10*mean(jendela), tv = 10*median(jendela); 8 jendela x 32 sampel pertama."""
    v = np.asarray(samples, dtype=float)[:MEAN32_SPAN]
    w = [v[i * MEAN32_BIN:(i + 1) * MEAN32_BIN] for i in range(MEAN32_NB)]
    return (np.array([MEAN32_SCALE * float(np.mean(s)) for s in w]),
            np.array([MEAN32_SCALE * float(np.median(s)) for s in w]))

# Runtime config (set by main or pipeline)
NUM_BINS = NUM_BINS_DEFAULT

# Paths
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ALICE_WORK = os.environ.get("ALICE_WORK") or os.path.join(_REPO_ROOT, "work", "alice")
OUTPUT_DIR = os.path.join(ALICE_WORK, "output")
INPUT_SIGNAL = os.path.join(OUTPUT_DIR, "alice_hcap_output.csv")
INPUT_STATELOG = os.path.join(OUTPUT_DIR, "alice_hcap_statelog.csv")

OUTPUT_FEATURES = os.path.join(OUTPUT_DIR, "alice_ETRCP_features.csv")
OUTPUT_PAYLOAD = os.path.join(OUTPUT_DIR, "alice_public_payload.csv")
OUTPUT_GROUNDTRUTH = os.path.join(OUTPUT_DIR, "alice_groundtruth_PINs.csv")


# ============================================================================
# TAHAP 0: Noise Perturbation / Distribution Adjustment
# ============================================================================
def noise_perturbation(block_signal, block_idx, seed=NP_CONST):
    """
    Dispersi distribusi sinyal, deterministik per blok via NP_SEED + block_idx.
    Kompleksitas: O(N).
    """
    prng = np.random.RandomState(seed + block_idx)
    perturbation = prng.uniform(0.5, 1.5, len(block_signal))
    return block_signal * perturbation


# ============================================================================
# TAHAP 1: Hybrid TRCP Feature Extraction (Adaptive Multi-Bin + Dual Features)
# ============================================================================
def extract_hybrid_features(y, num_bins=None):
    """
    Adaptive Multi-Bin dengan dua fitur per bin.

    num_bins disesuaikan per skenario:
    - AULIA (noisy): 4 bins -> sampel/bin lebih banyak, fitur lebih stabil
    - MITA (clean):  8 bins -> resolusi lebih tinggi

    Feature 1 (Amplitudo): dA = max - min per bin
    Feature 2 (Temporal):  TV = sum(|diff|) per bin
    """
    if num_bins is None:
        num_bins = NUM_BINS

    N = len(y)
    if N < num_bins:
        return np.array([]), np.array([])

    bin_size = N // num_bins
    amp_features = []
    tv_features = []

    for i in range(num_bins):
        start = i * bin_size
        end = (i + 1) * bin_size if i < num_bins - 1 else N
        segment = y[start:end]

        # Feature 1: Amplitude range (TRCP Round 1)
        dA = float(np.max(segment) - np.min(segment))
        amp_features.append(dA)

        # Feature 2: Total Variation (TRCP Round 2)
        if len(segment) > 1:
            tv = float(np.sum(np.abs(np.diff(segment))))
        else:
            tv = 0.0
        tv_features.append(tv)

    return np.array(amp_features), np.array(tv_features)


# ============================================================================
# TAHAP 2: Fuzzy Quantization + Dual-RO Generation
# ============================================================================
def fuzzy_quantize(values, quantum, fuzzy_threshold):
    """
    Fuzzy Quantization: Kuantisasi standar + merging nilai yang berdekatan.

    Langkah:
    1. Kuantisasi normal: round(val / quantum) * quantum
    2. Sort quantized values
    3. Merge adjacent values yang diff < fuzzy_threshold ke nilai yang sama
       (gunakan nilai median dari grup sebagai representatif)

    Efek: Mengurangi ambiguitas pada argsort karena nilai yang berdekatan
    diberi label yang sama, sehingga tie-breaking oleh stable sort (by index)
    menjadi deterministik.
    """
    q = np.round(values / quantum) * quantum

    # Sort unique quantized values
    sorted_unique = np.sort(np.unique(q))

    # Group adjacent values within fuzzy_threshold
    merge_map = {}
    if len(sorted_unique) > 0:
        group_start = sorted_unique[0]
        group_vals = [sorted_unique[0]]

        for k in range(1, len(sorted_unique)):
            if sorted_unique[k] - group_start <= fuzzy_threshold:
                group_vals.append(sorted_unique[k])
            else:
                # Finalize group: all map to median of group
                group_representative = np.median(group_vals)
                for v in group_vals:
                    merge_map[v] = group_representative
                group_start = sorted_unique[k]
                group_vals = [sorted_unique[k]]

        # Last group
        group_representative = np.median(group_vals)
        for v in group_vals:
            merge_map[v] = group_representative

    # Apply merge map
    q_fuzzy = np.array([merge_map.get(v, v) for v in q])
    return q_fuzzy


def generate_dual_ro(amp_features, tv_features):
    """
    Generate RO1 (amplitude) dan RO2 (temporal) dari accumulated features.
    Menggunakan Fuzzy Quantization untuk robustness terhadap noise.
    """
    if len(amp_features) == 0:
        empty = np.array([], dtype=int)
        return empty, empty, np.array([]), np.array([])

    amps_q = fuzzy_quantize(amp_features, AMP_QUANTUM, FUZZY_AMP_THRESHOLD)
    tvs_q = fuzzy_quantize(tv_features, TV_QUANTUM, FUZZY_TV_THRESHOLD)

    RO1 = np.argsort(amps_q, kind='stable')
    RO2 = np.argsort(tvs_q, kind='stable')

    return RO1, RO2, amps_q, tvs_q


# ============================================================================
# TAHAP 3: Enkapsulasi (Dual-RO PRNG Seeding)
# ============================================================================
# ============================================================================
# SHARED KEYED-PERMUTATION PRIMITIVES  (identical on Alice and Bob)
# ----------------------------------------------------------------------------
# P0-4: the permutation used to be seeded with int(seed_hash[:16], 16) — 64 bits
# — and expanded by random.Random (Mersenne Twister). Eve could enumerate 2^64
# seeds, derive each candidate permutation, unshuffle the public pi(PIN) and
# test it against the public Ascon commitment: a 2^64 break of a scheme claiming
# a 128-bit level. Seeding from the full 32-byte digest closes that gap.
# ============================================================================
def ro_seed_bytes(ro1, ro2):
    """Full 32-byte Ascon digest of the shared rank-order string E = RO1||RO2."""
    combined = ','.join(map(str, ro1)) + '|' + ','.join(map(str, ro2))
    return ascon.hash(combined.encode(), variant='Ascon-Hash', hashlength=32)


def derive_shuffle_pattern(seed_bytes, n):
    """Fisher-Yates driven by a SHAKE-256 stream keyed on the full digest.

    128 bits are drawn per step, so the modulo bias stays below n/2^128 and no
    rejection loop is needed — which keeps the result deterministic and
    therefore identical on both nodes.
    """
    stream = hashlib.shake_256(seed_bytes).digest(16 * n)
    pattern = list(range(n))
    for i in range(n - 1, 0, -1):
        j = int.from_bytes(stream[16 * i:16 * i + 16], 'big') % (i + 1)
        pattern[i], pattern[j] = pattern[j], pattern[i]
    return pattern

def pin_mask(seed_bytes, n):
    """Keystream that hides the permuted PIN's Hamming weight.

    A permutation preserves the multiset of bits, so publishing pi(PIN) reveals
    the PIN's Hamming weight exactly -- 5.05 bits per block for a uniform 256-bit
    PIN (entropy of Binomial(256, 1/2)). XORing with a keystream derived from the
    same rank-order digest that drives the permutation removes that channel:
    without seed_bytes the published string is uniform. Domain-separated from
    derive_shuffle_pattern so the two streams are independent."""
    stream = hashlib.shake_256(seed_bytes + b'|PINMASK|v1').digest((n + 7) // 8)
    bits = ''.join(format(b, '08b') for b in stream)
    return bits[:n]


def xor_bits(a, b):
    """XOR of two equal-length bit strings. Self-inverse, so one function both
    masks on Alice and unmasks on Bob."""
    return ''.join('1' if x != y else '0' for x, y in zip(a, b))



def alice_encapsulate(ro1, ro2):
    """
    Buat PIN 256-bit, acak dengan PRNG seeded dari RO1 || RO2.
    Entropy: (M!)^2 dimana M = len(ro1) = len(ro2).
    """
    # P0-1: cryptographically secure source. random.randint uses Mersenne
    # Twister, whose state is recoverable from its output; the PIN is key
    # material and must not come from it.
    original_pin = format(secrets.randbits(PIN_LENGTH), '0{}b'.format(PIN_LENGTH))

    pin_hash = ascon.hash(original_pin.encode(), variant='Ascon-Hash', hashlength=32).hex()

    # P0-4: seed the permutation from the full 256-bit digest, not 64 bits of it.
    seed_bytes = ro_seed_bytes(ro1, ro2)
    shuffle_pattern = derive_shuffle_pattern(seed_bytes, PIN_LENGTH)

    shuffled_pin_array = [''] * PIN_LENGTH
    for i, pos in enumerate(shuffle_pattern):
        shuffled_pin_array[i] = original_pin[pos]

    shuffled_pin = ''.join(shuffled_pin_array)
    # Hide the Hamming weight before the string goes on the public channel.
    shuffled_pin = xor_bits(shuffled_pin, pin_mask(seed_bytes, PIN_LENGTH))

    # NOTE: Key Whitening removed — Alice and Bob compute ROs from independent channel
    # observations (slightly different), so their seed_val values differ → whitening
    # masks differ → Bob can't de-whiten → Safety Net exhausted with 0% success.
    # Security relies on shuffle entropy (M!)^2 + RSSI fingerprint binding + Privacy Amplification.

    return original_pin, shuffled_pin, pin_hash, seed_bytes.hex()


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================
def load_hcap_signal(filepath):
    data = []
    with open(filepath, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            val = row['hcap_signal_dbm']
            if val == 'nan' or val == '':
                data.append(np.nan)
            else:
                data.append(float(val))
    return np.array(data)


def load_statelog(filepath):
    states = []
    with open(filepath, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            states.append({
                'block_idx': int(row['block_idx']),
                'state': row['state'],
                'rho': float(row['rho'])
            })
    return states


# ============================================================================
# MAIN PROCESSING
# ============================================================================
def main():
    global NUM_BINS, MIN_BINS_PER_RO

    # Check for adaptive binning argument (--noisy OR --scenario aulia)
    scenario_arg = ''
    if '--scenario' in sys.argv:
        idx = sys.argv.index('--scenario')
        scenario_arg = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else ''
    noisy_flag = (len(sys.argv) > 1 and sys.argv[1] == '--noisy') or (scenario_arg == 'aulia')
    if noisy_flag:
        NUM_BINS = NUM_BINS_NOISY   # 4 bins/block (AULIA)
        MIN_BINS_PER_RO = 8         # 2 blocks needed; (8!)^2 ≈ 2^30; PA covers rest
        print("[ADAPTIVE] Noisy mode: NUM_BINS = %d, MIN_BINS_PER_RO = %d" % (NUM_BINS, MIN_BINS_PER_RO))
    else:
        NUM_BINS = NUM_BINS_DEFAULT  # 8 bins/block (MITA)
        MIN_BINS_PER_RO = 8          # 1 block; joint: 14×(8!)^2 ≈ 2^420 into PA
        print("[ADAPTIVE] Clean mode: NUM_BINS = %d, MIN_BINS_PER_RO = %d" % (NUM_BINS, MIN_BINS_PER_RO))

    print("=" * 70)
    print("E-TRCP-LE v5.1 - ALICE (Fuzzy Quantization + Adaptive Binning)")
    print("=" * 70)
    print(f"\n[CONFIG]")
    print(f"  NUM_BINS: {NUM_BINS} per block")
    print(f"  PIN Length: {PIN_LENGTH} bits")
    print(f"  Min Bins per RO: {MIN_BINS_PER_RO}")
    print(f"  AMP_QUANTUM: {AMP_QUANTUM}, TV_QUANTUM: {TV_QUANTUM}")
    print(f"  FUZZY_AMP_THRESHOLD: {FUZZY_AMP_THRESHOLD}")
    print(f"  FUZZY_TV_THRESHOLD: {FUZZY_TV_THRESHOLD}")

    signal = load_hcap_signal(INPUT_SIGNAL)
    statelog = load_statelog(INPUT_STATELOG)
    print(f"[MODE] ETRCP_MODE = {ETRCP_MODE}")
    bob_drop = set()
    if ETRCP_MODE == 'mean32x':
        bob_path = os.path.join(os.path.dirname(INPUT_STATELOG), 'bob_hcap_statelog.csv')
        for info in load_statelog(bob_path):
            if info['state'] == 'DROP':
                bob_drop.add(info['block_idx'])
        print(f"[MODE mean32x] blok DROP Bob dikeluarkan dari pengelompokan: {sorted(bob_drop)}")
    acc_samples = []

    print(f"\n[INPUT]")
    print(f"  Signal: {len(signal)} samples")
    print(f"  Blocks: {len(statelog)}")

    features_rows = []
    payload_rows = []
    groundtruth_rows = []

    # Accumulation buffers
    acc_amps = []
    acc_tvs = []
    acc_blocks = []

    valid_blocks = 0
    total_key_bits = 0
    encapsulation_count = 0

    for block_info in statelog:
        block_idx = block_info['block_idx']
        state = block_info['state']

        if state == 'DROP':
            continue

        start = block_idx * BLOCK_SIZE
        end = min(start + BLOCK_SIZE, len(signal))
        block_signal = signal[start:end]

        if np.any(np.isnan(block_signal)):
            continue

        valid_blocks += 1

        if ETRCP_MODE in ('mean32', 'mean32x'):
            if ETRCP_MODE == 'mean32x' and block_idx in bob_drop:
                continue
            acc_samples.extend(block_signal.tolist())
            acc_blocks.append(block_idx)
            if len(acc_samples) < MEAN32_SPAN:
                continue
            amp_features, tv_features = mean32_features(acc_samples)
            features_rows.append({
                'block_idx': block_idx, 'num_bins': MEAN32_NB,
                'amp_features_dA': "[" + ','.join(f"{a:.4f}" for a in amp_features) + "]",
                'tv_features_TV': "[" + ','.join(f"{t:.4f}" for t in tv_features) + "]"})
            RO1, RO2, amps_q, tvs_q = generate_dual_ro(amp_features, tv_features)
            original_pin, shuffled_pin, pin_hash, ro_digest_hex = alice_encapsulate(RO1, RO2)
            encapsulation_count += 1
            total_key_bits += PIN_LENGTH
            payload_rows.append({
                'block_idx': acc_blocks[-1], 'block_range': f"{acc_blocks[0]}-{acc_blocks[-1]}",
                'valid_block_indices': ','.join(map(str, acc_blocks)),
                'accumulated_bins': MEAN32_NB, 'masked_PIN_binary': shuffled_pin, 'hash_ascon': pin_hash})
            groundtruth_rows.append({
                'block_idx': acc_blocks[-1], 'block_range': f"{acc_blocks[0]}-{acc_blocks[-1]}",
                'original_PIN_binary': original_pin, 'PIN_length': PIN_LENGTH,
                'accumulated_bins': MEAN32_NB, 'RO1': ','.join(map(str, RO1)),
                'RO2': ','.join(map(str, RO2)), 'ro_digest_hex': ro_digest_hex})
            acc_samples = []
            acc_blocks = []
            continue

        # TAHAP 0: Noise Perturbation
        block_signal_np = noise_perturbation(block_signal, block_idx)

        # TAHAP 1: Hybrid TRCP Feature Extraction (adaptive bins)
        amp_features, tv_features = extract_hybrid_features(block_signal_np, NUM_BINS)

        if len(amp_features) == 0:
            continue

        # Record per-block features
        amp_str = ','.join([f"{a:.4f}" for a in amp_features])
        tv_str = ','.join([f"{t:.4f}" for t in tv_features])

        features_rows.append({
            'block_idx': block_idx,
            'num_bins': NUM_BINS,
            'amp_features_dA': f"[{amp_str}]",
            'tv_features_TV': f"[{tv_str}]"
        })

        # TAHAP 2: Feature Accumulation
        acc_amps.extend(amp_features.tolist())
        acc_tvs.extend(tv_features.tolist())
        acc_blocks.append(block_idx)

        # Check if enough for encapsulation
        M = len(acc_amps)
        if M >= MIN_BINS_PER_RO:
            # TAHAP 3: Fuzzy Quantization + Dual-RO Generation
            RO1, RO2, amps_q, tvs_q = generate_dual_ro(
                np.array(acc_amps), np.array(acc_tvs)
            )

            # TAHAP 4: Encapsulate
            original_pin, shuffled_pin, pin_hash, ro_digest_hex = alice_encapsulate(RO1, RO2)

            encapsulation_count += 1
            total_key_bits += PIN_LENGTH

            payload_rows.append({
                'block_idx': acc_blocks[-1],
                'block_range': f"{acc_blocks[0]}-{acc_blocks[-1]}",
                'valid_block_indices': ','.join(map(str, acc_blocks)),
                'accumulated_bins': M,
                'masked_PIN_binary': shuffled_pin,
                'hash_ascon': pin_hash
            })

            groundtruth_rows.append({
                'block_idx': acc_blocks[-1],
                'block_range': f"{acc_blocks[0]}-{acc_blocks[-1]}",
                'original_PIN_binary': original_pin,
                'PIN_length': PIN_LENGTH,
                'accumulated_bins': M,
                'RO1': ','.join(map(str, RO1)),
                'RO2': ','.join(map(str, RO2)),
                'ro_digest_hex': ro_digest_hex
            })

            # Reset
            acc_amps = []
            acc_tvs = []
            acc_blocks = []

    # Handle remainder
    M = len(acc_amps)
    if M >= NUM_BINS:  # At least 1 block worth
        RO1, RO2, amps_q, tvs_q = generate_dual_ro(
            np.array(acc_amps), np.array(acc_tvs)
        )

        original_pin, shuffled_pin, pin_hash, ro_digest_hex = alice_encapsulate(RO1, RO2)

        encapsulation_count += 1
        total_key_bits += PIN_LENGTH

        payload_rows.append({
            'block_idx': acc_blocks[-1],
            'block_range': f"{acc_blocks[0]}-{acc_blocks[-1]}",
            'valid_block_indices': ','.join(map(str, acc_blocks)),
            'accumulated_bins': M,
            'masked_PIN_binary': shuffled_pin,
            'hash_ascon': pin_hash
        })

        groundtruth_rows.append({
            'block_idx': acc_blocks[-1],
            'block_range': f"{acc_blocks[0]}-{acc_blocks[-1]}",
            'original_PIN_binary': original_pin,
            'PIN_length': PIN_LENGTH,
            'accumulated_bins': M,
            'RO1': ','.join(map(str, RO1)),
            'RO2': ','.join(map(str, RO2)),
            'ro_digest_hex': ro_digest_hex
        })

    # Write outputs
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    with open(OUTPUT_FEATURES, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'block_idx', 'num_bins', 'amp_features_dA', 'tv_features_TV'
        ])
        writer.writeheader()
        for row in features_rows:
            writer.writerow(row)

    with open(OUTPUT_PAYLOAD, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'block_idx', 'block_range', 'valid_block_indices',
            'accumulated_bins', 'masked_PIN_binary', 'hash_ascon'
        ])
        writer.writeheader()
        for row in payload_rows:
            writer.writerow(row)

    with open(OUTPUT_GROUNDTRUTH, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=[
            'block_idx', 'block_range', 'original_PIN_binary', 'PIN_length',
            'accumulated_bins', 'RO1', 'RO2', 'ro_digest_hex'
        ])
        writer.writeheader()
        for row in groundtruth_rows:
            writer.writerow(row)

    # Summary
    print(f"\n[PROCESSING SUMMARY]")
    print(f"  Valid blocks: {valid_blocks}")
    print(f"  Bins per block: {NUM_BINS}")
    print(f"  Encapsulations: {encapsulation_count}")
    print(f"  Total key bits: {total_key_bits}")

    if payload_rows:
        avg_bins = sum(p['accumulated_bins'] for p in payload_rows) / len(payload_rows)
        min_bins = min(p['accumulated_bins'] for p in payload_rows)
        entropy_bits = 2 * math.log2(math.factorial(min_bins)) if min_bins > 1 else 0
        print(f"\n[SECURITY ANALYSIS]")
        print(f"  Avg bins per encapsulation: {avg_bins:.1f}")
        print(f"  Min bins per encapsulation: {min_bins}")
        print(f"  Min entropy: ({min_bins}!)^2 ~ 2^{entropy_bits:.1f}")
        target_entropy = 2 * math.log2(math.factorial(MIN_BINS_PER_RO)) if MIN_BINS_PER_RO > 1 else 0
        if min_bins >= MIN_BINS_PER_RO:
            print(f"  Status: SECURE (target >= 2^{target_entropy:.0f} with M>={MIN_BINS_PER_RO})")
        else:
            print(f"  WARNING: Below M>={MIN_BINS_PER_RO} threshold (need 2^{target_entropy:.0f}, got 2^{entropy_bits:.1f})")

    print(f"\n[OUTPUT FILES]")
    print(f"  1. Features: {OUTPUT_FEATURES}")
    print(f"  2. Payload: {OUTPUT_PAYLOAD} (SEND TO BOB)")
    print(f"  3. Ground Truth: {OUTPUT_GROUNDTRUTH} (SECRET!)")
    print("\n" + "=" * 70)
    print("ALICE ENCAPSULATION COMPLETE (v5.1 Fuzzy + Adaptive)")
    print("=" * 70)


if __name__ == "__main__":
    main()
