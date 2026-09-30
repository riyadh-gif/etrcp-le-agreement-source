import numpy as np
import pandas as pd
import pywt
import os
import sys

# =============================================================================
# IMPLEMENTASI LOGIKA WAVELET SESUAI JURNAL LIN ET AL. (2020)
# =============================================================================

class Lin2020WaveletShrinkage:
    def __init__(self, wavelet_name='sym4'):
        # [cite_start]Section 4.1: Menggunakan sym4 karena korelasi tertinggi (0.862) [cite: 223]
        self.wavelet_name = wavelet_name

    def _calculate_rigrsure_threshold(self, coefficients):
        """
        Menghitung threshold Rigrsure sesuai Section 3.4 Persamaan (5), (6), (7).
        """
        N_R = len(coefficients)
        if N_R == 0: return 0

        # --- STEP 1: Persamaan (5) ---
        # [cite_start]"Take the absolute value... sort it... square each element" [cite: 205-206]
        abs_coeffs = np.abs(coefficients)
        sorted_abs = np.sort(abs_coeffs)
        omega = sorted_abs ** 2

        # --- STEP 2: Persamaan (7) ---
        # [cite_start]Menghitung kurva risiko (Risk curve) [cite: 211]
        cumsum_omega = np.cumsum(omega)
        k_values = np.arange(N_R)

        term1 = N_R - 2 * (k_values + 1)
        term2 = cumsum_omega
        term3 = (N_R - (k_values + 1)) * omega

        risk_curve = (term1 + term2 + term3) / N_R

        # --- STEP 3: Persamaan (6) & Penentuan Threshold ---
        # [cite_start]Cari titik risiko minimum (k_min) [cite: 212]
        k_min_idx = np.argmin(risk_curve)

        # Estimasi Sigma Noise (Standard practice Donoho & Johnstone [28])
        sigma_n = np.median(abs_coeffs) / 0.6745

        if sigma_n == 0: return 0

        # [cite_start]Threshold calculation: lambda = sigma * sqrt(omega[k_min]) [cite: 212]
        threshold = sigma_n * np.sqrt(omega[k_min_idx])

        return threshold

    def process_signal(self, signal_data):
        # 1. [cite_start]Wavelet Decomposition (Section 3.4) [cite: 171]
        wavelet = pywt.Wavelet(self.wavelet_name)
        max_level = pywt.dwt_max_level(len(signal_data), wavelet.dec_len)

        coeffs = pywt.wavedec(signal_data, self.wavelet_name, level=max_level)

        # 2. Thresholding (Soft)
        # [cite_start]"wavelet coefficients belonging to noise... are removed to retain and enhance" [cite: 172]
        new_coeffs = [coeffs[0]] # Approximation coefficients (cA) tidak di-threshold

        for i in range(1, len(coeffs)):
            detail_coeff = coeffs[i]
            lambda_val = self._calculate_rigrsure_threshold(detail_coeff)

            # Soft Thresholding
            new_detail = pywt.threshold(detail_coeff, lambda_val, mode='soft')
            new_coeffs.append(new_detail)

        # 3. [cite_start]Reconstruction (Inverse Transform) [cite: 173]
        denoised_signal = pywt.waverec(new_coeffs, self.wavelet_name)

        # Potong padding agar panjang sama dengan input
        return denoised_signal[:len(signal_data)]

# =============================================================================
# CLI: python3 wavelet_shrinkage.py <input_csv> <output_csv>
# =============================================================================

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python3 wavelet_shrinkage.py <input_csv> <output_csv>")
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = sys.argv[2]

    if not os.path.exists(input_path):
        print(f"[ERROR] File input tidak ditemukan: {input_path}")
        sys.exit(1)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    df = pd.read_csv(input_path)
    raw_rssi = df['wlan_radio.signal_dbm'].values.astype(float)

    print(f"[WAVELET] Input : {input_path} ({len(raw_rssi)} samples)")
    print(f"[WAVELET] Std Dev Awal: {np.std(raw_rssi):.4f}")

    processor = Lin2020WaveletShrinkage(wavelet_name='sym4')
    clean_rssi = processor.process_signal(raw_rssi)

    print(f"[WAVELET] Std Dev Akhir: {np.std(clean_rssi):.4f}")

    pd.DataFrame(clean_rssi).to_csv(output_path, index=False, header=False)
    print(f"[WAVELET] Output: {output_path}")
