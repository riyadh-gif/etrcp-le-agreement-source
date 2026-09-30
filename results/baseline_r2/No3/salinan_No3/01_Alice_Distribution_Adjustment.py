import pandas as pd
import numpy as np
import os
from skg_preprocessing import preprocess_rssi, MA_WINDOW

def step_01_alice_distribution_adjustment(input_csv_path, output_dir):
    """
    Tahap 01 - ALICE: Distribution Adjustment
    Membaca data RSSI mentah, melakukan MA smoothing, zero-centering,
    dan mengalikannya dengan matriks acak Gaussian.
    """
    print("--- Memulai Tahap 01: Alice Distribution Adjustment ---")

    # 1. Pastikan direktori output tersedia
    os.makedirs(output_dir, exist_ok=True)

    # 2. Baca file CSV mentah
    try:
        df = pd.read_csv(input_csv_path)
        H_A_raw = df['wlan_radio.signal_dbm'].values
        N = len(H_A_raw)
        print(f"Berhasil membaca {N} baris data RSSI mentah.")
    except Exception as e:
        print(f"Error membaca file CSV: {e}")
        return

    # 3. RSSI Preprocessing: Moving Average Smoothing
    H_A = preprocess_rssi(H_A_raw, window=MA_WINDOW)
    print(f"Preprocessing: MA(window={MA_WINDOW}), N tetap {len(H_A)}.")

    # 4. Zero-centering: Kurangi setiap nilai dengan nilai rata-rata RSSI
    H_A_mean = np.mean(H_A)
    H_A_centered = H_A - H_A_mean
    print(f"Nilai rata-rata RSSI (Mean): {H_A_mean:.2f}")

    # 4. Buat Matriks Acak Gaussian (Pi)
    # PENTING: Seed diset agar Bob nantinya bisa membuat matriks Pi yang persis sama.
    # Dalam skenario nyata, seed ini bisa disepakati lewat probe packet.
    np.random.seed(42) 
    Pi = np.random.normal(0, 1, (N, N))
    
    # 5. Kalikan vektor RSSI yang sudah di-center dengan matriks Pi
    # Rumus: S^A = [h_1 - mean, ..., h_N - mean] * Pi
    S_A = np.dot(H_A_centered, Pi)
    
    # 6. Simpan hasil ke dalam CSV baru di folder output
    output_filename = "01_Alice_Adjusted_RSSI.csv"
    output_filepath = os.path.join(output_dir, output_filename)
    
    df_output = pd.DataFrame({'adjusted_rssi': S_A})
    df_output.to_csv(output_filepath, index=False)
    
    print(f"Tahap 01 Selesai. Hasil disimpan di: {output_filepath}\n")

# ==========================================
# Cara Menjalankan Kode
# ==========================================
if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        INPUT_FILE = sys.argv[1]
    else:
        INPUT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "files", "RSSI_ITS_AULIA", "Alice", "skenario1_aul_its_signal_dbm.csv")
    OUTPUT_FOLDER = "output"

    step_01_alice_distribution_adjustment(INPUT_FILE, OUTPUT_FOLDER)
