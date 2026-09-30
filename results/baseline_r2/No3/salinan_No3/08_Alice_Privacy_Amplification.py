import pandas as pd
import numpy as np
import os

# ==========================================
# Konfigurasi Path Alice
# ==========================================
DIR_KERJA_ALICE = "output"
ALICE_ORIGINAL_KEY = os.path.join(DIR_KERJA_ALICE, "03_Alice_Secret_Original_Key.csv")

# ==========================================
# Konfigurasi Universal Hash — Toeplitz Matrix
# Sesuai jurnal KeyCome (IEEE TMC 2024) Sec IV-H, Ref [2],[47],[48]
#
# Properti: Pr_{H←H}[H(c1) = H(c2)] ≤ 1/2^m
# untuk semua c1 ≠ c2, menjamin output hash acak untuk semua input.
#
# Seed bersifat publik dan disepakati Alice & Bob sebelumnya
# (independen dari material kunci dan pengukuran kanal).
# ==========================================
HASH_SEED = 42           # Seed bersama Alice & Bob
HASH_OUTPUT_BITS = 256   # Panjang kunci final (m)


def toeplitz_universal_hash(key_bits, seed=HASH_SEED, output_bits=HASH_OUTPUT_BITS):
    """
    Universal Hash Function menggunakan matriks Toeplitz (Sec IV-H).

    H(K) = T · K mod 2

    dimana T adalah matriks Toeplitz berukuran m × n yang ditentukan
    oleh (m + n - 1) bit acak dari seed yang disepakati bersama.

    Args:
        key_bits:    numpy array of {0, 1} dengan panjang n
        seed:        random seed untuk konstruksi matriks Toeplitz
        output_bits: panjang output hash m (default 256)

    Returns:
        numpy array of {0, 1} dengan panjang output_bits
    """
    n = len(key_bits)
    m = output_bits

    # Generate (m + n - 1) bit acak untuk mendefinisikan matriks Toeplitz
    rng = np.random.default_rng(seed)
    t = rng.integers(0, 2, size=(m + n - 1))

    # Konstruksi matriks Toeplitz m × n
    # T[i, j] = t[i - j + (n - 1)]
    row_idx = np.arange(m).reshape(-1, 1)
    col_idx = np.arange(n).reshape(1, -1)
    T = t[row_idx - col_idx + (n - 1)]

    # H(K) = T · K mod 2
    hash_result = T.dot(key_bits.astype(int)) % 2

    return hash_result.astype(int)


def step_08_alice_privacy_amplification():
    """
    Tahap 08 - ALICE: Privacy Amplification (Sec IV-H)
    Menggunakan Universal Hash Function (Toeplitz matrix) pada kunci asli K_A.
    """
    print("--- Memulai Tahap 08: Privacy Amplification (ALICE) ---")

    try:
        df = pd.read_csv(ALICE_ORIGINAL_KEY)
        real_bits = df['Real'].astype(int).values
        imag_bits = df['Imag'].astype(int).values
    except Exception as e:
        print(f"[ERROR] Gagal membaca kunci asli Alice: {e}")
        return

    # Gabungkan bit Real dan Imag
    key_bits = np.concatenate([real_bits, imag_bits])
    n = len(key_bits)
    print(f"1/2 Menggabungkan {n} bit K_A (kunci asli)...")

    print(f"2/2 Memasukkan K_A ke dalam Universal Hash Function "
          f"(Toeplitz {HASH_OUTPUT_BITS}×{n})...")
    hash_bits = toeplitz_universal_hash(key_bits)

    # Konversi bit array → hex string (4 bit per hex digit)
    hex_chars = []
    for i in range(0, len(hash_bits), 4):
        nibble = hash_bits[i:i+4]
        val = int(nibble[0])*8 + int(nibble[1])*4 + int(nibble[2])*2 + int(nibble[3])*1
        hex_chars.append(f"{val:x}")
    final_secret_key = "".join(hex_chars)

    print("\n==================================================")
    print(f"        KUNCI RAHASIA FINAL ALICE ({HASH_OUTPUT_BITS}-bit)       ")
    print("==================================================")
    print(f"Kunci: {final_secret_key}")
    print("==================================================\n")


if __name__ == "__main__":
    step_08_alice_privacy_amplification()
