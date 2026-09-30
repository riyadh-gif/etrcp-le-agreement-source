import pandas as pd
import numpy as np
import os
import socket
import time

def send_file_to_bob(file_path, bob_ip, port=5006, max_retries=50, delay=0.1):
    """Mengirimkan file CSV episode ke Bob dengan retry."""
    for attempt in range(max_retries):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(5)
                if attempt == 0:
                    print(f"Menghubungkan ke Bob ({bob_ip}:{port}) untuk mengirim episode...")
                s.connect((bob_ip, port))
                with open(file_path, 'rb') as f:
                    data = f.read()
                    s.sendall(data)
                print(f"File {file_path} berhasil dikirim ke Bob.")
                return True
        except ConnectionRefusedError:
            if attempt % 10 == 0 and attempt > 0:
                print(f"Bob belum siap di port {port}, retry {attempt+1}...")
            time.sleep(delay)
        except Exception as e:
            print(f"Gagal mengirim file ke Bob: {e}")
            return False
    print(f"Gagal mengirim ke Bob setelah {max_retries} percobaan.")
    return False

def sorting_segmentation_shuffling_alice(input_file, output_public, output_private, episode_length, bob_ip):
    """
    Tahap IV-D & E: Sorting, Segmentation, Shuffling, dan Transmission.
    """
    # 1. Membaca data hasil Perturbation [cite: 297]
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

    # 2. Sorting: Mengurutkan nilai perturbed_rss secara monoton [cite: 312]
    sorted_indices_map = np.argsort(perturbed_values)
    sorted_values   = perturbed_values[sorted_indices_map]
    sorted_indices  = original_indices[sorted_indices_map]

    # 3. Segmentation: Membagi menjadi M episode dengan panjang L [cite: 316]
    L = episode_length
    M = N // L
    # episodes_idx: indeks asli (frame.number) tiap sampel setelah sorting, per episode
    episodes_idx = [sorted_indices[i*L : (i+1)*L] for i in range(M)]

    # 4. Generate Random Order (RO): Kunci rahasia Alice [cite: 318, 320]
    RO = np.random.permutation(np.arange(1, M + 1))

    # 5. Episode Shuffling: buat E_hat_A berdasarkan RO [Section IV-E]
    # E_hat_A[i] = episodes_idx[RO[i]-1] (shuffle episode sesuai random order)
    E_hat_A = [episodes_idx[RO[i] - 1] for i in range(M)]

    # 6. Simpan RO lokal (rahasia — TIDAK pernah dikirim ke Bob)
    df_private = pd.DataFrame({'RO': RO})
    df_private.to_csv(output_private, index=False)

    # 7. Buat file publik E_hat_A: isi indeks tiap episode yang sudah di-shuffle
    # Bob akan mencocokkan episode ini dengan E^B miliknya via Manhattan distance
    rows = []
    for i in range(M):
        row = {'shuffled_episode_id': i + 1}
        for k in range(L):
            row[f'idx_{k}'] = int(E_hat_A[i][k])
        rows.append(row)
    df_public = pd.DataFrame(rows)
    df_public.to_csv(output_public, index=False)

    print(f"--- Laporan Alice ---")
    print(f"Total Sampel (N): {N}, Jumlah Episode (M): {M}, Panjang Episode (L): {L}")

    # 8. Simpan E^A (sebelum shuffling) untuk potensi rematch [Section IV-G]
    rows_ea = []
    for i in range(M):
        row = {'episode_id': i + 1}
        for k in range(L):
            row[f'idx_{k}'] = int(episodes_idx[i][k])
        rows_ea.append(row)
    df_ea = pd.DataFrame(rows_ea)
    df_ea.to_csv('output/alice_episodes_EA.csv', index=False)

    # 9. Kirim E_hat_A ke Bob via Socket [Section IV-E]
    send_file_to_bob(output_public, bob_ip)

# --- KONFIGURASI ---
INPUT_FILE = 'output/alice_perturbed_rss.csv'
OUTPUT_TO_BOB = 'output/alice_shuffled_to_bob.csv'
OUTPUT_SECRET_KEY = 'output/alice_secret_ro.csv'
BOB_IP = "<BOB_HOST>"
EPISODE_LENGTH = 5

if __name__ == "__main__":
    if not os.path.exists('output'): os.makedirs('output')
    sorting_segmentation_shuffling_alice(INPUT_FILE, OUTPUT_TO_BOB, OUTPUT_SECRET_KEY, EPISODE_LENGTH, BOB_IP)
