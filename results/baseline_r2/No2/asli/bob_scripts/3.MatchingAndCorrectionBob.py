import pandas as pd
import numpy as np
import hashlib
import socket
import os
import time

ALICE_IP = "<ALICE_HOST>"
USE_REMATCH = True   # [Section IV-G] Rematch mechanism aktif

def receive_from_alice(port, buffer=4096, timeout=300):
    """Bob listen, terima data dari Alice. Timeout default 5 menit."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.settimeout(timeout)
            s.bind(('0.0.0.0', port))
            s.listen(1)
            print(f"Menunggu data dari Alice di port {port}...")
            conn, addr = s.accept()
            with conn:
                conn.settimeout(timeout)
                data = b''
                while True:
                    chunk = conn.recv(buffer)
                    if not chunk:
                        break
                    data += chunk
                return data.decode()
    except socket.timeout:
        print(f"Timeout menunggu Alice di port {port}")
        return None
    except Exception as e:
        print(f"Gagal menerima di port {port}: {e}")
        return None

def send_to_alice(data_bytes, alice_ip, port, max_retries=50, delay=0.1):
    """Bob connect ke Alice dengan retry, kirim data."""
    for attempt in range(max_retries):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(5)
                s.connect((alice_ip, port))
                s.sendall(data_bytes)
                return True
        except ConnectionRefusedError:
            if attempt % 10 == 0 and attempt > 0:
                print(f"Alice belum siap di port {port}, retry {attempt+1}...")
            time.sleep(delay)
        except Exception as e:
            print(f"Gagal mengirim ke Alice port {port}: {e}")
            return False
    print(f"Gagal mengirim ke Alice setelah {max_retries} percobaan.")
    return False

def encode_ro(ro_values):
    """Encoding RO yang unambiguous. HARUS identik di Alice dan Bob."""
    return "-".join(str(int(v)) for v in ro_values)

def load_episodes(csv_path):
    """Load episode CSV (multi-kolom) menjadi numpy array (M x L)."""
    df = pd.read_csv(csv_path)
    idx_cols = sorted([c for c in df.columns if c.startswith('idx_')])
    return df[idx_cols].values  # shape (M, L)

def sorted_indices_matching(E_hat_A, E_B):
    """
    Algorithm 1, Part 1: Sorted Indices Matching [Section IV-E]

    Hitung Manhattan distance matrix antara episode E_hat_A dan E_B,
    lalu untuk setiap episode di E_hat_A cari episode E_B yang paling dekat.

    Parameters:
        E_hat_A: np.ndarray (M, L) — episode Alice yang sudah di-shuffle
        E_B:     np.ndarray (M, L) — episode Bob

    Returns:
        RO_prime: np.ndarray (M,) — random order yang diinferensi (1-indexed)
        d:        np.ndarray (M, M) — Manhattan distance matrix
    """
    M = E_hat_A.shape[0]
    L = E_hat_A.shape[1]

    # Hitung M x M Manhattan distance matrix tanpa membuat intermediate (M, M, L).
    # Untuk M besar (mis. M=4486 skyglow skenario 3), broadcast (M,M,L) float64
    # membutuhkan ~800 MB dan menyebabkan OOM.
    # Solusi: akumulasi per-dimensi L, pakai float32 → puncak memori ~2×(M×M×4) ≈ 160 MB.
    d = np.zeros((M, M), dtype=np.float32)
    for k in range(L):
        col_a = E_hat_A[:, k].astype(np.float32)  # (M,)
        col_b = E_B[:, k].astype(np.float32)      # (M,)
        d += np.abs(col_a[:, np.newaxis] - col_b[np.newaxis, :])

    # RO'[i] = argmin_j(d[i][j]) + 1 (1-indexed)
    RO_prime = np.argmin(d, axis=1) + 1

    return RO_prime, d

def autonomous_error_correction(RO_prime, d):
    """
    Algorithm 1, Part 2: Autonomous Error Correction [Section IV-F]

    Persis mengikuti pseudocode paper Du et al. (lines 12-23):
    While there are repeated elements in RO':
      For each pair of repeated elements at indices i, j:
        If min(d[i,:]) < min(d[j,:]):
          RO'[i] = argmin(d[i,:]) + 1
          RO'[j] = argmin(d[j,:] excluding RO'[i]) + 1
        Else:
          RO'[j] = argmin(d[j,:]) + 1
          RO'[i] = argmin(d[i,:] excluding RO'[j]) + 1

    Parameters:
        RO_prime: np.ndarray (M,) — RO' awal (1-indexed)
        d:        np.ndarray (M, M) — distance matrix

    Returns:
        RO_prime: np.ndarray (M,) — RO' yang sudah dikoreksi (1-indexed, permutasi)
    """
    RO_prime = RO_prime.copy()
    M = len(RO_prime)
    max_iterations = M * 2  # safety limit

    for iteration in range(max_iterations):
        # Cari elemen yang duplikat
        unique, counts = np.unique(RO_prime, return_counts=True)
        repeated_vals = unique[counts > 1]

        if len(repeated_vals) == 0:
            print(f"  Error correction selesai dalam {iteration + 1} iterasi")
            break

        for val in repeated_vals:
            positions = np.where(RO_prime == val)[0]
            if len(positions) < 2:
                continue

            # Ambil pair (i, j) — dua posisi pertama dengan nilai sama
            i, j = int(positions[0]), int(positions[1])

            # min(d^T(i)) dan min(d^T(j)) — jarak minimum untuk posisi i dan j
            min_dist_i = np.min(d[i, :])
            min_dist_j = np.min(d[j, :])

            if min_dist_i < min_dist_j:
                # i punya jarak lebih kecil — i tetap, j di-reassign
                RO_prime[i] = np.argmin(d[i, :]) + 1
                # j dapat match terbaik KECUALI episode yang sudah diambil i
                d_j_masked = d[j, :].copy()
                d_j_masked[RO_prime[i] - 1] = np.inf
                RO_prime[j] = np.argmin(d_j_masked) + 1
            else:
                # j punya jarak lebih kecil — j tetap, i di-reassign
                RO_prime[j] = np.argmin(d[j, :]) + 1
                # i dapat match terbaik KECUALI episode yang sudah diambil j
                d_i_masked = d[i, :].copy()
                d_i_masked[RO_prime[j] - 1] = np.inf
                RO_prime[i] = np.argmin(d_i_masked) + 1
    else:
        n_unique = len(np.unique(RO_prime))
        if n_unique < M:
            print(f"  PERINGATAN: masih ada {M - n_unique} duplikat setelah {max_iterations} iterasi")

    return RO_prime

def rematch_bob(E_hat_A, E_B):
    """
    Rematch Mechanism [Section IV-G]:
    Merge adjacent episodes untuk matching kedua, menghasilkan RO'_1.
    Meningkatkan key generation rate ~45%.

    Returns:
        RO_prime_1: np.ndarray (M//2,) — random order dari rematch (1-indexed)
    """
    M = E_hat_A.shape[0]
    M_half = M // 2

    # Merge adjacent episodes: Ehat_A_1[i] = Ehat_A[2i] || Ehat_A[2i+1]
    E_hat_A_merged = np.array([
        np.concatenate([E_hat_A[2*i], E_hat_A[2*i+1]])
        for i in range(M_half)
    ])
    E_B_merged = np.array([
        np.concatenate([E_B[2*i], E_B[2*i+1]])
        for i in range(M_half)
    ])

    print(f"  Rematch: {M} episodes -> {M_half} merged episodes (2L={E_hat_A_merged.shape[1]})")

    # Match merged episodes
    RO_prime_1, d_1 = sorted_indices_matching(E_hat_A_merged, E_B_merged)

    # Error correction pada merged matching
    unique, counts = np.unique(RO_prime_1, return_counts=True)
    if np.any(counts > 1):
        print(f"  Rematch: menjalankan error correction...")
        RO_prime_1 = autonomous_error_correction(RO_prime_1, d_1)

    return RO_prime_1

def matching_and_key_gen_bob(eb_file, ehat_file, output_key, alice_ip):
    """
    Tahap utama Bob: Matching, Error Correction, Key Generation, Verification.
    Mengimplementasikan Algorithm 1 dari Du et al., IEEE TMC 2025.
    """
    # 1. Load episode sequences
    E_hat_A = load_episodes(ehat_file)
    E_B = load_episodes(eb_file)
    M = E_hat_A.shape[0]
    L = E_hat_A.shape[1]
    print(f"Loaded E_hat_A: {E_hat_A.shape}, E_B: {E_B.shape}")

    # 2. Algorithm 1 Part 1: Sorted Indices Matching
    print("Menjalankan Sorted Indices Matching (Algorithm 1, Part 1)...")
    RO_prime, d = sorted_indices_matching(E_hat_A, E_B)

    # Hitung duplikat awal
    unique, counts = np.unique(RO_prime, return_counts=True)
    n_dups = np.sum(counts > 1)
    print(f"RO' awal: {n_dups} episode duplikat dari {M} total")

    # Simpan RO' awal (sebelum error correction) untuk analisis BMR
    pd.DataFrame({'RO_prime_awal': RO_prime}).to_csv('output/bob_ro_prime_awal.csv', index=False)

    # 3. Algorithm 1 Part 2: Autonomous Error Correction
    if n_dups > 0:
        print("Menjalankan Autonomous Error Correction (Algorithm 1, Part 2)...")
        RO_prime = autonomous_error_correction(RO_prime, d)

    # Verifikasi tidak ada duplikat tersisa
    n_unique = len(np.unique(RO_prime))
    if n_unique < M:
        print(f"PERINGATAN: masih ada {M - n_unique} duplikat setelah koreksi")
    else:
        print(f"RO' final: {M} elemen unik, tidak ada duplikat")

    # Simpan RO' final (setelah error correction)
    pd.DataFrame({'RO_prime_final': RO_prime}).to_csv('output/bob_ro_prime_final.csv', index=False)

    # 4. Rematch Mechanism [Section IV-G] (opsional)
    if USE_REMATCH and M >= 4:
        print("\nMenjalankan Rematch Mechanism [Section IV-G]...")
        RO_prime_1 = rematch_bob(E_hat_A, E_B)
        # Final key material: RO' = RO'_0 || RO'_1
        key_material = encode_ro(np.concatenate([RO_prime, RO_prime_1]))
        print(f"  Rematch RO'_1 (length {len(RO_prime_1)}): done")
        print(f"  Final key material length: {len(RO_prime)} + {len(RO_prime_1)} = {len(RO_prime) + len(RO_prime_1)}")
    else:
        key_material = encode_ro(RO_prime)

    # 5. Privacy Amplification: SK' = H(RO') [Section IV-F] — menggunakan SHA-3
    SK_prime = hashlib.sha3_256(key_material.encode()).hexdigest()

    with open(output_key, 'w') as f:
        f.write(SK_prime)
    print(f"Kunci Final Bob (SK' = H(RO')): {SK_prime}")

    # 6. Terima H(H(RO)) dari Alice di port 5009
    received_verification = receive_from_alice(5009)
    if received_verification is None:
        print("Gagal menerima verification hash dari Alice.")
        return

    print(f"H(H(RO)) dari Alice: {received_verification[:16]}...")

    # 7. Hitung H(SK') = H(H(RO')) dan bandingkan
    verification_bob = hashlib.sha3_256(SK_prime.encode()).hexdigest()
    print(f"H(H(RO')) Bob:       {verification_bob[:16]}...")

    if verification_bob == received_verification:
        status = "MATCH"
        print("MATCH — Kunci Alice dan Bob SAMA!")
    else:
        status = "RETRY"
        print("RETRY — Kunci TIDAK SAMA.")

    # 8. Kirim status ke Alice di port 5010
    send_to_alice(status.encode(), alice_ip, 5010)

# --- KONFIGURASI ---
EB_FILE = 'output/bob_episodes_EB.csv'
EHAT_FILE = 'output/alice_E_hat_A_received.csv'
OUTPUT_KEY = 'output/bob_final_key.txt'

if __name__ == "__main__":
    os.makedirs('output', exist_ok=True)
    matching_and_key_gen_bob(EB_FILE, EHAT_FILE, OUTPUT_KEY, ALICE_IP)
