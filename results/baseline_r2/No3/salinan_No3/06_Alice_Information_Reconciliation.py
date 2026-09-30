import pandas as pd
import numpy as np
import galois
import math
import json
import os

# ==========================================
# Konfigurasi Path Alice
# ==========================================
DIR_KERJA_ALICE = "output"

def step_06_alice_information_reconciliation():
    """
    Tahap 06 - ALICE: Information Reconciliation (Sec IV-G)
    Dipanggil oleh Bob via SSH.
    1. Baca indeks error-prone dari Bob (hanya dalam region informasi)
    2. Ambil sub-matriks P̃_A' dari indeks tersebut
    3. Re-encapsulate: b_A' = P̃_A' · x̃_A'
    4. Simpan b_A' dan sub-indices untuk Bob
    """
    print("--- Memulai Tahap 06: Alice Information Reconciliation ---")

    # ---------------------------------------------------------
    # 1. Baca indeks error-prone, encoded key, matriks, dan BCH params
    # ---------------------------------------------------------
    print("1/3 Membaca data yang dibutuhkan...")
    try:
        with open(os.path.join(DIR_KERJA_ALICE, "06_error_prone_indices.json")) as f:
            error_prone_indices = json.load(f)
        Phi = len(error_prone_indices)
        print(f"    Menerima {Phi} indeks error-prone dari Bob.")

        df_encoded = pd.read_csv(os.path.join(DIR_KERJA_ALICE, "03_Alice_Secret_Encoded_Key.csv"))
        x_A_real = df_encoded['Real'].values.astype(int)
        x_A_imag = df_encoded['Imag'].values.astype(int)
        N = len(x_A_real)

        P_A_row = pd.read_csv(
            os.path.join(DIR_KERJA_ALICE, "02_Alice_Equilibrated_Matrix.csv")
        )
        first_row_A = P_A_row['first_row'].values

        df_bch = pd.read_csv(os.path.join(DIR_KERJA_ALICE, "03_BCH_Params.csv"))
        bch_dict = dict(zip(df_bch['param'], df_bch['value'].astype(int)))
        BCH_N, BCH_K = bch_dict['BCH_N'], bch_dict['BCH_K']
        total_encoded_bits = bch_dict['total_encoded_bits']
    except Exception as e:
        print(f"    [ERROR] {e}")
        return

    # Filter: hanya indeks dalam region informasi (< total_encoded_bits)
    error_prone_indices = [idx for idx in error_prone_indices if idx < total_encoded_bits]
    Phi = len(error_prone_indices)
    print(f"    Setelah filter ke region informasi: {Phi} indeks (dari {total_encoded_bits} bit info)")

    if Phi == 0:
        print("    [OK] Tidak ada indeks error-prone dalam region informasi.")
        # Simpan file kosong agar Bob tahu
        pd.DataFrame({'Real': [], 'Imag': []}).to_csv(
            os.path.join(DIR_KERJA_ALICE, "06_Alice_Sub_Encapsulation.csv"), index=False)
        with open(os.path.join(DIR_KERJA_ALICE, "06_Alice_Sub_Indices.json"), 'w') as f:
            json.dump([], f)
        print(f"[SUKSES] Tahap 06 Alice Selesai (tidak ada koreksi diperlukan).\n")
        return

    # ---------------------------------------------------------
    # 2. Bangun sub-matriks dan re-encapsulate
    # ---------------------------------------------------------
    print("2/3 Membangun sub-matriks P̃_A' dan sub-encapsulation...")

    # Indeks error-prone ada dalam range [0, total_encoded_bits)
    # Karena total_encoded_bits=567 < N=1164, semua ada di bagian Real (idx < N)
    # Mapping ke baris matriks: idx langsung (semua < N)
    matrix_indices = sorted(set(
        idx if idx < N else idx - N for idx in error_prone_indices
    ))
    Phi_matrix = len(matrix_indices)

    # Sub-matriks P̃_A' (Phi_matrix × Phi_matrix)
    # Rekonstruksi dari baris pertama sirkulan: P[i,j] = first_row[(i-j) % N]
    idx_arr = np.array(matrix_indices)
    diff_matrix = (idx_arr[:, None] - idx_arr[None, :]) % N
    P_A_sub = first_row_A[diff_matrix]

    # Ambil bit encoded key yang sesuai
    x_sub_real = x_A_real[matrix_indices]
    x_sub_imag = x_A_imag[matrix_indices]
    x_sub = x_sub_real + 1j * x_sub_imag

    # Re-encapsulate: b_A' = P̃_A' · x̃_A'
    b_A_sub = np.dot(P_A_sub, x_sub)

    # Simpan b_A' dan sub-indices
    df_sub = pd.DataFrame({'Real': np.real(b_A_sub), 'Imag': np.imag(b_A_sub)})
    df_sub.to_csv(os.path.join(DIR_KERJA_ALICE, "06_Alice_Sub_Encapsulation.csv"), index=False)

    with open(os.path.join(DIR_KERJA_ALICE, "06_Alice_Sub_Indices.json"), 'w') as f:
        json.dump(matrix_indices, f)

    print(f"    [OK] Sub-matriks {Phi_matrix}x{Phi_matrix}, b_A' dihitung dan disimpan.")

    # ---------------------------------------------------------
    # 3. Selesai
    # ---------------------------------------------------------
    print(f"[SUKSES] Tahap 06 Alice Selesai. b_A' siap diambil Bob.\n")

if __name__ == "__main__":
    step_06_alice_information_reconciliation()
