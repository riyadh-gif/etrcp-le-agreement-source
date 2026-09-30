"""
skg_preprocessing.py -- Shared RSSI Preprocessing for KeyCome SKG Pipeline

CRITICAL: Modul ini HARUS identik di Alice dan Bob.
Kedua pihak menerapkan preprocessing yang SAMA secara independen,
tanpa komunikasi, untuk menjaga model keamanan SKG.
"""
import numpy as np

# ==========================================
# Parameter Preprocessing
# Kedua sisi HARUS menggunakan nilai identik.
# ==========================================
MA_WINDOW = 150  # Moving average window (1 = tanpa smoothing)


def preprocess_rssi(H_raw, window=MA_WINDOW):
    """
    RSSI Preprocessing: Moving Average smoothing.
    Diterapkan SEBELUM distribution adjustment (Eq. 2).

    Parameters
    ----------
    H_raw : np.ndarray
        Nilai RSSI mentah (1-D array integer, misal [-42, -43, ...]).
    window : int
        Ukuran window moving average. Harus >= 1.
        Jika 1, mengembalikan H_raw tanpa perubahan.

    Returns
    -------
    H_smooth : np.ndarray
        Nilai RSSI yang sudah di-smooth (panjang sama dengan H_raw).
    """
    if window <= 1:
        return H_raw.astype(float)

    kernel = np.ones(window) / window
    H_smooth = np.convolve(H_raw.astype(float), kernel, mode='same')
    return H_smooth
