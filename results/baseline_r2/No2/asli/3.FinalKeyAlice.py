import pandas as pd
import numpy as np
import hashlib
import socket
import time

BOB_IP = "<BOB_HOST>"
USE_REMATCH = True   # [Section IV-G] Rematch mechanism aktif

def send_data_to_bob(data_bytes, bob_ip, port, max_retries=50, delay=0.1):
    """Kirim data bytes ke Bob via TCP dengan retry."""
    for attempt in range(max_retries):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(5)
                s.connect((bob_ip, port))
                s.sendall(data_bytes)
                return True
        except ConnectionRefusedError:
            if attempt % 10 == 0 and attempt > 0:
                print(f"Bob belum siap di port {port}, retry {attempt+1}...")
            time.sleep(delay)
        except Exception as e:
            print(f"Gagal mengirim ke Bob port {port}: {e}")
            return False
    print(f"Gagal mengirim ke Bob setelah {max_retries} percobaan.")
    return False

def recv_from_bob_as_server(port, buffer=4096, timeout=30):
    """Alice listen sebagai server, terima data dari Bob."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.settimeout(timeout)
            s.bind(('0.0.0.0', port))
            s.listen(1)
            print(f"Menunggu respons dari Bob di port {port}...")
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
        print(f"Timeout menunggu Bob di port {port}")
        return None
    except Exception as e:
        print(f"Gagal menerima dari Bob port {port}: {e}")
        return None

def encode_ro(ro_values):
    """Encoding RO yang unambiguous. HARUS identik di Alice dan Bob."""
    return "-".join(str(int(v)) for v in ro_values)

def load_episodes(csv_path):
    """Load episode CSV (multi-kolom) menjadi numpy array (M x L)."""
    df = pd.read_csv(csv_path)
    idx_cols = sorted([c for c in df.columns if c.startswith('idx_')])
    return df[idx_cols].values  # shape (M, L)

def sorted_indices_matching(E_hat, E_ref):
    """
    Hitung Manhattan distance matrix antara E_hat dan E_ref,
    return (RO, d). Identik dengan implementasi Bob untuk konsistensi numerik.
    Menggunakan float32 per-kolom agar hemat memori.
    """
    M = E_hat.shape[0]
    L = E_hat.shape[1]
    d = np.zeros((M, M), dtype=np.float32)
    for k in range(L):
        col_a = E_hat[:, k].astype(np.float32)
        col_b = E_ref[:, k].astype(np.float32)
        d += np.abs(col_a[:, np.newaxis] - col_b[np.newaxis, :])
    RO = np.argmin(d, axis=1) + 1
    return RO, d


def autonomous_error_correction(RO, d):
    """
    Algorithm 1, Part 2: Autonomous Error Correction [Section IV-F].
    Identik dengan implementasi Bob — HARUS sama agar hasil konsisten.
    """
    RO = RO.copy()
    M = len(RO)
    max_iterations = M * 2

    for iteration in range(max_iterations):
        unique, counts = np.unique(RO, return_counts=True)
        repeated_vals = unique[counts > 1]
        if len(repeated_vals) == 0:
            print(f"  Error correction selesai dalam {iteration + 1} iterasi")
            break
        for val in repeated_vals:
            positions = np.where(RO == val)[0]
            if len(positions) < 2:
                continue
            i, j = int(positions[0]), int(positions[1])
            min_dist_i = np.min(d[i, :])
            min_dist_j = np.min(d[j, :])
            if min_dist_i < min_dist_j:
                RO[i] = np.argmin(d[i, :]) + 1
                d_j_masked = d[j, :].copy()
                d_j_masked[RO[i] - 1] = np.inf
                RO[j] = np.argmin(d_j_masked) + 1
            else:
                RO[j] = np.argmin(d[j, :]) + 1
                d_i_masked = d[i, :].copy()
                d_i_masked[RO[j] - 1] = np.inf
                RO[i] = np.argmin(d_i_masked) + 1
    else:
        n_unique = len(np.unique(RO))
        if n_unique < M:
            print(f"  PERINGATAN: masih ada {M - n_unique} duplikat setelah {max_iterations} iterasi")

    return RO


def rematch_alice(RO_0, E_hat_A, E_A):
    """
    Rematch Mechanism untuk Alice [Section IV-G].
    Menggunakan sorted_indices_matching + autonomous_error_correction
    yang IDENTIK dengan sisi Bob agar RO_1 == RO'_1 saat korelasi tinggi.
    """
    M = len(RO_0)
    M_half = M // 2

    E_hat_A_merged = np.array([
        np.concatenate([E_hat_A[2*i], E_hat_A[2*i+1]])
        for i in range(M_half)
    ])
    E_A_merged = np.array([
        np.concatenate([E_A[2*i], E_A[2*i+1]])
        for i in range(M_half)
    ])

    print(f"  Rematch Alice: {M} episodes -> {M_half} merged episodes (2L={E_hat_A_merged.shape[1]})")

    RO_1, d_1 = sorted_indices_matching(E_hat_A_merged, E_A_merged)

    unique, counts = np.unique(RO_1, return_counts=True)
    if np.any(counts > 1):
        print(f"  Rematch Alice: menjalankan error correction...")
        RO_1 = autonomous_error_correction(RO_1, d_1)

    print(f"  Rematch Alice: RO_1 length={len(RO_1)}")
    return RO_1

def generate_final_key_alice(secret_ro_file, output_key, bob_ip):
    # Load RO (Random Order) yang dibuat Alice sebelumnya
    df_ro = pd.read_csv(secret_ro_file)
    ro_values = df_ro['RO'].values

    # Rematch Mechanism [Section IV-G] (opsional)
    if USE_REMATCH:
        M = len(ro_values)
        if M >= 4:
            print("Menjalankan Rematch Mechanism [Section IV-G]...")
            E_hat_A = load_episodes('output/alice_shuffled_to_bob.csv')
            E_A = load_episodes('output/alice_episodes_EA.csv')
            RO_1 = rematch_alice(ro_values, E_hat_A, E_A)
            key_material = encode_ro(np.concatenate([ro_values, RO_1]))
            print(f"  Final key material length: {len(ro_values)} + {len(RO_1)} = {len(ro_values) + len(RO_1)}")
        else:
            key_material = encode_ro(ro_values)
    else:
        key_material = encode_ro(ro_values)

    # Privacy Amplification: SK = H(RO) [Section IV-F] — menggunakan SHA-3
    SK = hashlib.sha3_256(key_material.encode()).hexdigest()

    with open(output_key, 'w') as f:
        f.write(SK)

    print(f"Kunci Final Alice (SK = H(RO)): {SK}")

    # Verification: kirim H(H(RO)) = H(SK), BUKAN SK itu sendiri [Section IV-F]
    verification_hash = hashlib.sha3_256(SK.encode()).hexdigest()
    print(f"Verification hash H(H(RO)): {verification_hash[:16]}...")

    print(f"\nMengirim H(H(RO)) ke Bob (port 5009)...")
    send_data_to_bob(verification_hash.encode(), bob_ip, 5009, max_retries=600, delay=0.5)

    # Tunggu status dari Bob di port 5010
    status = recv_from_bob_as_server(5010)
    if status == "MATCH":
        print(f"Status dari Bob: MATCH — Kunci Alice dan Bob SAMA!")
    elif status == "RETRY":
        print(f"Status dari Bob: RETRY — Kunci TIDAK SAMA. Perlu jalankan ulang.")
    else:
        print(f"Status dari Bob: {status}")

# --- KONFIGURASI ---
generate_final_key_alice('output/alice_secret_ro.csv', 'output/alice_final_key.txt', BOB_IP)
