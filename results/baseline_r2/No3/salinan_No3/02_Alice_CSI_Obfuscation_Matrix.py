import pandas as pd
import numpy as np
import os
from scipy.signal import medfilt
from scipy.ndimage import uniform_filter1d

# Parameter filter sesuai jurnal (Eq. 7)
MEDIAN_WINDOW = 7
MEAN_WINDOW   = 7

def step_02_alice_obfuscation_matrix(input_csv_path, output_dir):
    """
    Tahap 02 - ALICE: CSI Obfuscation Matrix Construction
    Menggunakan FFT-based matrix equilibration (memanfaatkan properti
    matriks sirkulan) sesuai jurnal KeyCome (IEEE TMC 2024).
    Matriks sirkulan memiliki eigenvector = matriks DFT (sama untuk Alice & Bob).

    Optimasi: menyimpan HANYA baris pertama (S_A_tilde) karena matriks
    sirkulan sepenuhnya ditentukan oleh satu baris/kolom.
    Downstream menggunakan FFT convolution untuk mat-vec product.
    """
    print("--- Memulai Tahap 02: Alice CSI Obfuscation Matrix Construction ---")

    # 1. Baca data S^A dari tahap sebelumnya
    try:
        df = pd.read_csv(input_csv_path)
        S_A = df['adjusted_rssi'].values
        N = len(S_A)
        print(f"Berhasil membaca data S^A dengan panjang {N}.")
    except Exception as e:
        print(f"Error membaca file CSV: {e}")
        return

    # 2. Matrix Equilibration via FFT (Eq. 7)
    print("1/2 Menghitung eigenvalue dan equilibration via FFT...")

    # Kolom pertama matriks sirkulan: c[k] = S_A[(-k) % N]
    first_col = np.concatenate(([S_A[0]], S_A[-1:0:-1]))  # vectorized reversal
    eigenvalues = np.fft.fft(first_col)

    # Singular values = |eigenvalues|
    sv = np.abs(eigenvalues)

    # Filtering singular values (Eq. 7)
    sv_hat = medfilt(sv, kernel_size=MEDIAN_WINDOW)
    sv_tilde = uniform_filter1d(sv_hat, size=MEAN_WINDOW, mode='constant', cval=0.0)

    # Rekonstruksi eigenvalues: pertahankan fase, ganti magnitude
    phase = np.angle(eigenvalues)
    eigenvalues_tilde = sv_tilde * np.exp(1j * phase)

    # Kolom pertama matriks sirkulan ter-equilibrasi via IFFT
    first_col_tilde = np.real(np.fft.ifft(eigenvalues_tilde))

    # Baris pertama (= S_tilde): s_tilde[k] = first_col_tilde[(-k) % N]
    S_A_tilde = np.concatenate(([first_col_tilde[0]], first_col_tilde[-1:0:-1]))

    # 3. Simpan HANYA baris pertama (circulant row) — bukan matriks N×N penuh
    print("2/2 Menyimpan baris pertama matriks sirkulan...")
    output_filepath = os.path.join(output_dir, "02_Alice_Equilibrated_Matrix.csv")
    pd.DataFrame({'first_row': S_A_tilde}).to_csv(output_filepath, index=False)

    print(f"Tahap 02 Selesai. Baris pertama sirkulan (N={N}) disimpan di: {output_filepath}\n")

# ==========================================
# Cara Menjalankan Kode
# ==========================================
if __name__ == "__main__":
    # Input adalah output dari Tahap 01
    INPUT_FILE = "output/01_Alice_Adjusted_RSSI.csv" 
    OUTPUT_FOLDER = "output"
    
    step_02_alice_obfuscation_matrix(INPUT_FILE, OUTPUT_FOLDER)