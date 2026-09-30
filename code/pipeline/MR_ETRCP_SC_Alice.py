#!/usr/bin/env python3
"""
MR_ETRCP_SC_Alice.py — Multi-Resolution Excursion TRCP with Seed Compression
Alice module. O(N log N) — no SVD, no MATRIX_PAM.

Novel Algorithm: MR-ETRCP-SC
ARBITER Decision 2026-04-01 | IJIES Research

Architecture:
  - Multi-Resolution excursion feature extraction at scales [8,32,64,128] (Mita)
    or [8,16,32,64] (Aulia) — 4 scales × 2048 bit = 8192 MR bits
  - Per-scale KeyCome: Alice AND Bob INDEPENDENTLY derive identical PIN via
    HMAC-SHA256(etrcp_shared_bytes || scale) — NO transport of masked_pin
  - Session overhead: session_seed (64b) + nonce (32b) + timestamp (32b) = 128 bit ONLY
  - Privacy amplification: Ascon-XOF on combined ETRCP + MR bits
"""

import numpy as np
import hashlib
import math
import hmac as hmac_lib
import time
import os
import csv
import ascon  # pip install ascon


class EntropyFailureException(Exception):
    """Raised when ETRCP Layer 1 produces 0 bits — pipeline must abort and retry."""
    pass


# ============================================================================
# PROFILES
# ============================================================================
PROFILES = {
    'mita': {
        'SCALES': [8, 32, 64, 128],   # 4-level MR: fast→medium→medium-slow→slow fading; 4×2048=8192 bits
        'PIN_LENGTH': 2048,
        'MIN_BINS_PER_RO': 8,
        'AMP_QUANTUM': 2.0,
        'TV_QUANTUM': 5.0,
        'FUZZY_AMP': 3.0,
        'FUZZY_TV': 8.0,
    },
    'aulia': {
        'SCALES': [8, 16, 32, 64],   # 4-level MR: matches MITA symmetry; 4×2048=8192 bits
        'PIN_LENGTH': 2048,
        'MIN_BINS_PER_RO': 4,
        'AMP_QUANTUM': 2.0,
        'TV_QUANTUM': 5.0,
        'FUZZY_AMP': 5.0,
        'FUZZY_TV': 12.0,
    },
}

NP_SEED = 137
BLOCK_SIZE = 50

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ALICE_WORK = os.environ.get("ALICE_WORK") or os.path.join(_REPO_ROOT, "work", "alice")
OUTPUT_DIR = f"{ALICE_WORK}/output"


# ============================================================================
# STEP 0: Noise Perturbation (deterministic, identical Alice & Bob)
# ============================================================================
def noise_perturbation(block_signal, block_idx, np_seed=NP_SEED):
    prng = np.random.RandomState(np_seed + block_idx)
    perturbation = prng.uniform(0.5, 1.5, len(block_signal))
    return block_signal * perturbation


def perturb_signal(signal, channel_seed=None):
    """Apply block-wise noise perturbation. Uses channel-derived seed (not hardcoded)."""
    if channel_seed is None:
        channel_seed = NP_SEED  # fallback for standalone use only
    N = len(signal)
    perturbed = np.empty_like(signal)
    for blk in range(int(np.ceil(N / BLOCK_SIZE))):
        s = blk * BLOCK_SIZE
        e = min(s + BLOCK_SIZE, N)
        perturbed[s:e] = noise_perturbation(signal[s:e], blk, channel_seed)
    return perturbed


def derive_channel_seed(signal):
    """
    Derive noise perturbation seed from first 10 RSSI values.
    Channel-specific, not hardcoded — prevents Eve from reproducing
    perturbation even with source code (Kerckhoffs principle).
    Returns: int seed
    """
    valid = signal[~np.isnan(signal)]
    seed_data = valid[:10].astype(np.float32).tobytes()
    seed_hash = hashlib.sha256(seed_data).digest()
    return int.from_bytes(seed_hash[:4], 'big')


# ============================================================================
# STEP 1: Multi-Resolution Excursion Feature Extraction
# ============================================================================
def extract_mr_features(signal, scale):
    """
    Extract amplitude-range and total-variation features from excursions
    at one scale. Window slide with 50% overlap. O(N).
    Returns: amp_features[], tv_features[]
    """
    N = len(signal)
    stride = max(1, scale // 2)
    amp_feats, tv_feats = [], []

    for start in range(0, N - scale + 1, stride):
        window = signal[start:start + scale]
        if len(window) < 2:
            continue
        mean_w = float(np.mean(window))
        above = window >= mean_w

        seg_start = 0
        exc_amps, exc_tvs = [], []
        for i in range(1, len(above)):
            if above[i] != above[i - 1]:
                seg = window[seg_start:i]
                exc_amps.append(float(np.max(seg) - np.min(seg)))
                exc_tvs.append(float(np.sum(np.abs(np.diff(seg)))) if len(seg) > 1 else 0.0)
                seg_start = i
        seg = window[seg_start:]
        exc_amps.append(float(np.max(seg) - np.min(seg)))
        exc_tvs.append(float(np.sum(np.abs(np.diff(seg)))) if len(seg) > 1 else 0.0)

        if exc_amps:
            amp_feats.append(float(np.mean(exc_amps)))
            tv_feats.append(float(np.mean(exc_tvs)))

    return np.array(amp_feats, dtype=float), np.array(tv_feats, dtype=float)


# ============================================================================
# STEP 2: Fuzzy Quantization
# ============================================================================
def fuzzy_quantize(values, quantum, fuzzy_threshold):
    """Standard quantization + merge adjacent values within fuzzy_threshold."""
    if len(values) == 0:
        return values
    q = np.round(values / quantum) * quantum
    # Use group-merge approach (identical to ETRCP_LE_Alice.py)
    sorted_unique = np.sort(np.unique(q))
    merge_map = {}
    if len(sorted_unique) > 0:
        group_start = sorted_unique[0]
        group_vals = [sorted_unique[0]]
        for k in range(1, len(sorted_unique)):
            if sorted_unique[k] - group_start <= fuzzy_threshold:
                group_vals.append(sorted_unique[k])
            else:
                rep = np.median(group_vals)
                for v in group_vals:
                    merge_map[v] = rep
                group_start = sorted_unique[k]
                group_vals = [sorted_unique[k]]
        rep = np.median(group_vals)
        for v in group_vals:
            merge_map[v] = rep
    return np.array([merge_map.get(v, v) for v in q])


# ============================================================================
# STEP 3: Relative Ordering — absolute quantized sequence (stable across Alice/Bob)
# ============================================================================
def derive_ro(amp_features, tv_features, profile):
    """
    Fuzzy quantize features -> encode each window as its absolute quantized
    combined value (scaled to integer) -> return as RO tuple.

    Using the absolute quantized value (not a data-relative rank/index)
    means Alice and Bob produce the same element wherever their windows
    fall into the same absolute quantization bin.  Agreement rate equals
    the fraction of windows where both sides land in the same bin —
    high when channels are correlated and QUANTUM is coarse enough.
    """
    min_bins = profile['MIN_BINS_PER_RO']
    if len(amp_features) < min_bins:
        return None
    q_amp = fuzzy_quantize(amp_features, profile['AMP_QUANTUM'], profile['FUZZY_AMP'])
    q_tv  = fuzzy_quantize(tv_features,  profile['TV_QUANTUM'],  profile['FUZZY_TV'])

    # Scale to integers (×10 to keep one decimal of tv contribution)
    combined_int = tuple(int(round((qa + qtv * 0.1) * 10)) for qa, qtv in zip(q_amp, q_tv))
    return combined_int


# Candidate scales the adaptive selector may draw from — the union of the two
# fixed profiles.  Measured min-entropy of the rank-order symbols decays
# monotonically with scale (SP 800-90B non-IID, 22 scenarios): median 0.67
# bit/symbol at scale 8 and 16, 0.42 at 32, 0.05 at 64, 0.002 at 128.  A fixed
# schedule therefore spends slots on sub-bands that carry no channel entropy.
MR_CANDIDATE_SCALES = [8, 16, 32, 64, 128]


def plugin_min_entropy(symbols):
    """-log2(p_max) over a symbol sequence.  Cheap stand-in for the SP 800-90B
    suite, which is an external C++ tool and far too slow to run inline.
    Validated against ea_non_iid over 173 (scenario, side, scale) triples:
    Pearson 0.856, and it picks the same top-2 scales in 32 of 41 cases."""
    if not symbols:
        return 0.0
    counts = {}
    for v in symbols:
        counts[v] = counts.get(v, 0) + 1
    return -math.log2(max(counts.values()) / len(symbols))


def select_scales(all_ro, k):
    """Pick the k scales whose rank-order symbols carry the most entropy.

    Ties break toward the finer scale, which the measurements favour.  Alice
    announces the result in the session overhead, so Bob never has to reproduce
    this decision from his own signal — that matters, because no local statistic
    agreed across Alice and Bob in more than 8 of 11 scenarios, and a
    disagreement here would desynchronise the HKDF domain separators and break
    key agreement outright."""
    ranked = sorted(all_ro.keys(),
                    key=lambda sc: (-plugin_min_entropy(all_ro[sc]), sc))
    return sorted(ranked[:k])


def scales_to_mask(scales):
    """One byte, bit i set when MR_CANDIDATE_SCALES[i] is in the schedule."""
    m = 0
    for i, sc in enumerate(MR_CANDIDATE_SCALES):
        if sc in scales:
            m |= (1 << i)
    return bytes([m])


def mask_to_scales(mask_byte):
    m = mask_byte if isinstance(mask_byte, int) else mask_byte[0]
    return [sc for i, sc in enumerate(MR_CANDIDATE_SCALES) if m & (1 << i)]


def dump_ro_symbols(all_ro, node, out_dir=None):
    """
    Write the pre-HKDF rank-order symbols to OUTPUT_DIR/<node>_ro_symbols_scale<N>.csv.

    The node prefix is load-bearing, not cosmetic: these are the only files in
    OUTPUT_DIR whose contents legitimately differ between the two sides, so an
    unprefixed name lets Bob's copy silently overwrite Alice's whenever the two
    land in one directory — turning an Alice-vs-Bob comparison into Alice-vs-Alice
    with plausible-looking numbers.

    These integers ARE the physical entropy source: NIST SP 800-90B non-IID must
    be estimated on them, not on combined_prepa (which is HKDF/SHAKE output and
    uniform by construction) and not on ro_digest_hex (a digest — unusable for
    entropy estimation). Columns node/scale keep rows self-describing when the
    two sides' files are merged; window_idx aligns Alice against Bob row by row.

    Pure observation — nothing in the derivation path reads these files, so a
    write failure warns and continues rather than breaking key agreement.
    """
    target = out_dir or OUTPUT_DIR
    try:
        os.makedirs(target, exist_ok=True)
        for scale, ro in all_ro.items():
            with open(f"{target}/{node}_ro_symbols_scale{scale}.csv", 'w', newline='') as f:
                w = csv.writer(f)
                w.writerow(['node', 'scale', 'window_idx', 'symbol'])
                w.writerows([node, scale, i, v] for i, v in enumerate(ro))
    except OSError as e:
        print(f"    [RO-DUMP WARN] {e}")


# ============================================================================
# STEP 4: KeyCome per scale — Alice AND Bob INDEPENDENTLY derive identical PIN
# ============================================================================
def compute_rssi_fingerprint(signal, quantum=2):
    """
    Multi-feature RSSI fingerprint v3 — 6 orthogonal features for ≥80 bit entropy.

    Features (orthogonal, no redundancy):
      F1: Mean RSSI          — average signal level (q=2)
      F2: Variance (σ²)      — spread/power (orthogonal to mean)
      F3: Shannon Entropy S  — distributional complexity S=-Σp_i·log2(p_i) (q=0.1)
      F4: LCR                — level crossing rate (q=20)
      F5: AFD                — average fade duration (pairs with LCR, orthogonal to it)
      F6: IQR (P75-P25)      — robust spread (orthogonal to variance for non-Gaussian)

    Removed: Autocorrelation (redundant with LCR), Fade rate (redundant with LCR)
    Returns: 24 bytes (6 × int32 big-endian). Estimated entropy: ~72-85 bit.
    """
    import struct
    sig = np.array(signal, dtype=float)
    valid = sig[~np.isnan(sig)]
    N = len(valid)

    if N == 0:
        return struct.pack('>iiiiii', 0, 0, 0, 0, 0, 0)

    # F1: Mean RSSI (q=2)
    mean_q = int(round(float(np.mean(valid)) / quantum)) * quantum

    # F2: Variance σ² (orthogonal to mean)
    variance = float(np.var(valid))
    variance_q = int(round(variance / 4)) * 4  # quantum=4

    # F3: Shannon Entropy from RSSI histogram (distributional complexity)
    # Bin the RSSI values into 16 bins for histogram
    hist, _ = np.histogram(valid, bins=16)
    hist = hist[hist > 0]  # remove empty bins
    if len(hist) > 0:
        p = hist / hist.sum()
        shannon_ent = float(-np.sum(p * np.log2(p)))
    else:
        shannon_ent = 0.0
    shannon_q = int(round(shannon_ent * 10))  # resolution 0.1 bit

    # F4: Level Crossing Rate (crossings per sample)
    mean_val = np.mean(valid)
    crossings = int(np.sum(np.abs(np.diff(np.sign(valid - mean_val))) > 0))
    lcr_q = int(round(crossings / 20)) * 20  # quantum=20

    # F5: Average Fade Duration (AFD = time below threshold / number of crossings)
    # AFD pairs with LCR but is orthogonal (duration vs. rate)
    below_mean = (valid < mean_val).astype(int)
    if crossings > 0:
        fade_duration = float(np.sum(below_mean)) / crossings
    else:
        fade_duration = 0.0
    afd_q = int(round(fade_duration * 5)) * 5  # resolution 0.2 samples (conservative)

    # F6: IQR (P75-P25) — robust spread, orthogonal to variance for non-Gaussian
    iqr = float(np.percentile(valid, 75) - np.percentile(valid, 25))
    iqr_q = int(round(iqr / 4)) * 4  # quantum=4

    return struct.pack('>iiiiii', mean_q, variance_q, shannon_q, lcr_q, afd_q, iqr_q)


# ── HKDF (RFC 5869) — proper entropy mixing ────────────────────────────────
def _hkdf_extract(salt, ikm):
    """HKDF-Extract: PRK = HMAC-SHA256(salt, ikm). Condenses non-uniform input."""
    import hmac as _hmac, hashlib as _hl
    if not salt:
        salt = b'\x00' * 32
    return _hmac.new(salt, ikm, _hl.sha256).digest()


def _hkdf_expand(prk, info, length):
    """HKDF-Expand: OKM = T(1)||T(2)||... truncated to length. Stretches uniform PRK."""
    import hmac as _hmac, hashlib as _hl
    n = (length + 31) // 32
    okm = b""
    t = b""
    for i in range(1, n + 1):
        t = _hmac.new(prk, t + info + bytes([i]), _hl.sha256).digest()
        okm += t
    return okm[:length]


# ── R1.6: MAC atas transkrip publik, dikunci kunci sesi ronde sebelumnya ────
# Menutup replay / injection / MITM / manipulasi transkrip (Reviewer 1 poin 6).
# Akar kunci = k_{i-1} = key_final_hex ronde sukses sebelumnya, satu-satunya
# rahasia yang IDENTIK di Alice dan Bob. Bukan K*_i (ratchet Alice-saja).
TRANSCRIPT_MAC_INFO = b'MR-ETRCP-SC-v3|transcript-mac-v1|'
TRANSCRIPT_MAC_LEN = 16   # 128-bit tag


def derive_mac_key(k_prev_bytes, direction):
    """Sub-kunci MAC per arah dari k_{i-1}. direction: 'A2B' atau 'B2A'.

    Domain separation per arah supaya tag satu arah tidak bisa di-replay
    sebagai tag arah lain. Mengembalikan 32 byte.
    """
    if direction not in ('A2B', 'B2A'):
        raise ValueError("direction must be 'A2B' or 'B2A'")
    return _hkdf_expand(k_prev_bytes, TRANSCRIPT_MAC_INFO + direction.encode(), 32)


def transcript_digest(labeled_file_paths):
    """SHA256 atas gabungan  label + b'|' + SHA256(isi berkas)  per entri, urut.

    labeled_file_paths: [(label_bytes, path atau None), ...] dengan urutan TETAP.
    Berkas opsional yang tidak ada menyumbang 32 byte nol, supaya "tidak ada"
    tidak ambigu dengan "ada tapi kosong". Hash per berkas dulu, baru digabung,
    supaya batas antar berkas tidak bisa digeser (canonical encoding).
    """
    blob = b''
    for label, path in labeled_file_paths:
        if path and os.path.exists(path):
            with open(path, 'rb') as fh:
                digest = hashlib.sha256(fh.read()).digest()
        else:
            digest = bytes(32)
        blob += label + b'|' + digest
    return hashlib.sha256(blob).digest()


def compute_transcript_mac(mac_key, labeled_file_paths):
    """HMAC-SHA256(mac_key, transcript_digest(...)) dipotong ke 16 byte."""
    return hmac_lib.new(mac_key, transcript_digest(labeled_file_paths),
                        hashlib.sha256).digest()[:TRANSCRIPT_MAC_LEN]


def verify_transcript_mac(mac_key, labeled_file_paths, received_tag):
    """True hanya jika received_tag cocok. Perbandingan waktu-konstan.

    Konvensi: mengembalikan bool, TIDAK pernah raise saat tidak cocok —
    pemanggil yang memutuskan abort. Tag kosong/None dianggap tidak cocok.
    """
    if not received_tag:
        return False
    return hmac_lib.compare_digest(
        compute_transcript_mac(mac_key, labeled_file_paths), received_tag)


def derive_channel_pin(etrcp_shared_bytes, scale, pin_length, channel_fp=b'', sid=b''):
    """
    Derive PIN via HKDF (RFC 5869) from ETRCP bytes + channel fingerprint.
    Alice and Bob call this identically — NO transport of PIN or masked_pin.

    channel_fp: 20-byte multi-feature RSSI fingerprint (v2).
    HKDF properly separates entropy mixing from key expansion:
      Extract: PRK = HMAC-SHA256(salt=channel_fp, ikm=etrcp_shared_bytes)
               → condenses identity (ETRCP) + position (fingerprint) into uniform PRK
      Expand:  OKM = HKDF-Expand(PRK, info="MR-ETRCP-SC-v2|scale=N", length)
               → stretches PRK to needed PIN bits using scale as domain separator

    Security: Eve who has etrcp_shared_bytes but wrong channel_fp gets wrong PRK
    → completely different PIN. Brute-force: ~2^29 fingerprint combinations.

    Returns: pin_bits (list of int, length = pin_length)
    """
    # HKDF-Extract: mix identity entropy + position entropy → uniform PRK
    prk = _hkdf_extract(salt=channel_fp, ikm=etrcp_shared_bytes)

    # HKDF-Expand: stretch PRK to pin_length bits, with scale as domain separator
    info = b"MR-ETRCP-SC-v2|scale=" + str(scale).encode()
    if sid:
        info = info + b"|sid=" + sid
    pin_bytes = _hkdf_expand(prk, info, pin_length // 8)

    pin_bits = []
    for byte in pin_bytes:
        for bit_pos in range(7, -1, -1):
            pin_bits.append((byte >> bit_pos) & 1)
    return pin_bits[:pin_length]


def alice_keycomes(scale, pin_length, etrcp_bits_shared, channel_fp=b'', sid=b''):
    """
    Alice KeyCome for one scale — channel-derived HMAC DRBG.
    Alice derives PIN independently (identical computation to Bob).
    NO masked_pin sent to Bob. NO pin_hash sent to Bob.

    Entropy Guard (Fail-Stop): if etrcp_shared_bytes is empty (zero ETRCP bits),
    raise EntropyFailureException — pipeline must abort and retry channel probing.
    Do NOT fall back to public data (Schneier: Fail-Stop principle).

    Returns: original_pin (list of int)
    """
    etrcp_bytes = bits_to_bytes(etrcp_bits_shared)

    if len(etrcp_bits_shared) == 0:
        raise EntropyFailureException(
            "ABORT: ETRCP Layer 1 produced 0 bits. "
            "Channel probing must be retried for fresh entropy. "
            "Do NOT use public data as entropy source (Schneier: Fail-Stop)."
        )

    pin_bits = derive_channel_pin(etrcp_bytes, scale, pin_length, channel_fp=channel_fp, sid=sid)
    return pin_bits


# ============================================================================
# HELPER
# ============================================================================
def bits_to_bytes(bits):
    """Convert list of int bits to bytes (zero-pad to multiple of 8)."""
    bits = list(bits)
    if len(bits) % 8 != 0:
        bits = bits + [0] * (8 - len(bits) % 8)
    return bytes(
        int(''.join(str(b) for b in bits[i:i + 8]), 2)
        for i in range(0, len(bits), 8)
    )


def load_rssi_csv(filepath):
    """Load RSSI from single-column or multi-column CSV."""
    values = []
    with open(filepath, 'r') as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        sig_col = None
        for col in fieldnames:
            if 'hcap_signal_dbm' in col:
                sig_col = col
                break
        if sig_col is None:
            for col in fieldnames:
                if 'signal_dbm' in col or 'rssi' in col.lower() or 'dbm' in col.lower() or 'hcap' in col.lower():
                    sig_col = col
                    break
        if sig_col is None and fieldnames:
            sig_col = fieldnames[-1]
        for row in reader:
            try:
                val = row.get(sig_col, '').strip().strip('"')
                if val and val.lower() != 'nan':
                    values.append(float(val))
            except (ValueError, TypeError):
                continue
    return np.array(values, dtype=float)


def load_etrcp_bits_from_groundtruth(groundtruth_path, success_block_ids=None):
    """
    Load original PIN bits from ETRCP_LE groundtruth CSV.
    If success_block_ids is provided (set/list of int block_idx),
    only include bits from those blocks. This lets Alice filter to
    exactly the blocks Bob successfully decoded, ensuring bit-count match.
    """
    bits = []
    try:
        with open(groundtruth_path, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if success_block_ids is not None:
                    try:
                        blk = int(row.get('block_idx', -1))
                    except (ValueError, TypeError):
                        blk = -1
                    if blk not in success_block_ids:
                        continue
                pin_str = row.get('original_PIN_binary', '')
                for ch in pin_str:
                    if ch in ('0', '1'):
                        bits.append(int(ch))
    except FileNotFoundError:
        pass
    return bits


# ============================================================================
# MAIN FUNCTION: generate_key_mr (Alice side)
# ============================================================================
def load_ro_digest_blob(csv_path, success_block_ids=None, bob_side=False):
    """Concatenate the per-round rank-order digests (P0-2 HKDF salt input).

    Reads the same rows, in the same order, as the PIN loader above, so Alice
    and Bob build an identical blob whenever Layer 1 succeeded.
    """
    blob = b''
    try:
        with open(csv_path, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if bob_side:
                    if row.get('status', '') != 'SUCCESS':
                        continue
                    if row.get('hash_match', '') != 'YES':
                        continue
                elif success_block_ids is not None:
                    try:
                        blk = int(row.get('block_idx', -1))
                    except (ValueError, TypeError):
                        blk = -1
                    if blk not in success_block_ids:
                        continue
                digest_hex = (row.get('ro_digest_hex') or '').strip()
                if digest_hex:
                    blob += bytes.fromhex(digest_hex)
    except FileNotFoundError:
        pass
    return blob


def generate_key_mr(signal, etrcp_bits, scenario='mita', ro_digest_blob=b''):
    """
    MR-ETRCP-SC Alice main function.

    Args:
        signal     : H-CAP processed signal array (N samples)
        etrcp_bits : output bits from ETRCP_LE layer (list of int 0/1)
        scenario   : 'mita' or 'aulia'

    Returns:
        combined_prepa  : list of bits (ETRCP_LE bits + MR bits)
        key_final_hex   : 64-char hex string (256-bit post-PA key)
        overhead_bytes  : bytes, 16 bytes (128 bit session metadata only)
        debug           : dict with diagnostics
    """
    profile = PROFILES[scenario]
    sig = np.array(signal, dtype=float)
    N = len(sig)

    _stage_ms = {}
    def _pc(): return time.perf_counter()
    _t_total = _pc()

    # STEP 0: Noise Perturbation (channel-seeded)
    _t0 = _pc()
    channel_seed = derive_channel_seed(sig)
    perturbed = perturb_signal(sig, channel_seed)
    _stage_ms['noise_perturbation'] = (_pc() - _t0) * 1000.0

    # RSSI position fingerprint — stored for forward secrecy / Eve audit, NOT used as HKDF salt.
    # Using raw RSSI fp as HKDF salt breaks key agreement (Alice and Bob have different RSSI).
    # Instead, derive a SHARED fingerprint from the ETRCP bytes that both sides agree on.
    rssi_fp_bytes = compute_rssi_fingerprint(sig)  # kept for debug / forward secrecy

    etrcp_bytes_for_fp = bits_to_bytes(etrcp_bits) if etrcp_bits else b'\x00' * 4
    # P0-2: bind the channel-derived rank-order digest into the HKDF salt.
    # Previously the salt was SHA256(P), a deterministic function of the PIN, so
    # every one of the 8,192 expanded bits traced back to that single 256-bit
    # value and H_inf(K_pool) could never exceed |P_bits|. Folding in the digest
    # of E = RO1||RO2 — which both nodes hold identically once Layer 1 verifies,
    # and which Eve cannot reproduce from a decorrelated channel — makes the pool
    # inherit the rank-order min-entropy the security analysis assumes.
    shared_fp_bytes = hashlib.sha256(
        b'MR-ETRCP-SC-v3|RO|' + ro_digest_blob + b'|PIN|' + etrcp_bytes_for_fp
    ).digest()[:24]

    # STEP 1-4: Per-scale feature extraction + channel-derived KeyCome
    all_ro = {}
    all_original_pins = []   # list of bit lists
    _ms_mr_feat = 0.0
    _ms_hkdf_pin = 0.0

    # Pass 1: extract MR features at every candidate scale, then keep only the
    # most informative len(profile['SCALES']) of them.  The slot count is
    # unchanged, so the pre-PA pool size and KGR are unaffected — what changes is
    # which sub-bands occupy the slots.
    _all_ro_cand = {}
    for scale in MR_CANDIDATE_SCALES:
        _t0 = _pc()
        amp_feats, tv_feats = extract_mr_features(perturbed, scale)
        ro = derive_ro(amp_feats, tv_feats, profile)
        _ms_mr_feat += (_pc() - _t0) * 1000.0
        if ro is None:
            ro = tuple(range(profile['MIN_BINS_PER_RO']))
        _all_ro_cand[scale] = ro

    scales = select_scales(_all_ro_cand, len(profile['SCALES']))
    all_ro = {sc: _all_ro_cand[sc] for sc in scales}

    dump_ro_symbols(all_ro, 'alice')

    # Compute session_seed early — binds multi-scale MR analysis into every HKDF expansion
    ro_concat_early = ''.join(str(all_ro[s]) for s in scales)
    session_seed = int.from_bytes(hashlib.sha256(ro_concat_early.encode()).digest()[:8], 'big')
    sid_hex = session_seed.to_bytes(8, 'big').hex().encode()

    # Pass 2: HKDF derivation with session_seed embedded as domain separator in info string
    # MR excursion features now contribute to every scale-specific PIN derivation.
    for scale in scales:
        _t0 = _pc()
        orig_pin = alice_keycomes(scale, profile['PIN_LENGTH'], etrcp_bits,
                                  channel_fp=shared_fp_bytes, sid=sid_hex)
        _ms_hkdf_pin += (_pc() - _t0) * 1000.0
        all_original_pins.extend(orig_pin)

    _stage_ms['mr_feature_extraction'] = _ms_mr_feat
    _stage_ms['hkdf_pin_derivation'] = _ms_hkdf_pin

    # STEP 5: Concatenate then apply SHAKE-256 XOF whitening
    # SHAKE-256 is an extendable output function (XOF) — produces cryptographically
    # uniform bits from any input regardless of input bias. More robust than
    # HMAC-CTR which can produce biased output when input bits serve as HMAC key
    # (HMAC key is hashed via SHA256 for long keys, losing uniformity guarantee).
    # Both Alice and Bob apply identical whitening, so key agreement is preserved.
    _t0 = _pc()
    raw_combined = list(etrcp_bits) + all_original_pins
    _raw_bytes = bits_to_bytes(raw_combined)
    _n_bits = len(raw_combined)
    _whitened = hashlib.shake_256(_raw_bytes).digest((_n_bits + 7) // 8)
    combined_prepa = [(_whitened[i // 8] >> (7 - i % 8)) & 1 for i in range(_n_bits)]
    _stage_ms['shake256_whitening'] = (_pc() - _t0) * 1000.0

    # STEP 6: Privacy Amplification via Ascon-XOF
    _t0 = _pc()
    combined_bytes = bits_to_bytes(combined_prepa)
    key_final_bytes = ascon.hash(combined_bytes, variant="Ascon-Xof", hashlength=32)
    key_final_hex = key_final_bytes.hex()
    _stage_ms['ascon_xof_pa'] = (_pc() - _t0) * 1000.0

    # STEP 7: Build 128-bit session overhead (session metadata only — no PIN transport)
    # session_seed already computed in Pass 1 above
    nonce = os.urandom(4)
    timestamp = int(time.time()) & 0xFFFFFFFF
    # +1 byte: the adaptive scale schedule, announced one-way so Bob derives the
    # same HKDF domain separators.  128 -> 136 bit of session overhead.
    overhead_bytes = (
        session_seed.to_bytes(8, 'big') +
        nonce +
        timestamp.to_bytes(4, 'big') +
        scales_to_mask(scales)
    )

    _stage_ms['mr_total'] = (_pc() - _t_total) * 1000.0
    debug = {
        'n_samples': N,
        'scenario': scenario,
        'scales_used': scales,
        'ro_lengths': {s: len(all_ro[s]) for s in scales},
        'etrcp_bits_count': len(etrcp_bits),
        'mr_bits_count': len(all_original_pins),
        'combined_prepa_count': len(combined_prepa),
        'overhead_bits': len(overhead_bytes) * 8,
        'session_seed_int': session_seed,
        'fingerprint_hex': rssi_fp_bytes.hex(),  # for forward secrecy K_i = Hash(K_{i-1} XOR f_i)
        'stage_ms': _stage_ms,
    }

    return combined_prepa, key_final_hex, overhead_bytes, debug


def verify_alignment(my_session_seed_int, alice_session_seed_int):
    """Lightweight mismatch detection. Returns True if orderings match."""
    a = my_session_seed_int.to_bytes(8, 'big')
    b = alice_session_seed_int.to_bytes(8, 'big')
    return hmac_lib.compare_digest(a, b)


# ============================================================================
# STANDALONE TEST
# ============================================================================
if __name__ == "__main__":
    import sys

    scenario = sys.argv[1] if len(sys.argv) > 1 else 'mita'
    print(f"MR_ETRCP_SC_Alice.py — standalone test (scenario={scenario})")

    # H-CAP output of the most recent pipeline run (the old files/output_hcap/ tree is not shipped)
    hcap_path = f"{OUTPUT_DIR}/alice_hcap_output.csv"

    signal = load_rssi_csv(hcap_path)
    print(f"  Loaded {len(signal)} H-CAP samples")

    etrcp_bits = load_etrcp_bits_from_groundtruth(f"{OUTPUT_DIR}/alice_groundtruth_PINs.csv")
    ro_blob = load_ro_digest_blob(f"{OUTPUT_DIR}/alice_groundtruth_PINs.csv")
    print(f"  ETRCP bits: {len(etrcp_bits)}  RO digest blob: {len(ro_blob)} B")

    t0 = time.time()
    combined, key_hex, overhead, debug = generate_key_mr(signal, etrcp_bits, scenario,
                                                        ro_digest_blob=ro_blob)
    t_compute = time.time() - t0

    print(f"\n  [RESULTS]")
    print(f"  Scenario:        {scenario}")
    print(f"  N samples:       {debug['n_samples']}")
    print(f"  Scales:          {debug['scales_used']}")
    print(f"  RO lengths:      {debug['ro_lengths']}")
    print(f"  ETRCP bits:      {debug['etrcp_bits_count']}")
    print(f"  MR bits:         {debug['mr_bits_count']}")
    print(f"  Combined pre-PA: {debug['combined_prepa_count']} bits")
    print(f"  Overhead:        {debug['overhead_bits']} bits (session metadata only, no PIN transport)")
    print(f"  Key (256-bit):   {key_hex}")
    print(f"  Compute time:    {t_compute:.3f}s")

    assert len(overhead) == 17, f"FAIL: overhead={len(overhead)*8} bit (8B seed + 4B nonce + 4B ts + 1B scale mask)"
    assert len(combined) >= 200, f"FAIL: combined={len(combined)} bits"
    expected_mr_bits = len(debug['scales_used']) * 2048
    assert debug['mr_bits_count'] == expected_mr_bits, \
        f"FAIL: mr_bits={debug['mr_bits_count']} expected {expected_mr_bits}"
    print(f"\n  [ASSERTIONS PASSED]")
