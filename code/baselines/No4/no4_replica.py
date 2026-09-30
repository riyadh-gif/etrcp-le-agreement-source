"""
no4_replica.py -- replika luring reimplementasi "Kalman + TRCP + BCH" (No4; paper sumber: Adil dkk.
IEEE Access 2024, "New Dimensions for PLSKG: Excursion Lengths-Based Key Generation" = ref. [7] naskah,
berkas No4/4.pdf == referensi/pdf_jurnal/Journal Pembanding 4.pdf, md5 7b229c79...)
=====================================================================================================

Skrip No4 dieksekusi di tingkat modul (membuka soket saat diimpor), jadi fungsi-fungsinya DISALIN
verbatim di sini, dengan rujukan baris (versi terkini No4, 27 Agu 2026; beda dengan .bak_pre_t2 hanya
instrumentasi hitung-byte _tlog, algoritma tidak berubah):
  kalman_filter              01.kalmanFilter.py:6-17         (Q=R=0.01)          [PILIHAN KAMI: tidak ada di [7]]
  run_trcp, map_Q1/Q2        02.TRCP_Quantization_alice.py:19-108  (k=0.3, L_min=2, l_max=8, mu+-k*sigma)
  pencocokan indeks          03.Raw_Key_Extraction_alice.py:13-40  (tolerance = 8)   [PILIHAN KAMI]
  bch_encode_block/all       04.BCH_Alice.py:27-58   BCH(31,6,7), g = 11001011011110101000100111  [PILIHAN KAMI: tidak ada di [7]]
Sisi Bob (01.kalman_bob.py, 02.TRCP_kUANTISASI_bob.py, 03.Raw_Key_Extraction_bob.py, 04.BCH_Bob.py)
HANYA ada di mesin Bob dan tidak dibaca. Direkonstruksi:
  - Bob menjalankan kalman_filter dan run_trcp yang sama pada jejaknya;
  - Bob mengembalikan indeks tengah ALICE yang punya ekskursi Bob dalam +-tolerance
    (dibuktikan dari No4/output/02_alice_matched_indices.json run hidup terakhir: isinya indeks Alice);
  - Bob mengekstrak bitnya dengan logika 03 yang sama (cermin 03_alice) terhadap daftar itu.
  - Dekode BCH Bob: karena kode sistematik dan paritas Alice dikirim utuh, Bob memilih blok data 6-bit
    yang paritasnya sama dengan paritas Alice (pencarian 64 kandidat, lalu jarak minimum). Keluaran
    setara dengan dekoder BCH ber-radius 7 bila hanya bit data yang salah (R32 Sec. 3: paritas injektif).
Kecocokan dengan run hidup diuji oleh gerbang (no4_diagnostic.py).
"""
import numpy as np
import pandas as pd

import os, sys; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import baselines_paths as BP
INPUT_DIR = BP.HCAP_FILTERED   # frozen: PTM/No4/files/hcap_filtered

SESSIONS = ["AULIA_S1", "AULIA_S2", "AULIA_S3", "MITA_S1", "MITA_S2", "MITA_S3",
            "MITA_S4", "IN_LAB1", "IN_KORIDOR", "IN_NLOS1", "IN_NLOS2"]
LEVELS = [-16, -30, -40, -50, -60, -75]

# ---- 01.kalmanFilter.py:6-17 (verbatim) ----
def kalman_filter(data, Q=0.01, R=0.01):
    n_iter = len(data)
    xhat = np.zeros(n_iter)
    P = np.zeros(n_iter)
    xhat[0] = data[0]
    P[0] = 1.0
    for k in range(1, n_iter):
        Pminus = P[k-1] + Q
        K = Pminus / (Pminus + R)
        xhat[k] = xhat[k-1] + K * (data[k] - xhat[k-1])
        P[k] = (1 - K) * Pminus
    return xhat


# ---- 02.TRCP_Quantization_alice.py:19-108 (verbatim, kecuali DataFrame -> list of dict) ----
k_factor = 0.3
L_min = 2
l_max = 8
map_Q1 = {1: '1010', 2: '1100', 3: '1001', 4: '0100', 5: '0010', 6: '0001', 7: '1000', 8: '0000'}
map_Q2 = {key: ''.join('1' if bit == '0' else '0' for bit in val) for key, val in map_Q1.items()}


def run_trcp(rssi_array):
    mu = np.mean(rssi_array)
    sigma = np.std(rssi_array)
    q_plus = mu + (k_factor * sigma)
    q_minus = mu - (k_factor * sigma)
    excursions = []
    current_region = None
    start_idx = 0
    length = 0
    for i, val in enumerate(rssi_array):
        if val <= q_minus:
            region = 'Q1'
        elif val >= q_plus:
            region = 'Q2'
        else:
            region = 'Guard'
        if region == current_region and region != 'Guard':
            length += 1
        else:
            if current_region in ['Q1', 'Q2'] and length >= L_min:
                excursions.append({'start': start_idx, 'end': i - 1, 'length': length,
                                   'region': current_region})
            current_region = region
            start_idx = i
            length = 1 if region != 'Guard' else 0
    if current_region in ['Q1', 'Q2'] and length >= L_min:
        excursions.append({'start': start_idx, 'end': len(rssi_array)-1, 'length': length,
                           'region': current_region})
    results = []
    valid_indices = []
    for exc in excursions:
        if exc['length'] > l_max:
            continue
        mid_idx = exc['start'] + (exc['length'] // 2)
        valid_indices.append(mid_idx)
        r1_bit = '0' if exc['region'] == 'Q1' else '1'
        r2_bits = map_Q1[exc['length']] if exc['region'] == 'Q1' else map_Q2[exc['length']]
        results.append({'mid_index': mid_idx, 'region': exc['region'], 'length_l': exc['length'],
                        'round1_bit': r1_bit, 'round2_bits': r2_bits,
                        'concatenated_bits': r1_bit + r2_bits})
    return results, valid_indices


# ---- 03.Raw_Key_Extraction_alice.py:13-40 (logika verbatim) ----
tolerance = 8


def extract_key(rows, matched_indices):
    valid_rows, used = [], set()
    for b_idx in matched_indices:
        for index, row in enumerate(rows):
            if index in used:
                continue
            if abs(row['mid_index'] - b_idx) <= tolerance:
                valid_rows.append(row)
                used.add(index)
                break
    return "".join(r['concatenated_bits'] for r in valid_rows)


# ---- rekonstruksi 02.TRCP_kUANTISASI_bob.py ----
# Percobaan rekonstruksi #1 (tiap indeks Alice dicocokkan ke ekskursi Bob mana pun dalam +-8, tanpa
# himpunan terpakai) GAGAL gerbang (509 vs 578 indeks pada IN_NLOS2_hcap). Percobaan #2 di bawah:
# greedy satu-ke-satu, logika yang sama dengan 03_alice (baris Bob pertama yang belum terpakai).
def bob_match(bob_rows, alice_indices):
    used, matched = set(), []
    for a in alice_indices:
        for j, r in enumerate(bob_rows):
            if j in used:
                continue
            if abs(r['mid_index'] - a) <= tolerance:
                used.add(j)
                matched.append(a)
                break
    return matched


# ---- 04.BCH_Alice.py:27-58 (verbatim) ----
m, n, k, t = 5, 31, 6, 7
g_str = "11001011011110101000100111"
g_int = int(g_str, 2)


def bch_encode_block(data_int):
    shifted = data_int << (n - k)
    rem = shifted
    for i in range(k - 1, -1, -1):
        if rem & (1 << (i + n - k)):
            rem ^= g_int << i
    return rem


def bch_encode_all(padded_key):
    num_blocks = len(padded_key) // k
    parts = []
    for i in range(num_blocks):
        parts.append(format(bch_encode_block(int(padded_key[k * i:k * (i + 1)], 2)), '025b'))
    return ''.join(parts), num_blocks


def pad6(key):
    return key + '0' * ((k - len(key) % k) % k)


_PAR2DATA = {format(bch_encode_block(d), '025b'): format(d, '06b') for d in range(64)}


def bch_decode_with_parity(own_key, parity_payload, target_len):
    """Rekonstruksi 04.BCH_Bob.py. Paritas Alice diterima utuh; blok data ditentukan olehnya.
    target_len publik: 5 bit x jumlah indeks cocok yang diumumkan."""
    own = pad6(own_key)
    out = []
    for i in range(len(parity_payload) // 25):
        par = parity_payload[25 * i:25 * (i + 1)]
        out.append(_PAR2DATA.get(par, own[6 * i:6 * (i + 1)]))
    return "".join(out)[:target_len]


# ---- alur satu sesi ----
def load(session, cond="full"):
    a = pd.read_csv(f"{INPUT_DIR}/{session}_{cond}_alice.csv")["wlan_radio.signal_dbm"].values
    b = pd.read_csv(f"{INPUT_DIR}/{session}_{cond}_bob.csv")["wlan_radio.signal_dbm"].values
    return a, b


def csv_roundtrip(x):
    """01 menulis filtered_rssi ke CSV, 02 membacanya lagi."""
    return pd.read_csv(pd.io.common.StringIO(pd.DataFrame({'f': x}).to_csv(index=False)))['f'].values


def session(a_raw, b_raw, use_kalman=True, use_index_exchange=True):
    fa = csv_roundtrip(kalman_filter(a_raw)) if use_kalman else np.asarray(a_raw, float)
    fb = csv_roundtrip(kalman_filter(b_raw)) if use_kalman else np.asarray(b_raw, float)
    ra, ia = run_trcp(fa)
    rb, _ = run_trcp(fb)
    if use_index_exchange:
        matched = bob_match(rb, ia)
    else:
        # ablasi pertukaran indeks: kedua node memakai urutan ekskursinya sendiri (tanpa penyelarasan)
        matched = None
    if matched is None:
        ka = "".join(r['concatenated_bits'] for r in ra)
        kb = "".join(r['concatenated_bits'] for r in rb)
    else:
        ka = extract_key(ra, matched)
        kb = extract_key(rb, matched)
    return dict(fa=fa, fb=fb, ra=ra, rb=rb, ia=ia, matched=matched, ka=ka, kb=kb)


def kdr_live(ka, kb):
    """Definisi KDR driver hidup (run_skg.py STEP 4): panjang maks, selisih panjang dihitung salah."""
    if not ka or not kb:
        return float('nan')
    nn = max(len(ka), len(kb))
    errs = sum(1 for x, y in zip(ka, kb) if x != y) + abs(len(ka) - len(kb))
    return errs / nn * 100


def role_key(trace, matched_public, use_kalman=True, use_index_exchange=True):
    """Langkah ekstraksi Bob untuk pihak mana pun: kalman, TRCP pada jejaknya sendiri, lalu ekstraksi
    terhadap daftar indeks cocok yang PUBLIK (dikirim Bob ke Alice, jadi terdengar)."""
    f = csv_roundtrip(kalman_filter(np.asarray(trace, float))) if use_kalman else np.asarray(trace, float)
    r, _ = run_trcp(f)
    if not use_index_exchange:
        return "".join(x['concatenated_bits'] for x in r)
    return extract_key(r, matched_public)
