import socket
import json
import os
import random
from dotenv import load_dotenv

load_dotenv()

class CascadeAlice:
    def __init__(self, alice_key):
        self.key = list(map(int, list(alice_key)))
        self.n = len(self.key)
        # Seed tetap agar Alice dan Bob bisa sinkron saat shuffling
        self.seed = 42 

    def get_parity(self, indices):
        """Menghitung paritas berdasarkan daftar indeks tertentu"""
        bits = [self.key[i] for i in indices]
        return sum(bits) % 2

    def recv_all(self, conn):
        """Terima data lengkap dari socket dengan buffer yang cukup"""
        chunks = []
        while True:
            chunk = conn.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
            try:
                json.loads(b"".join(chunks).decode())
                break  # JSON valid, data lengkap
            except json.JSONDecodeError:
                continue  # Belum lengkap, lanjut terima
        return b"".join(chunks)

    def run_binary_search(self, conn, indices):
        """Pencarian biner menggunakan daftar indeks untuk menangani shuffling"""
        if len(indices) == 1:
            idx = indices[0]
            self.key[idx] = 1 - self.key[idx]  # Flip bit yang salah
            return

        mid = len(indices) // 2
        left_indices = indices[:mid]
        right_indices = indices[mid:]

        # Cek paritas kiri
        request = json.dumps({"type": "parity_check", "indices": left_indices})
        conn.sendall(request.encode())

        bob_response = json.loads(self.recv_all(conn).decode())
        bob_parity = bob_response['parity']
        alice_parity = self.get_parity(left_indices)

        if alice_parity != bob_parity:
            self.run_binary_search(conn, left_indices)
        else:
            # Error pasti di kanan
            self.run_binary_search(conn, right_indices)

    def reconcile(self, conn, block_size, pass_num):
        """Melakukan satu lintasan rekonsiliasi"""
        # 1. Buat daftar indeks dan acak (kecuali Pass 1)
        indices = list(range(self.n))
        if pass_num > 1:
            random.seed(self.seed + pass_num)
            random.shuffle(indices)

        # 2. Bagi menjadi blok-blok
        for i in range(0, self.n, block_size):
            block_indices = indices[i : i + block_size]
            
            # Minta paritas blok dari Bob
            request = json.dumps({"type": "parity_check", "indices": block_indices})
            conn.sendall(request.encode())
            
            bob_response = json.loads(self.recv_all(conn).decode())
            bob_parity = bob_response['parity']
            alice_parity = self.get_parity(block_indices)
            
            if alice_parity != bob_parity:
                self.run_binary_search(conn, block_indices)

if __name__ == "__main__":
    key_path = "output/alice_initial_key.txt"
    with open(key_path, "r") as f:
        initial_key = f.read().strip()

    alice = CascadeAlice(initial_key)
    BOB_IP = os.getenv("IP_BOB")
    PORT = 65433

    print(f"--- START ADVANCED ERROR CORRECTION (4 PASSES) ---")

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.connect((BOB_IP, PORT))
            
            # Sesuai Jurnal: Cek paritas pada setiap pasangan blok 
            # Kita tingkatkan ukuran blok secara bertahap (lebih banyak pass untuk BDR=0%)
            passes = [(4, "Pass 1"), (8, "Pass 2"), (16, "Pass 3"), (32, "Pass 4"),
                      (64, "Pass 5"), (128, "Pass 6"), (256, "Pass 7"), (512, "Pass 8")]
            
            for i, (b_size, name) in enumerate(passes):
                print(f"[INFO] Menjalankan {name} (Block Size: {b_size})...")
                alice.reconcile(s, b_size, i + 1)

            # Simpan hasil akhir
            final_key = "".join(map(str, alice.key))
            with open("output/alice_reconciled_key.txt", "w") as f:
                f.write(final_key)
            
            s.sendall(json.dumps({"type": "finish"}).encode())
            print(f"[SUCCESS] Kunci 100% identik (seharusnya) disimpan di output.")

    except Exception as e:
        print(f"[ERROR] {e}")
