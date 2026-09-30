import pandas as pd
import os

def sync_and_trim_datasets(base_path, alice_sub, bob_sub, episode_length=5):
    # Menambahkan 'files/' ke path utama sesuai struktur direktori Anda
    full_base_path = os.path.join('files', base_path)
    alice_dir = os.path.join(full_base_path, alice_sub)
    bob_dir = os.path.join(full_base_path, bob_sub)

    # Cek keberadaan folder
    if not os.path.exists(alice_dir) or not os.path.exists(bob_dir):
        print(f"Skip: Folder {alice_dir} atau {bob_dir} tidak ditemukan.")
        return

    # Ambil daftar file CSV di folder Alice
    files = [f for f in os.listdir(alice_dir) if f.endswith('.csv')]

    if not files:
        print(f" - Tidak ada file CSV ditemukan di {alice_dir}")
        return

    for filename in files:
        alice_file = os.path.join(alice_dir, filename)
        bob_file = os.path.join(bob_dir, filename)

        if os.path.exists(bob_file):
            # 1. Baca data tanpa membuat file baru
            df_a = pd.read_csv(alice_file)
            df_b = pd.read_csv(bob_file)

            # 2. Analisa jumlah sampel
            len_a = len(df_a)
            len_b = len(df_b)
            
            # Cari panjang minimum yang habis dibagi episode_length (L=5)
            min_len = min(len_a, len_b)
            final_len = (min_len // episode_length) * episode_length
            
            if final_len == 0:
                print(f" ! Data {filename} terlalu sedikit untuk diproses.")
                continue

            # 3. Potong (Trimming)
            df_a_trimmed = df_a.iloc[:final_len]
            df_b_trimmed = df_b.iloc[:final_len]

            # 4. Simpan kembali ke file yang sama (Overwrite)
            df_a_trimmed.to_csv(alice_file, index=False)
            df_b_trimmed.to_csv(bob_file, index=False)

            print(f" + {filename}: {len_a} & {len_b} -> Disinkronkan menjadi {final_len}")
        else:
            print(f" - File {filename} tidak memiliki pasangan di folder Bob.")

if __name__ == "__main__":
    # Konfigurasi mengikuti struktur folder dari 'ls -la' Anda
    datasets = [
        {
            "base": "RSSI_ITS_AULIA",
            "alice": "Alice",
            "bob": "Bob"
        },
        {
            "base": "RSSI_ITS_MITA",
            "alice": "Alice",
            "bob": "bob" # Menggunakan 'bob' huruf kecil sesuai ls Anda
        }
    ]

    for ds in datasets:
        print(f"\n--- Mengolah Dataset: {ds['base']} ---")
        sync_and_trim_datasets(ds['base'], ds['alice'], ds['bob'])
