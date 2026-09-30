import pandas as pd
import numpy as np
import os
import socket

def receive_file_from_alice(save_path, port=5006):
    """Listen pada TCP port dan simpan data CSV dari Alice."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(('0.0.0.0', port))
            s.listen(1)
            print(f"Menunggu E_hat_A dari Alice di port {port}...")
            conn, addr = s.accept()
            with conn:
                print(f"Menerima data dari Alice ({addr[0]})")
                data = b''
                while True:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    data += chunk
            os.makedirs(os.path.dirname(save_path), exist_ok=True)
            with open(save_path, 'wb') as f:
                f.write(data)
            print(f"E_hat_A diterima dan disimpan ke {save_path}")
            return True
    except Exception as e:
        print(f"Gagal menerima dari Alice: {e}")
        return False

def sorting_segmentation_bob(input_file, output_EB, received_E_hat_A, episode_length):
    """
    Tahap IV-D: Sorting & Segmentation di sisi Bob.
    Bob mengurutkan P^B, mencatat indeks asli -> E^B, segmentasi ke M episode.
    Juga menerima E_hat_A dari Alice untuk digunakan di tahap matching.
    """
    # 1. Terima E_hat_A dari Alice terlebih dahulu (Bob start sebelum Alice)
    if not receive_file_from_alice(received_E_hat_A, port=5006):
        print("Gagal menerima E_hat_A dari Alice.")
        return

    # 2. Baca data perturbed Bob
    if not os.path.exists(input_file):
        print(f"Error: {input_file} tidak ditemukan.")
        return

    df = pd.read_csv(input_file)
    perturbed_values = df['perturbed_rss'].values
    original_indices = df['frame.number'].values
    N = len(perturbed_values)
    # Bebaskan disk: file tidak diperlukan lagi setelah data di-load ke memori
    try:
        os.remove(input_file)
    except OSError:
        pass

    # 3. Sorting: urutkan ascending, catat indeks asli -> E^B [Section IV-D]
    sorted_indices_map = np.argsort(perturbed_values)
    sorted_indices = original_indices[sorted_indices_map]

    # 4. Segmentation: bagi E^B menjadi M episode panjang L
    L = episode_length
    M = N // L
    episodes_idx = [sorted_indices[i*L : (i+1)*L] for i in range(M)]

    # 5. Simpan E^B sebagai CSV multi-kolom (format sama dengan E_hat_A)
    rows = []
    for i in range(M):
        row = {'episode_id': i + 1}
        for k in range(L):
            row[f'idx_{k}'] = int(episodes_idx[i][k])
        rows.append(row)
    df_EB = pd.DataFrame(rows)
    df_EB.to_csv(output_EB, index=False)

    print(f"--- Laporan Bob ---")
    print(f"Total Sampel (N): {N}, Jumlah Episode (M): {M}, Panjang Episode (L): {L}")
    print(f"E^B disimpan di: {output_EB}")

# --- KONFIGURASI ---
INPUT_FILE = 'output/bob_perturbed_rss.csv'
OUTPUT_EB = 'output/bob_episodes_EB.csv'
RECEIVED_E_HAT_A = 'output/alice_E_hat_A_received.csv'
EPISODE_LENGTH = 5

if __name__ == "__main__":
    os.makedirs('output', exist_ok=True)
    sorting_segmentation_bob(INPUT_FILE, OUTPUT_EB, RECEIVED_E_HAT_A, EPISODE_LENGTH)
