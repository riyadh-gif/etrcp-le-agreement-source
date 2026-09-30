#!/usr/bin/env python3
"""
MR_ETRCP_SC_Bob.py — Multi-Resolution Excursion TRCP with Seed Compression
Bob module. O(N log N) — no SVD, no MATRIX_PAM.
Bob's local session overhead (session_seed 64 + nonce 32 + timestamp 32) = 128 bit,
built locally, never transmitted. The overhead actually RECEIVED from Alice is
136 bit (17-byte alice_mr_overhead.bin, includes scale-mask byte), read separately.

Novel Algorithm: MR-ETRCP-SC
ARBITER Decision 2026-04-01 | IJIES Research

Bob side:
  - Independently derives identical PIN per scale via HMAC-SHA256(etrcp_shared_bytes || scale)
  - NO mr_payloads JSON received from Alice — Bob computes PIN independently
  - Combines ETRCP_LE bits + channel-derived MR bits for privacy amplification
"""

import numpy as np

import hashlib as _hashlib_kdr

def _kdr_keystream(key_hex, length):
    """SHAKE-256(key || label) stream cipher for KDR eval channel."""
    key_bytes = bytes.fromhex(key_hex) if key_hex else b'' * 32
    return _hashlib_kdr.shake_256(key_bytes + b'kdr_eval_channel_v1').digest(length)

import hashlib
import hmac as hmac_lib
import time
import os
import csv
import json
import ascon  # pip install ascon

# ============================================================================
# PROFILES (identical to Alice)
# ============================================================================
PROFILES = {
    'mita': {
        'SCALES': [8, 32, 64, 128],   # 4-level MR: 4x2048=8192 bits
        'PIN_LENGTH': 2048,
        'MIN_BINS_PER_RO': 8,
        'AMP_QUANTUM': 2.0,
        'TV_QUANTUM': 5.0,
        'FUZZY_AMP': 3.0,
        'FUZZY_TV': 8.0,
    },
    'aulia': {
        'SCALES': [8, 16, 32, 64],   # 4-level MR; 4x2048=8192 bits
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
BOB_WORK = os.environ.get("BOB_WORK") or os.path.join(_REPO_ROOT, "work", "bob")
OUTPUT_DIR = f"{BOB_WORK}/output"


# ============================================================================
# STEP 0: Noise Perturbation (deterministic, identical Alice & Bob)
# ============================================================================
def noise_perturbation(block_signal, block_idx, np_seed=NP_SEED):
    prng = np.random.RandomState(np_seed + block_idx)
    perturbation = prng.uniform(0.5, 1.5, len(block_signal))
    return block_signal * perturbation


def perturb_signal(signal):
    """Apply block-wise noise perturbation to full signal array."""
    N = len(signal)
    perturbed = np.empty_like(signal)
    for blk in range(int(np.ceil(N / BLOCK_SIZE))):
        s = blk * BLOCK_SIZE
        e = min(s + BLOCK_SIZE, N)
        perturbed[s:e] = noise_perturbation(signal[s:e], blk)
    return perturbed


# ============================================================================
# STEP 1: Multi-Resolution Excursion Feature Extraction (identical to Alice)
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
# STEP 2: Fuzzy Quantization (identical group-merge approach to Alice)
# ============================================================================
def fuzzy_quantize(values, quantum, fuzzy_threshold):
    """Standard quantization + merge adjacent values within fuzzy_threshold."""
    if len(values) == 0:
        return values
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
# STEP 3: Relative Ordering — absolute quantized sequence (identical to Alice)
# ============================================================================
def derive_ro(amp_features, tv_features, profile):
    """
    Fuzzy quantize features -> encode each window as its absolute quantized
    combined value (scaled to integer) -> return as RO tuple.
    Identical to Alice's derive_ro — must stay in sync.
    """
    min_bins = profile['MIN_BINS_PER_RO']
    if len(amp_features) < min_bins:
        return None
    q_amp = fuzzy_quantize(amp_features, profile['AMP_QUANTUM'], profile['FUZZY_AMP'])
    q_tv  = fuzzy_quantize(tv_features,  profile['TV_QUANTUM'],  profile['FUZZY_TV'])

    combined_int = tuple(int(round((qa + qtv * 0.1) * 10)) for qa, qtv in zip(q_amp, q_tv))
    return combined_int


# Must stay byte-identical to MR_ETRCP_SC_Alice.py: the index of a scale in this
# list is its bit position in the announced schedule mask.
MR_CANDIDATE_SCALES = [8, 16, 32, 64, 128]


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
# STEP 4: Bob KeyCome per scale — channel-derived HMAC DRBG (identical to Alice)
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
    hist, _ = np.histogram(valid, bins=16)
    hist = hist[hist > 0]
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
    below_mean = (valid < mean_val).astype(int)
    if crossings > 0:
        fade_duration = float(np.sum(below_mean)) / crossings
    else:
        fade_duration = 0.0
    afd_q = int(round(fade_duration * 5)) * 5  # resolution 0.2 samples

    # F6: IQR (P75-P25) — robust spread, orthogonal to variance for non-Gaussian
    iqr = float(np.percentile(valid, 75) - np.percentile(valid, 25))
    iqr_q = int(round(iqr / 4)) * 4  # quantum=4

    return struct.pack('>iiiiii', mean_q, variance_q, shannon_q, lcr_q, afd_q, iqr_q)


def _hkdf_extract(salt, ikm):
    """HKDF-Extract: PRK = HMAC-SHA256(salt, ikm). Condenses non-uniform input."""
    import hmac as _hmac, hashlib as _hl
    if not salt:
        salt = bytes(32)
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
# CERMIN PERSIS MR_ETRCP_SC_Alice.py:358-411. Byte-identik atau tag tidak akan
# pernah cocok. Jangan "rapikan" salah satu sisi saja.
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


# ── R1.6: k_{i-1} milik Bob — cermin run_pipeline_mr.py:112-145 di sisi Alice ──
# Bob menyimpan key_final_hex-nya sendiri; saat ronde sukses angkanya identik
# dengan milik Alice, jadi kedua sisi menurunkan kunci MAC yang sama.
SESSION_STATE_DIR = os.path.join(BOB_WORK, "session_state")


# R43: Bob menyimpan PASANGAN (indeks, kunci), bukan satu kunci. Sebabnya:
# verify_alignment/sigma_ss memang normal-mismatch, jadi Bob tak punya orakel
# sukses dan dulu ia menyimpan tanpa syarat -- setiap ronde key_match False
# membuat rantainya maju sendiri dan sesi berikutnya mati permanen di kedua
# arah (diukur: R43, 0 dari 27 sesi pasca-kegagalan selamat; dengan perbaikan
# ini 26 dari 27). Alice mengumumkan indeksnya di Step 4; Bob memakainya untuk
# memilih kunci yang Alice benar-benar pegang.
#
# Tiga aturan, seragam, tanpa kasus khusus bootstrap:
#   1. buang tiap pasangan berindeks LEBIH TINGGI dari yang Alice umumkan
#      (Alice tak pernah mundur, jadi itu kunci yang ia tak pernah simpan);
#   2. pakai pasangan berindeks TEPAT SAMA untuk tanda tangan B2A dan
#      verifikasi A2B; tak ada = bootstrap;
#   3. simpan kunci sesi ini di alice_idx+1, pertahankan yang di alice_idx.
# Jendela Bob karenanya tak pernah lebih dari dua, dan selalu memuat kunci Alice.
def prev_final_key_file(scenario_key):
    return os.path.join(SESSION_STATE_DIR, f"{scenario_key}_kidx.json")


def read_alice_chain_idx():
    """Indeks rantai yang Alice umumkan di Step 4. Tak ada berkas = 0."""
    path = os.path.join(OUTPUT_DIR, "alice_chain_idx.txt")
    try:
        with open(path) as f:
            return int(f.read().strip())
    except Exception:
        return 0


def load_chain_pairs(scenario_key):
    """{indeks: kunci 32 byte} milik Bob."""
    if not scenario_key:
        return {}
    path = prev_final_key_file(scenario_key)
    if not os.path.exists(path):
        return {}
    try:
        with open(path, 'r') as f:
            state = json.load(f)
        out = {}
        for i, h in (state.get('pairs') or {}).items():
            if h and len(h) == 64:
                out[int(i)] = bytes.fromhex(h)
        return out
    except Exception:
        return {}


def _store_chain_pairs(scenario_key, pairs):
    os.makedirs(SESSION_STATE_DIR, exist_ok=True)
    with open(prev_final_key_file(scenario_key), 'w') as f:
        json.dump({'pairs': {str(i): k.hex() for i, k in pairs.items()},
                   'scenario': scenario_key,
                   'timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())},
                  f, indent=2)


def load_prev_final_key(scenario_key):
    """Kunci MAC untuk ronde ini: pasangan berindeks sama dengan Alice.

    Nama dipertahankan supaya situs pemanggil di ETRCP_LE_Bob.py tidak berubah.
    Aturan 1 (pemangkasan) dijalankan dan dipersistensi di sini; idempoten, jadi
    aman dipanggil dua kali (Step 5 lalu Step 8).
    """
    if not scenario_key:
        return None
    # Pemangkasan HANYA di memori. Jangan pernah persistensikan di sini:
    # alice_chain_idx.txt belum terautentikasi pada titik ini (memang harus
    # dibaca sebelum kunci MAC dipilih), jadi menulisnya ke disk membuat lawan
    # yang memutar ulang indeks lama MENGHAPUS PERMANEN kunci pending Bob dan
    # memaksa desinkronisasi -- persis yang perbaikan ini seharusnya tutup.
    # Pemangkasan yang bertahan dikerjakan save_prev_final_key, yang baru jalan
    # setelah tag A2B terverifikasi.
    return load_chain_pairs(scenario_key).get(read_alice_chain_idx())


def save_prev_final_key(key_hex, scenario_key):
    """Simpan k_i di alice_idx+1, pertahankan pasangan di alice_idx."""
    alice_idx = read_alice_chain_idx()
    pairs = load_chain_pairs(scenario_key)
    keep = {alice_idx: pairs[alice_idx]} if alice_idx in pairs else {}
    keep[alice_idx + 1] = bytes.fromhex(key_hex)
    _store_chain_pairs(scenario_key, keep)


# R43: cache nonce. Jendela dua-kunci membuat transkrip A2B sesi tepat
# sebelumnya bisa diputar ulang (terukur: satu dari empat umur yang diuji
# berubah dari ditolak jadi DITERIMA). nonce_i sudah ada di OH_i offset [8:12]
# dan IKUT ditandatangani tag, jadi menolak nonce yang pernah dipakai menutup
# jendela itu tanpa bit tambahan di kabel.
# Diperiksa SESUDAH MAC lolos: kalau tidak, lawan bisa meracuni cache dengan
# nonce yang tak pernah Alice kirim dan mengunci sesi sah berikutnya.
NONCE_CACHE_MAX = 256


def nonce_cache_file(scenario_key):
    return os.path.join(SESSION_STATE_DIR, f"{scenario_key}_nonce.json")


def check_and_record_nonce(scenario_key, overhead_path):
    """True kalau nonce segar (dan dicatat). False kalau pernah dipakai."""
    if not scenario_key:
        return True
    try:
        with open(overhead_path, 'rb') as f:
            nonce = f.read()[8:12]
    except OSError:
        return True                      # tak ada OH_i: bukan jalur replay ini
    if len(nonce) != 4:
        return True
    path = nonce_cache_file(scenario_key)
    seen = []
    if os.path.exists(path):
        try:
            with open(path) as f:
                seen = json.load(f).get('seen', [])
        except Exception:
            seen = []
    h = nonce.hex()
    if h in seen:
        return False
    seen.append(h)
    os.makedirs(SESSION_STATE_DIR, exist_ok=True)
    with open(path, 'w') as f:
        json.dump({'seen': seen[-NONCE_CACHE_MAX:], 'scenario': scenario_key}, f)
    return True


def derive_channel_pin(etrcp_shared_bytes, scale, pin_length, channel_fp=b'', sid=b''):
    """
    Derive PIN via HKDF (RFC 5869) from ETRCP bytes + channel fingerprint.
    IDENTICAL to Alice derive_channel_pin — must stay in sync.

    Extract: PRK = HMAC-SHA256(salt=channel_fp, ikm=etrcp_shared_bytes)
    Expand:  OKM = HKDF-Expand(PRK, info="MR-ETRCP-SC-v2|scale=N|sid=<hex>", length)

    Returns: pin_bits (list of int, length = pin_length)
    """
    prk = _hkdf_extract(salt=channel_fp, ikm=etrcp_shared_bytes)
    info = b"MR-ETRCP-SC-v2|scale=" + str(scale).encode()
    if sid:
        info = info + b"|sid=" + sid
    pin_bytes = _hkdf_expand(prk, info, pin_length // 8)

    pin_bits = []
    for byte in pin_bytes:
        for bit_pos in range(7, -1, -1):
            pin_bits.append((byte >> bit_pos) & 1)
    return pin_bits[:pin_length]


def bob_keycomes_one_scale(scale, pin_length, etrcp_bits_shared, channel_fp=b'', public_payload_hash=None, sid=b''):
    """
    Bob per-scale KeyCome — channel-derived HMAC DRBG.
    Bob derives PIN independently (identical computation to Alice).
    NO masked_pin received. NO pin_hash verification needed.

    FIX-2 Entropy Guard: if etrcp_shared_bytes is empty (zero ETRCP bits),
    fall back to public_payload_hash (hash of alice_public_payload.csv contents)
    which is identical on both sides since Alice sends that file to Bob.

    Returns: pin_bits (list of int)
    """
    etrcp_bytes = bits_to_bytes(etrcp_bits_shared)

    # Entropy guard: fallback when no ETRCP bits available
    if len(etrcp_bits_shared) == 0:
        if public_payload_hash is not None and len(public_payload_hash) > 0:
            etrcp_bytes = public_payload_hash
        else:
            etrcp_bytes = b'\x00' * 32  # last resort: deterministic but not private

    pin_bits = derive_channel_pin(etrcp_bytes, scale, pin_length, channel_fp=channel_fp, sid=sid)
    return pin_bits


def hash_public_payload(public_payload_path):
    """
    Compute SHA-256 hash of the alice_public_payload.csv content.
    Identical on Alice and Bob (Alice sends this file to Bob in Step 4).
    Returns 32 bytes.
    """
    try:
        with open(public_payload_path, 'rb') as f:
            content = f.read()
        return hashlib.sha256(content).digest()
    except FileNotFoundError:
        return b'\x00' * 32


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


def load_etrcp_bits_from_groundtruth(groundtruth_path):
    """
    Load PIN bits from ETRCP_LE decapsulation results CSV (Bob-side).
    Includes ALL SUCCESS+hash_match=YES blocks (corrected=NO and corrected=YES).
    Uses bob_raw_PIN_binary for ALL blocks:
    - corrected=NO : bob_raw_PIN_binary = unshuffled_pin (hash-verified == alice original)
    - corrected=YES: bob_raw_PIN_binary = recovered_pin  (hash-verified == alice original)
    Must mirror Alice load_etrcp_bits_from_groundtruth filter (status=SUCCESS, hash_match=YES).
    """
    bits = []
    try:
        with open(groundtruth_path, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get('status', '') != 'SUCCESS':
                    continue
                if row.get('hash_match', '') != 'YES':
                    continue
                pin_str = row.get('bob_raw_PIN_binary', '')
                for ch in pin_str:
                    if ch in ('0', '1'):
                        bits.append(int(ch))
    except FileNotFoundError:
        pass
    return bits


# ============================================================================
# MAIN FUNCTION: generate_key_mr (Bob side — independent channel-derived KeyCome)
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


def generate_key_mr(signal, etrcp_bits, scenario='mita', public_payload_path=None, alice_overhead_path=None, ro_digest_blob=b''):
    """
    MR-ETRCP-SC Bob main function.

    Args:
        signal              : H-CAP processed signal array (N samples)
        etrcp_bits          : output bits from ETRCP_LE Bob decapsulation (list of int 0/1)
        scenario            : 'mita' or 'aulia'
        public_payload_path : path to alice_public_payload.csv (for entropy guard fallback)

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

    # Compute shared entropy fallback from public payload (identical on Alice & Bob)
    pub_hash = hash_public_payload(public_payload_path) if public_payload_path else None

    # STEP 0: Noise Perturbation (identical to Alice)
    _t0 = _pc()
    perturbed = perturb_signal(sig)
    _stage_ms['noise_perturbation'] = (_pc() - _t0) * 1000.0

    # STEP 1-4: Per-scale feature extraction + independent channel-derived KeyCome
    all_ro = {}
    all_derived_pins = []   # list of pin bits derived independently per scale
    _ms_mr_feat = 0.0
    _ms_hkdf_pin = 0.0

    # RSSI position fingerprint — kept for debug/forward secrecy ONLY (not used as HKDF salt)
    # Using raw RSSI fp as HKDF salt breaks key agreement (Alice & Bob have different RSSI).
    # Shared fingerprint derived from ETRCP bytes — identical on both sides.
    rssi_fp_bytes = compute_rssi_fingerprint(sig)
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

    # Read Alice's overhead BEFORE feature extraction: besides the session_seed it
    # now carries the adaptive scale schedule, and Pass 1 has to extract at
    # exactly those scales or the HKDF domain separators diverge and key
    # agreement fails.
    # FAIL-STOP: alice_mr_overhead.bin MUST be present before HKDF executes.
    # Abort if unavailable — do NOT fall back to empty sid (would break key agreement).
    if alice_overhead_path is None:
        raise RuntimeError(
            "ABORT: alice_overhead_path is required for HKDF (fail-stop). "
            "alice_mr_overhead.bin must be received from Alice before MR-ETRCP-SC runs."
        )
    try:
        with open(alice_overhead_path, 'rb') as _f:
            _oh = _f.read()
        if len(_oh) < 8:
            raise RuntimeError(
                f"ABORT: alice_mr_overhead.bin too short ({len(_oh)} bytes, expected >=8)."
            )
        sid_hex = _oh[:8].hex().encode()
    except OSError as _e:
        raise RuntimeError(
            f"ABORT: Cannot read alice_mr_overhead.bin at {alice_overhead_path}: {_e}"
        ) from _e

    if len(_oh) >= 17:
        scales = mask_to_scales(_oh[16])
        if len(scales) != len(profile['SCALES']):
            raise RuntimeError(
                f"ABORT: announced schedule {scales} has {len(scales)} scales, "
                f"profile expects {len(profile['SCALES'])}. Refusing to guess."
            )
    else:
        # 16-byte overhead: pre-adaptive Alice. Keep the fixed profile schedule.
        scales = list(profile['SCALES'])

    # Pass 1: extract MR features at the announced scales → build all_ro
    for scale in scales:
        _t0 = _pc()
        amp_feats, tv_feats = extract_mr_features(perturbed, scale)
        ro = derive_ro(amp_feats, tv_feats, profile)
        _ms_mr_feat += (_pc() - _t0) * 1000.0
        if ro is None:
            ro = tuple(range(profile['MIN_BINS_PER_RO']))
        all_ro[scale] = ro

    dump_ro_symbols(all_ro, 'bob')

    # Pass 2: HKDF derivation with session_seed embedded as domain separator in info string
    for scale in scales:
        _t0 = _pc()
        pin_bits = bob_keycomes_one_scale(scale, profile['PIN_LENGTH'], etrcp_bits,
                                          channel_fp=shared_fp_bytes, public_payload_hash=pub_hash,
                                          sid=sid_hex)
        _ms_hkdf_pin += (_pc() - _t0) * 1000.0
        all_derived_pins.extend(pin_bits)

    _stage_ms['mr_feature_extraction'] = _ms_mr_feat
    _stage_ms['hkdf_pin_derivation'] = _ms_hkdf_pin

    # STEP 5: Concatenate then apply SHAKE-256 XOF whitening
    # SHAKE-256 is an extendable output function (XOF) — produces cryptographically
    # uniform bits from any input regardless of input bias. More robust than
    # HMAC-CTR which can produce biased output when input bits serve as HMAC key.
    # Both Alice and Bob apply identical whitening, so key agreement is preserved.
    _t0 = _pc()
    raw_combined = list(etrcp_bits) + all_derived_pins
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

    # STEP 7: Build 128-bit session overhead
    ro_concat = ''.join(str(all_ro[s]) for s in scales)
    ch_hash = hashlib.sha256(ro_concat.encode()).digest()
    session_seed = int.from_bytes(ch_hash[:8], 'big')
    nonce = os.urandom(4)
    timestamp = int(time.time()) & 0xFFFFFFFF
    overhead_bytes = (
        session_seed.to_bytes(8, 'big') +
        nonce +
        timestamp.to_bytes(4, 'big')
    )

    _stage_ms['mr_total'] = (_pc() - _t_total) * 1000.0

    debug = {
        'n_samples': N,
        'scenario': scenario,
        'scales_used': scales,
        'ro_lengths': {s: len(all_ro[s]) for s in scales},
        'etrcp_bits_count': len(etrcp_bits),
        'mr_bits_count': len(all_derived_pins),
        'combined_prepa_count': len(combined_prepa),
        'overhead_bits': len(overhead_bytes) * 8,
        'session_seed_int': session_seed,
        'stage_ms': _stage_ms,
    }

    return combined_prepa, key_final_hex, overhead_bytes, debug


def verify_alignment(my_session_seed_int, alice_session_seed_int):
    """Lightweight mismatch detection. Returns True if orderings match."""
    a = my_session_seed_int.to_bytes(8, 'big')
    b = alice_session_seed_int.to_bytes(8, 'big')
    return hmac_lib.compare_digest(a, b)


# ============================================================================
# STANDALONE: called from run_pipeline_mr.py on Bob side via SSH
# Usage: python3 MR_ETRCP_SC_Bob.py <scenario> <rssi_csv> <decap_results_csv>
#                                    <output_json> [public_payload_csv] [alice_overhead_bin]
# NOTE: No mr_payloads_json argument — Bob derives PIN independently from channel.
# public_payload_csv is optional but required for entropy guard fallback (MITA_S3 etc.)
# alice_overhead_bin: path to alice_mr_overhead.bin (first 8 bytes = Alice's session_seed)
# ============================================================================
if __name__ == "__main__":
    import sys

    if len(sys.argv) < 5:
        print("Usage: MR_ETRCP_SC_Bob.py <scenario> <rssi_csv> <decap_results_csv> "
              "<output_json> [public_payload_csv] [alice_overhead_bin] [scenario_key]")
        sys.exit(1)

    scenario = sys.argv[1]
    rssi_path = sys.argv[2]
    decap_path = sys.argv[3]
    output_path = sys.argv[4]
    public_payload_path = sys.argv[5] if len(sys.argv) > 5 else None
    alice_overhead_path = sys.argv[6] if len(sys.argv) > 6 else None
    scenario_key = sys.argv[7] if len(sys.argv) > 7 else None

    # ── R1.6: verifikasi MAC arah Alice->Bob SEBELUM kunci apa pun diturunkan ──
    # Ditaruh di sini (awal Step 8) dan BUKAN di ETRCP_LE_Bob.py (Step 5) karena
    # alice_mr_overhead.bin — salah satu dari tiga berkas yang ditutup tag ini —
    # baru lahir di Step 7 Alice, yang sendirinya menunggu hasil dekapsulasi Bob
    # (Step 5). Urutan itu tidak bisa dibalik; lihat laporan Agent 1 bagian 3.
    # Konsekuensi jujur: Bob sudah terlanjur mendekapsulasi payload yang belum
    # terautentikasi. Itu DoS (sekelas jamming, sudah di luar cakupan). Yang
    # TETAP terjaga: tidak ada kunci yang bisa disepakati atas transkrip yang
    # dimanipulasi, karena gerbangnya ada di sini, sebelum generate_key_mr.
    k_prev_bytes = load_prev_final_key(scenario_key)
    if k_prev_bytes is None:
        print(f"    [R1.6 BOOTSTRAP] round 1 for {scenario_key}, no prior key, transcript unauthenticated")
    else:
        _out = OUTPUT_DIR
        _tag_path = os.path.join(_out, "alice_transcript_mac.bin")
        try:
            with open(_tag_path, 'rb') as _f:
                _alice_tag = _f.read()
        except OSError:
            _alice_tag = b''
        # Fail-closed: tag hilang diperlakukan sama dengan tag salah. Bob punya
        # k_{i-1}, jadi Alice yang sehat PASTI mengirim tag; tidak adanya tag
        # berarti transkrip disaring lawan atau state kedua sisi sudah desinkron.
        if not verify_transcript_mac(derive_mac_key(k_prev_bytes, 'A2B'), [
            (b'payload',  public_payload_path or os.path.join(_out, "alice_public_payload.csv")),
            (b'hints',    os.path.join(_out, "alice_centering_hints.csv")),
            (b'overhead', alice_overhead_path),
        ], _alice_tag):
            print(f"    [R1.6 MAC FAIL A2B] {scenario_key}: transcript tampered or wrong key, aborting round")
            sys.exit(1)
        print("    [R1.6 MAC OK A2B] alice public transcript authenticated")
        if not check_and_record_nonce(scenario_key, alice_overhead_path):
            print(f"    [R43 REPLAY] {scenario_key}: nonce already used, aborting round")
            sys.exit(1)

    # Load Bob H-CAP signal
    rssi = load_rssi_csv(rssi_path)

    # Load ETRCP bits from Bob decap results
    etrcp_bits = load_etrcp_bits_from_groundtruth(decap_path)
    ro_blob = load_ro_digest_blob(decap_path, bob_side=True)

    t0 = time.time()
    combined_prepa, key_hex, overhead_bytes, debug = generate_key_mr(
        rssi, etrcp_bits, scenario, public_payload_path=public_payload_path,
        alice_overhead_path=alice_overhead_path, ro_digest_blob=ro_blob
    )
    t_compute = time.time() - t0

    result = {
        'key_hex': key_hex,
        'encrypted_prepa_hex': bytes(a ^ b for a, b in zip(bits_to_bytes(combined_prepa), _kdr_keystream(key_hex, len(bits_to_bytes(combined_prepa))))).hex(),
        'combined_prepa_count': debug['combined_prepa_count'],
        'etrcp_bits_count': debug['etrcp_bits_count'],
        'mr_bits_count': debug['mr_bits_count'],
        'overhead_bits': debug['overhead_bits'],
        'session_seed_int': debug['session_seed_int'],
        'ro_lengths': {str(k): v for k, v in debug['ro_lengths'].items()},
        'scales_used': debug['scales_used'],
        'n_samples': debug['n_samples'],
        'scenario': scenario,
        'compute_time': round(t_compute, 4),
        'stage_ms': debug.get('stage_ms', {}),
    }

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w') as f:
        json.dump(result, f, indent=2)

    # ── R1.6: simpan k_i untuk kunci MAC ronde berikutnya ─────────────────────
    # Bob TIDAK punya key_match — itu dihitung Alice dengan membandingkan kedua
    # hex, dan Bob tidak pernah melihat milik Alice. Sinyal lokal yang ada pun
    # tidak bisa dipakai: verify_alignment/sigma_ss memang normal-mismatch
    # (CLAUDE.md "Bug sigma_ss"), jadi bukan orakel sukses. Maka Bob menyimpan
    # tanpa syarat, KECUALI skenario Eve.
    #   Eve dikecualikan karena ronde Eve SELALU menghasilkan kunci yang berbeda
    #   secara desain, sedangkan Alice tidak pernah menulis _k.json untuk Eve
    #   (`if key_match and not is_eve`). Kalau Bob menyimpan, setiap skenario
    #   *_EVE_* dijamin desinkron permanen di ronde berikutnya.
    #   Untuk skenario sah, satu-satunya cara kedua sisi bisa desinkron adalah
    #   ronde dengan key_match False — dan itu sudah kegagalan keras yang
    #   dilaporkan Alice, bukan kondisi diam. Pemulihannya: hapus
    #   session_state/<SKENARIO>_k.json di KEDUA sisi lalu jalankan ulang.
    if scenario_key and '_EVE_' not in scenario_key:
        save_prev_final_key(key_hex, scenario_key)
        print(f"    [R43] k_i stored at chain index {read_alice_chain_idx()+1} "
              f"(session_state/{scenario_key}_kidx.json)")

    print(f"MR_ETRCP_SC_Bob: key={key_hex[:16]}... prepa={debug['combined_prepa_count']} "
          f"bits local_overhead={debug['overhead_bits']} bit (session_seed+nonce+timestamp, "
          f"not the wire transcript total) mr_bits={debug['mr_bits_count']}")
    print(f"OUTPUT:{output_path}")
