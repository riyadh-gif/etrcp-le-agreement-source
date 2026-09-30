#!/usr/bin/env python3
"""
E-TRCP-LE v6.0 (Excursion-based TRCP with Lightweight Encapsulation) - Bob Module
==================================================================================

v6.0: Scenario-Aware Decapsulation with Enhanced Safety Net

Mirrors Alice's processing exactly:
- Noise Perturbation (same NP_SEED + block_idx)
- Hybrid TRCP Feature Extraction (dA + TV per bin, adaptive NUM_BINS)
- Fuzzy Quantization (merge close-valued features)
- Dual-RO Generation (RO1=argsort(dA), RO2=argsort(TV))

Enhanced Safety Net:
- Depth 0: Direct match (no modification)
- Depth 1: Single swap on RO1 or RO2 (sorted by feature distance)
- Depth 2: Double swap (two independent single swaps)
- Max attempts configurable per scenario (500 for AULIA, 100 for MITA)
"""

import numpy as np
import csv
import os
import sys
import random
import math
import itertools
import hashlib
import time

try:
    import ascon
except ImportError:
    print("ERROR: ascon module not found. Install with: pip install ascon")
    sys.exit(1)

# ============================================================================
# SHARED PARAMETERS (harus sama dengan Alice!)
# ============================================================================
BLOCK_SIZE = 50
SHARED_SEED = 42

# SCENARIO PROFILES
PROFILES = {
    'mita': {
        'NUM_BINS': 8,
        'MIN_BINS_PER_RO': 8,   # 1 block; joint: N*(8!)^2 >> 256-bit into PA
        'AMP_QUANTUM': 2.0,
        'TV_QUANTUM': 5.0,
        'FUZZY_AMP_THRESHOLD': 3.0,
        'FUZZY_TV_THRESHOLD': 8.0,
        'SAFETY_NET_MAX_ATTEMPTS': 100,
    },
    'aulia': {
        'NUM_BINS': 4,           # Match Alice NUM_BINS_NOISY=4
        'MIN_BINS_PER_RO': 8,   # 2 blocks; (8!)^2 ≈ 2^30; PA covers rest
        'AMP_QUANTUM': 2.0,
        'TV_QUANTUM': 5.0,
        'FUZZY_AMP_THRESHOLD': 3.0,   # Match Alice FUZZY_AMP_THRESHOLD=3.0
        'FUZZY_TV_THRESHOLD': 8.0,    # Match Alice FUZZY_TV_THRESHOLD=8.0
        'SAFETY_NET_MAX_ATTEMPTS': 500,
    }
}

# SECURITY PARAMETERS
PIN_LENGTH = 256

# NOISE PERTURBATION PARAMETERS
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

# Active profile (set by main)
PROFILE = PROFILES['mita']

# Paths (overridden by pipeline or command line)
INPUT_SIGNAL = ""
INPUT_STATELOG = ""
INPUT_PAYLOAD = ""
OUTPUT_DIR = ""


# ============================================================================
# TAHAP 0: Noise Perturbation (MUST BE IDENTICAL TO ALICE)
# ============================================================================
def noise_perturbation(block_signal, block_idx, seed=NP_CONST):
    """
    Dispersi distribusi sinyal, deterministik per blok via NP_SEED + block_idx.
    HARUS IDENTIK dengan Alice!
    """
    prng = np.random.RandomState(seed + block_idx)
    perturbation = prng.uniform(0.5, 1.5, len(block_signal))
    return block_signal * perturbation


# ============================================================================
# TAHAP 1: Hybrid TRCP Feature Extraction (MUST BE IDENTICAL TO ALICE)
# ============================================================================
def extract_hybrid_features(y, num_bins):
    """
    Adaptive Multi-Bin dengan dua fitur per bin.
    Feature 1 (Amplitudo): dA = max - min per bin
    Feature 2 (Temporal):  TV = sum(|diff|) per bin
    """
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


def apply_privacy_amplification(binary_key: str, hashlength: int = 32) -> str:
    """
    Apply Privacy Amplification via Ascon-XOF.
    Squeezes the binary_key string to a uniform hashed binary string.
    hashlength=32 bytes = 256 bits.
    """
    key_bytes = int(binary_key, 2).to_bytes(hashlength, byteorder='big')
    pa_hash = ascon.hash(key_bytes, variant="Ascon-Xof", hashlength=hashlength)
    pa_binary = bin(int.from_bytes(pa_hash, byteorder='big'))[2:].zfill(hashlength * 8)
    return pa_binary


# ============================================================================
# TAHAP 2: Fuzzy Quantization (MUST BE IDENTICAL TO ALICE)
# ============================================================================
def fuzzy_quantize(values, quantum, fuzzy_threshold):
    """
    Fuzzy Quantization: Kuantisasi standar + merging nilai yang berdekatan.
    """
    q = np.round(values / quantum) * quantum

    sorted_unique = np.sort(np.unique(q))

    merge_map = {}
    if len(sorted_unique) > 0:
        group_start = sorted_unique[0]
        group_vals = [sorted_unique[0]]

        for k in range(1, len(sorted_unique)):
            if sorted_unique[k] - group_start <= fuzzy_threshold:
                group_vals.append(sorted_unique[k])
            else:
                group_representative = np.median(group_vals)
                for v in group_vals:
                    merge_map[v] = group_representative
                group_start = sorted_unique[k]
                group_vals = [sorted_unique[k]]

        group_representative = np.median(group_vals)
        for v in group_vals:
            merge_map[v] = group_representative

    q_fuzzy = np.array([merge_map.get(v, v) for v in q])
    return q_fuzzy


def generate_dual_ro(amp_features, tv_features, profile):
    """
    Generate RO1 (amplitude) dan RO2 (temporal) dari accumulated features.
    Menggunakan Fuzzy Quantization untuk robustness terhadap noise.
    """
    if len(amp_features) == 0:
        empty = np.array([], dtype=int)
        return empty, empty, np.array([]), np.array([])

    amps_q = fuzzy_quantize(amp_features, profile['AMP_QUANTUM'], profile['FUZZY_AMP_THRESHOLD'])
    tvs_q = fuzzy_quantize(tv_features, profile['TV_QUANTUM'], profile['FUZZY_TV_THRESHOLD'])

    RO1 = np.argsort(amps_q, kind='stable')
    RO2 = np.argsort(tvs_q, kind='stable')

    return RO1, RO2, amps_q, tvs_q


# ============================================================================
# TAHAP 3: Decapsulation (Dual-RO PRNG Seeding + Unshuffle)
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



def bob_decapsulate(ro1, ro2, shuffled_pin_str, hash_ascon):
    """
    Unshuffle PIN menggunakan dual-RO, verify via Ascon hash.
    """
    # P0-4: seed the permutation from the full 256-bit digest, not 64 bits of it.
    seed_bytes = ro_seed_bytes(ro1, ro2)
    shuffle_pattern = derive_shuffle_pattern(seed_bytes, PIN_LENGTH)
    # Undo Alice's Hamming-weight mask before undoing the permutation.
    shuffled_pin_str = xor_bits(shuffled_pin_str, pin_mask(seed_bytes, PIN_LENGTH))

    # Unshuffle: reverse the shuffle
    unshuffled = [''] * PIN_LENGTH
    for i, pos in enumerate(shuffle_pattern):
        unshuffled[pos] = shuffled_pin_str[i]
    unshuffled_pin = ''.join(unshuffled)

    # Verify hash
    computed_hash = ascon.hash(unshuffled_pin.encode(), variant='Ascon-Hash', hashlength=32).hex()
    match = (computed_hash == hash_ascon)

    return unshuffled_pin, match, seed_bytes.hex()


# ============================================================================
# SAFETY NET: Enhanced Recovery with Soft-Decision
# ============================================================================
def generate_swap_candidates(features_q, label):
    """
    Generate swap candidates sorted by feature distance (soft-decision).
    Pairs with smallest difference are most likely to have been swapped by noise.
    Returns list of (i, j, diff, label).
    """
    M = len(features_q)
    candidates = []
    for i in range(M):
        for j in range(i + 1, M):
            diff = abs(features_q[i] - features_q[j])
            candidates.append((i, j, diff, label))
    # Sort by diff: smallest first (most likely to be swapped)
    candidates.sort(key=lambda x: x[2])
    return candidates


def apply_swap(ro, i, j):
    """Apply a swap to RO: swap the positions of elements i and j."""
    ro_new = ro.copy()
    # Find where i and j are in the RO
    pos_i = np.where(ro_new == i)[0]
    pos_j = np.where(ro_new == j)[0]
    if len(pos_i) > 0 and len(pos_j) > 0:
        ro_new[pos_i[0]], ro_new[pos_j[0]] = ro_new[pos_j[0]], ro_new[pos_i[0]]
    return ro_new


def safety_net(ro1_orig, ro2_orig, amps_q, tvs_q, shuffled_pin_str, hash_ascon, max_attempts):
    """
    Enhanced Safety Net with Soft-Decision priority.

    Strategy:
    - Depth 0: Direct try (already failed before calling this)
    - Depth 1: Single swap on either RO1 or RO2
    - Depth 2: Double swap (one on RO1, one on RO2, or two on same)

    Returns: (unshuffled_pin, match, attempts, reason, ro_digest_hex)
    """
    # Generate swap candidates for both ROs
    amp_candidates = generate_swap_candidates(amps_q, 'AMP')
    tv_candidates = generate_swap_candidates(tvs_q, 'TV')

    # Interleave candidates: alternate AMP and TV, sorted by diff
    all_candidates = []
    all_candidates.extend(amp_candidates)
    all_candidates.extend(tv_candidates)
    # Re-sort by diff globally
    all_candidates.sort(key=lambda x: x[2])

    attempt = 0

    # DEPTH 1: Single swap
    for i, j, diff, label in all_candidates:
        if attempt >= max_attempts:
            break
        attempt += 1

        if label == 'AMP':
            ro1_mod = apply_swap(ro1_orig, i, j)
            ro2_mod = ro2_orig.copy()
        else:
            ro1_mod = ro1_orig.copy()
            ro2_mod = apply_swap(ro2_orig, i, j)

        unshuffled, match, ro_hex = bob_decapsulate(ro1_mod, ro2_mod, shuffled_pin_str, hash_ascon)
        if match:
            return unshuffled, True, attempt, f"CORRECTED_DEPTH_1 ({label} swap {i}<->{j}, diff={diff:.2f})", ro_hex

    # DEPTH 2: Double swap (one on each RO, or two on same RO)
    # Try combining top candidates
    top_amp = amp_candidates[:min(10, len(amp_candidates))]
    top_tv = tv_candidates[:min(10, len(tv_candidates))]

    # Cross-RO double swap: one AMP + one TV
    for (ai, aj, ad, _), (ti, tj, td, _) in itertools.product(top_amp, top_tv):
        if attempt >= max_attempts:
            break
        attempt += 1

        ro1_mod = apply_swap(ro1_orig, ai, aj)
        ro2_mod = apply_swap(ro2_orig, ti, tj)
        unshuffled, match, ro_hex = bob_decapsulate(ro1_mod, ro2_mod, shuffled_pin_str, hash_ascon)
        if match:
            return unshuffled, True, attempt, f"CORRECTED_DEPTH_2 (AMP {ai}<->{aj}/TV {ti}<->{tj})", ro_hex

    # Same-RO double swap: two swaps on RO1
    for idx1 in range(min(8, len(amp_candidates))):
        for idx2 in range(idx1 + 1, min(8, len(amp_candidates))):
            if attempt >= max_attempts:
                break
            attempt += 1
            ai1, aj1, _, _ = amp_candidates[idx1]
            ai2, aj2, _, _ = amp_candidates[idx2]
            ro1_mod = apply_swap(apply_swap(ro1_orig, ai1, aj1), ai2, aj2)
            ro2_mod = ro2_orig.copy()
            unshuffled, match, ro_hex = bob_decapsulate(ro1_mod, ro2_mod, shuffled_pin_str, hash_ascon)
            if match:
                return unshuffled, True, attempt, f"CORRECTED_DEPTH_2 (AMP {ai1}<->{aj1}+{ai2}<->{aj2})", ro_hex

    # Same-RO double swap: two swaps on RO2
    for idx1 in range(min(8, len(tv_candidates))):
        for idx2 in range(idx1 + 1, min(8, len(tv_candidates))):
            if attempt >= max_attempts:
                break
            attempt += 1
            ti1, tj1, _, _ = tv_candidates[idx1]
            ti2, tj2, _, _ = tv_candidates[idx2]
            ro1_mod = ro1_orig.copy()
            ro2_mod = apply_swap(apply_swap(ro2_orig, ti1, tj1), ti2, tj2)
            unshuffled, match, ro_hex = bob_decapsulate(ro1_mod, ro2_mod, shuffled_pin_str, hash_ascon)
            if match:
                return unshuffled, True, attempt, f"CORRECTED_DEPTH_2 (TV {ti1}<->{tj1}+{ti2}<->{tj2})", ro_hex

    return None, False, attempt, f"EXHAUSTED ({attempt} attempts)", ''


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


def load_payload(filepath):
    payload = []
    with open(filepath, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            payload.append({
                'block_idx': int(row['block_idx']),
                'block_range': row['block_range'],
                'valid_block_indices': row['valid_block_indices'],
                'accumulated_bins': int(row['accumulated_bins']),
                'masked_PIN_binary': row['masked_PIN_binary'],
                'hash_ascon': row['hash_ascon']
            })
    return payload


# ============================================================================
# MAIN PROCESSING
# ============================================================================
def main():
    global PROFILE, INPUT_SIGNAL, INPUT_STATELOG, INPUT_PAYLOAD, OUTPUT_DIR

    # Parse scenario argument
    scenario = 'mita'  # default
    scenario_key = None   # R1.6: kunci skenario (AULIA_S1, ...) untuk state MAC
    for i, arg in enumerate(sys.argv[1:], 1):
        if arg == '--scenario' and i < len(sys.argv) - 1:
            scenario = sys.argv[i + 1].lower()
        elif arg == '--skey' and i < len(sys.argv) - 1:
            scenario_key = sys.argv[i + 1]
        elif arg == '--noisy':  # backward compatibility
            scenario = 'aulia'

    if scenario not in PROFILES:
        print(f"Unknown scenario: {scenario}. Using 'mita' defaults.")
        scenario = 'mita'

    PROFILE = PROFILES[scenario]

    # Set paths (can be overridden by environment)
    bob_work = os.environ.get('BOB_WORK') or os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'work', 'bob')
    INPUT_SIGNAL = os.path.join(bob_work, "output/bob_hcap_output.csv")
    INPUT_STATELOG = os.path.join(bob_work, "output/bob_hcap_statelog.csv")
    INPUT_PAYLOAD = os.path.join(bob_work, "output/alice_public_payload.csv")
    OUTPUT_DIR = os.path.join(bob_work, "output")

    print("=" * 70)
    print(f"E-TRCP-LE v6.0 - BOB DECAPSULATION (Scenario: {scenario.upper()})")
    print("=" * 70)
    print(f"\n[CONFIG]")
    print(f"  NUM_BINS: {PROFILE['NUM_BINS']} per block")
    print(f"  MIN_BINS_PER_RO: {PROFILE['MIN_BINS_PER_RO']}")
    print(f"  PIN Length: {PIN_LENGTH} bits")
    print(f"  Safety Net Max: {PROFILE['SAFETY_NET_MAX_ATTEMPTS']} attempts")
    print(f"  AMP_QUANTUM: {PROFILE['AMP_QUANTUM']}, TV_QUANTUM: {PROFILE['TV_QUANTUM']}")
    print(f"  FUZZY_AMP: {PROFILE['FUZZY_AMP_THRESHOLD']}, FUZZY_TV: {PROFILE['FUZZY_TV_THRESHOLD']}")

    # Load data
    signal = load_hcap_signal(INPUT_SIGNAL)
    statelog = load_statelog(INPUT_STATELOG)
    payload_list = load_payload(INPUT_PAYLOAD)

    print(f"\n[INPUT]")
    print(f"  Signal: {len(signal)} samples")
    print(f"  Blocks: {len(statelog)}")
    print(f"  Payload entries: {len(payload_list)}")

    # Build block state lookup
    block_states = {}
    for info in statelog:
        block_states[info['block_idx']] = info

    results = []

    for payload_entry in payload_list:
        target_block_idx = payload_entry['block_idx']
        block_range = payload_entry['block_range']
        valid_indices_str = payload_entry['valid_block_indices']
        valid_indices = [int(x) for x in valid_indices_str.split(',')]
        accumulated_bins = payload_entry['accumulated_bins']
        shuffled_pin = payload_entry['masked_PIN_binary']
        hash_ascon = payload_entry['hash_ascon']

        # Accumulate features from valid blocks (same logic as Alice)
        acc_amps = []
        acc_tvs = []
        acc_samples = []

        skip = False
        for bidx in valid_indices:
            if bidx not in block_states:
                skip = True
                break

            state_info = block_states[bidx]
            if state_info['state'] == 'DROP':
                skip = True
                break

            start = bidx * BLOCK_SIZE
            end = min(start + BLOCK_SIZE, len(signal))
            block_signal = signal[start:end]

            if np.any(np.isnan(block_signal)):
                skip = True
                break

            if ETRCP_MODE in ('mean32', 'mean32x'):
                acc_samples.extend(block_signal.tolist())
                continue

            # TAHAP 0: Noise Perturbation (SAME AS ALICE)
            block_signal_np = noise_perturbation(block_signal, bidx)

            # TAHAP 1: Feature Extraction (SAME AS ALICE)
            amp_features, tv_features = extract_hybrid_features(
                block_signal_np, PROFILE['NUM_BINS']
            )

            if len(amp_features) == 0:
                skip = True
                break

            acc_amps.extend(amp_features.tolist())
            acc_tvs.extend(tv_features.tolist())

        if not skip and ETRCP_MODE in ('mean32', 'mean32x'):
            if len(acc_samples) < MEAN32_SPAN:
                skip = True
            else:
                _a, _t = mean32_features(acc_samples)
                acc_amps, acc_tvs = _a.tolist(), _t.tolist()

        if skip or len(acc_amps) == 0:
            results.append({
                'block_idx': target_block_idx,
                'block_range': block_range,
                'accumulated_bins': accumulated_bins,
                'bob_raw_PIN_binary': '',
                'bob_unshuffled_PIN_binary': '',
                'hash_match': 'NO',
                'status': 'FAIL',
                'corrected': 'NO',
                'recovery_attempts': 0,
                'wall_ms_direct': "0.000",
                'wall_ms_safety_net': "0.000",
                'wall_ms_decap_total': "0.000",
                'reason': 'BLOCK_UNAVAILABLE'
            })
            continue

        # TAHAP 2: Fuzzy Quantization + Dual-RO
        RO1, RO2, amps_q, tvs_q = generate_dual_ro(
            np.array(acc_amps), np.array(acc_tvs), PROFILE
        )

        # TAHAP 3: Direct Decapsulation (Depth 0)
        _t_decap_start = time.perf_counter()
        unshuffled_pin, match, ro_digest_hex = bob_decapsulate(RO1, RO2, shuffled_pin, hash_ascon)
        _wall_ms_direct = (time.perf_counter() - _t_decap_start) * 1000.0

        if match:
            # Privacy Amplification
            pa_key = apply_privacy_amplification(unshuffled_pin, hashlength=32)

            results.append({
                'block_idx': target_block_idx,
                'block_range': block_range,
                'accumulated_bins': accumulated_bins,
                'bob_raw_PIN_binary': unshuffled_pin,
                'bob_unshuffled_PIN_binary': pa_key,  # Rewriting with PA key
                'hash_match': 'YES',
                'status': 'SUCCESS',
                'corrected': 'NO',
                'recovery_attempts': 0,
                'wall_ms_direct': f"{_wall_ms_direct:.3f}",
                'wall_ms_safety_net': "0.000",
                'wall_ms_decap_total': f"{_wall_ms_direct:.3f}",
                'reason': 'HASH_VERIFIED',
                'ro_digest_hex': ro_digest_hex
            })
        else:
            # SAFETY NET: Try swap recovery
            _t_sn_start = time.perf_counter()
            recovered_pin, recovered, attempts, reason, ro_digest_hex = safety_net(
                RO1, RO2, amps_q, tvs_q, shuffled_pin, hash_ascon,
                PROFILE['SAFETY_NET_MAX_ATTEMPTS']
            )
            _wall_ms_sn = (time.perf_counter() - _t_sn_start) * 1000.0

            if recovered:
                # Privacy Amplification
                pa_key = apply_privacy_amplification(recovered_pin, hashlength=32)

                results.append({
                    'block_idx': target_block_idx,
                    'block_range': block_range,
                    'accumulated_bins': accumulated_bins,
                    'bob_raw_PIN_binary': recovered_pin,  # corrected pin == alice original (hash-verified)
                    'bob_unshuffled_PIN_binary': pa_key,
                    'hash_match': 'YES',
                    'status': 'SUCCESS',
                    'corrected': 'YES',
                    'recovery_attempts': attempts,
                    'wall_ms_direct': f"{_wall_ms_direct:.3f}",
                    'wall_ms_safety_net': f"{_wall_ms_sn:.3f}",
                    'wall_ms_decap_total': f"{(_wall_ms_direct + _wall_ms_sn):.3f}",
                    'reason': reason,
                    'ro_digest_hex': ro_digest_hex
                })
            else:
                results.append({
                    'block_idx': target_block_idx,
                    'block_range': block_range,
                    'accumulated_bins': accumulated_bins,
                    'bob_raw_PIN_binary': unshuffled_pin,
                    'bob_unshuffled_PIN_binary': unshuffled_pin,
                    'hash_match': 'NO',
                    'status': 'FAIL',
                    'corrected': 'NO',
                    'recovery_attempts': attempts,
                    'wall_ms_direct': f"{_wall_ms_direct:.3f}",
                    'wall_ms_safety_net': f"{_wall_ms_sn:.3f}",
                    'wall_ms_decap_total': f"{(_wall_ms_direct + _wall_ms_sn):.3f}",
                    'reason': reason
                })

    # Write results
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    output_file = os.path.join(OUTPUT_DIR, "bob_decapsulation_results.csv")

    with open(output_file, 'w', newline='') as f:
        fieldnames = [
            'block_idx', 'block_range', 'accumulated_bins',
            'bob_raw_PIN_binary', 'bob_unshuffled_PIN_binary', 'hash_match', 'status',
            'corrected', 'recovery_attempts',
            'wall_ms_direct', 'wall_ms_safety_net', 'wall_ms_decap_total',
            'reason', 'ro_digest_hex'
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in results:
            writer.writerow(row)

    # ── R1.6: MAC arah Bob->Alice atas bob_decapsulation_results.csv ──────────
    # Ditaruh di sini (Step 5) dan bukan di MR_ETRCP_SC_Bob.py (Step 8) karena
    # Alice mengambil berkas ini di Step 6, sebelum MR Bob dijalankan. Bob di
    # sini MEMPRODUKSI keluarannya sendiri, bukan mengkonsumsi milik Alice, jadi
    # payload yang belum terautentikasi tidak jadi soal untuk tag ini.
    # Primitif diimpor dari MR_ETRCP_SC_Bob supaya cuma ada SATU salinan
    # implementasi MAC di sisi Bob (harus byte-identik dengan sisi Alice).
    from MR_ETRCP_SC_Bob import (derive_mac_key, compute_transcript_mac,
                                 load_prev_final_key)
    mac_file = os.path.join(OUTPUT_DIR, "bob_transcript_mac.bin")
    # Selalu buang tag ronde sebelumnya dulu: clean_output_dirs sisi Alice tidak
    # menyentuh *.bin sebelum perbaikan R1.6, dan skrip ini juga bisa dijalankan
    # sendiri. Tag basi = Alice memverifikasi transkrip ronde LAIN.
    if os.path.exists(mac_file):
        os.remove(mac_file)
    k_prev_bytes = load_prev_final_key(scenario_key)
    if k_prev_bytes is None:
        print(f"\n[R1.6 BOOTSTRAP] no key at Alice's chain index for {scenario_key}, "
              f"transcript unauthenticated")
    else:
        tag_b2a = compute_transcript_mac(derive_mac_key(k_prev_bytes, 'B2A'),
                                         [(b'decap', output_file)])
        with open(mac_file, 'wb') as f:
            f.write(tag_b2a)
        print(f"\n[R1.6 MAC B2A] transcript tag written: {len(tag_b2a)*8} bit")

    # Summary
    success_count = sum(1 for r in results if r['status'] == 'SUCCESS')
    fail_count = sum(1 for r in results if r['status'] == 'FAIL')
    corrected_count = sum(1 for r in results if r['corrected'] == 'YES')
    total = success_count + fail_count

    print(f"\n[DECAPSULATION RESULTS]")
    print(f"  Total entries: {total}")
    print(f"  SUCCESS: {success_count} ({100*success_count/total:.1f}%)" if total > 0 else "  No entries")
    print(f"    Direct: {success_count - corrected_count}")
    print(f"    Corrected: {corrected_count}")
    print(f"  FAIL: {fail_count}")
    if corrected_count > 0:
        avg_attempts = np.mean([r['recovery_attempts'] for r in results if r['corrected'] == 'YES'])
        print(f"  Avg recovery attempts: {avg_attempts:.1f}")

    print(f"\n[OUTPUT]")
    print(f"  Results: {output_file}")
    print("\n" + "=" * 70)
    print("BOB DECAPSULATION COMPLETE (v6.0)")
    print("=" * 70)


if __name__ == "__main__":
    main()
