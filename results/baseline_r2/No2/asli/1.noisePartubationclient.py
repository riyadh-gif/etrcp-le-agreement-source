import pandas as pd
import numpy as np
import os
import socket
import time

INPUT_CSV = 'files/hcap_filtered/IN_NLOS2_hcap_alice.csv'  # akan di-patch
BOB_IP    = "<BOB_HOST>"
PORT      = 5005

# Jumlah baris Pi yang dibangkitkan sekaligus. Bukan parameter algoritma —
# hanya plafon memori. Lihat perturb_eq2().
ROW_BLOCK = 512


def perturb_eq2(S, seed, row_block=ROW_BLOCK):
    """
    SIM-SKG Eq. (2), Sec IV-C:
        P^A = [s^A_1 - S_bar^A, ..., s^A_N - S_bar^A] * Pi

    Pi = matriks acak N x N, tiap elemen berdistribusi seragam, disepakati
    Alice & Bob lewat shared seed (mekanisme seed yang sudah ada, port 5005).
    Vektor baris 1xN dikali matriks NxN -> vektor baris 1xN, jadi panjang
    keluaran tetap N dan tahap sorting/segmentation di hilir tidak berubah.

    Pi dibangkitkan per-blok baris, bukan sekaligus. Aliran PCG64-nya identik
    dengan rng.random((N, N)) karena numpy mengisi C-order, dan
    (C @ Pi)_j = sum_i C_i * Pi_ij memang terpisah atas blok baris i.
    Alasannya memori: N=22433 (SKYGLOW skenario 3) butuh 4,0 GB bila Pi dibuat
    sekaligus, sedangkan Bob hanya punya 3,8 GB RAM.
    # ponytail: blok 512 baris (~92 MB pada N=22433); naikkan bila RAM longgar.

    Batas seragam tidak ditetapkan paper, dan memang tidak berpengaruh: karena
    sum_i (s_i - S_bar) = 0, mengganti Pi -> a + (b-a)Pi hanya menskala P dengan
    (b-a) > 0, sehingga argsort di tahap berikutnya tidak berubah. Dipakai
    U[0,1) (baku numpy).
    """
    N   = len(S)
    C   = S - S.mean()                 # zero-centre dengan rerata sisi sendiri
    rng = np.random.default_rng(seed)
    P   = np.zeros(N)
    for i0 in range(0, N, row_block):
        blk = rng.random((min(row_block, N - i0), N))
        P  += C[i0:i0 + blk.shape[0]] @ blk
    return P


def receive_seed_from_bob(bob_ip, port=5005, max_retries=100, delay=0.1):
    for attempt in range(max_retries):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(5)
                s.connect((bob_ip, port))
                data = b''
                while True:
                    chunk = s.recv(64)
                    if not chunk:
                        break
                    data += chunk
            seed = int(data.strip().decode())
            return seed
        except ConnectionRefusedError:
            if attempt % 10 == 0 and attempt > 0:
                print(f"Bob belum siap di port {port}, retry {attempt+1}...")
            time.sleep(delay)
        except Exception as e:
            print(f"Gagal menerima seed: {e}")
            return None
    print(f"Gagal terhubung ke Bob setelah {max_retries} percobaan.")
    return None


if __name__ == "__main__":
    if not os.path.exists('output'):
        os.makedirs('output')

    if not os.path.exists(INPUT_CSV):
        print(f"Error: {INPUT_CSV} tidak ditemukan.")
        exit(1)

    df = pd.read_csv(INPUT_CSV)
    S = df['wlan_radio.signal_dbm'].values.astype(float)
    N = len(S)
    # Cacat data yang sudah ada sebelum perbaikan T0, bukan akibatnya:
    # AULIA skenario 2 & 3 sisi Alice kehilangan kolom 'frame.number', jadi
    # kedua skenario itu crash (KeyError) bahkan pada kode pra-perbaikan.
    # Pada 18 berkas lain di kedua mesin kolom ini persis 1..N, dan N Alice
    # sama dengan N Bob, sehingga nilainya tertentu — direkonstruksi, bukan
    # dikarang. Lihat dokumen/temuan/T0_perbaikan_perturbasi_simskg.md §4.1.
    if 'frame.number' in df.columns:
        frame_numbers = df['frame.number'].values
    else:
        print(f"[!] Kolom 'frame.number' tidak ada di {INPUT_CSV} — "
              f"direkonstruksi sebagai 1..{N}")
        frame_numbers = np.arange(1, N + 1)

    # Terima seed dari Bob via TCP
    seed = receive_seed_from_bob(BOB_IP, PORT)
    if seed is None:
        print("Gagal mendapatkan shared seed dari Bob.")
        exit(1)

    print(f"Shared seed diterima: {seed}")

    # Noise perturbation menurut Eq. (2): kanal ikut, tidak dibuang.
    t0 = time.time()
    P  = perturb_eq2(S, seed)
    t_perturb = time.time() - t0

    df_out = pd.DataFrame({'frame.number': frame_numbers, 'perturbed_rss': P})
    df_out.to_csv('output/alice_perturbed_rss.csv', index=False)
    print(f"Noise perturbation (Eq. 2) selesai. N={N}, "
          f"S_bar={S.mean():.6f}, Pi={N}x{N} seragam, {t_perturb:.3f} s")
    print(f"Disimpan ke output/alice_perturbed_rss.csv")
