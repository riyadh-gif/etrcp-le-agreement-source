import pandas as pd
import numpy as np
import os
import socket
import secrets
import time

INPUT_CSV = 'files/hcap_filtered/IN_NLOS2_hcap_bob.csv'  # akan di-patch
PORT      = 5005

# Jumlah baris Pi yang dibangkitkan sekaligus. Bukan parameter algoritma —
# hanya plafon memori. Lihat perturb_eq2().
ROW_BLOCK = 512


def perturb_eq2(S, seed, row_block=ROW_BLOCK):
    """
    SIM-SKG Eq. (2), Sec IV-C:
        P^B = [s^B_1 - S_bar^B, ..., s^B_N - S_bar^B] * Pi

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

    WAJIB tetap identik dengan No2/1.noisePartubationclient.py:perturb_eq2().
    """
    N   = len(S)
    C   = S - S.mean()                 # zero-centre dengan rerata sisi sendiri
    rng = np.random.default_rng(seed)
    P   = np.zeros(N)
    for i0 in range(0, N, row_block):
        blk = rng.random((min(row_block, N - i0), N))
        P  += C[i0:i0 + blk.shape[0]] @ blk
    return P


def send_seed_to_alice(seed, port=5005):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(('0.0.0.0', port))
        s.listen(1)
        print(f"Menunggu koneksi dari Alice di port {port}...")
        conn, addr = s.accept()
        with conn:
            print(f"Alice terhubung dari {addr[0]}")
            conn.sendall(str(seed).encode() + b'\n')
    print(f"Seed {seed} dikirim ke Alice.")


if __name__ == "__main__":
    if not os.path.exists('output'):
        os.makedirs('output')

    if not os.path.exists(INPUT_CSV):
        print(f"Error: {INPUT_CSV} tidak ditemukan.")
        exit(1)

    df = pd.read_csv(INPUT_CSV)
    S = df['wlan_radio.signal_dbm'].values.astype(float)
    N = len(S)
    # Simetris dengan Alice. Semua berkas Bob punya kolom ini (nilainya 1..N),
    # jadi cabang fallback tidak pernah terpakai di sisi Bob; ada supaya kedua
    # sisi tetap identik. Lihat dokumen/temuan/T0_perbaikan_perturbasi_simskg.md §4.1.
    if 'frame.number' in df.columns:
        frame_numbers = df['frame.number'].values
    else:
        print(f"[!] Kolom 'frame.number' tidak ada di {INPUT_CSV} — "
              f"direkonstruksi sebagai 1..{N}")
        frame_numbers = np.arange(1, N + 1)

    # Generate shared seed lalu kirim ke Alice
    seed = secrets.randbelow(1000000)
    send_seed_to_alice(seed, PORT)

    # Noise perturbation menurut Eq. (2): kanal ikut, tidak dibuang.
    t0 = time.time()
    P  = perturb_eq2(S, seed)
    t_perturb = time.time() - t0

    df_out = pd.DataFrame({'frame.number': frame_numbers, 'perturbed_rss': P})
    df_out.to_csv('output/bob_perturbed_rss.csv', index=False)
    print(f"Noise perturbation (Eq. 2) selesai. N={N}, "
          f"S_bar={S.mean():.6f}, Pi={N}x{N} seragam, {t_perturb:.3f} s")
    print(f"Disimpan ke output/bob_perturbed_rss.csv")
