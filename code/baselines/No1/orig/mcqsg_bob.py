import numpy as np
import pandas as pd
import socket
import json
import os
from dotenv import load_dotenv

# Load Environment Variables
load_dotenv()

# =============================================================================
# CLASS MCQSG (SAMA PERSIS DENGAN ALICE)
# =============================================================================
class MCQSG_Processor:
    def __init__(self, N=2, alpha=0.5, sigma=0.9):
        # Parameter harus SAMA PERSIS dengan Alice agar sinkron
        self.N = N
        self.alpha = alpha
        self.sigma = sigma
        self.intervals = []
        self.interval_stats = []

    def step1_divide_intervals(self, signal):
        """Step 1: Divide the interval (Section 4.2, Eq 8-12)"""
        mean_val = np.mean(signal)
        std_val = np.std(signal)
        h_max = np.max(signal)
        h_min = np.min(signal)

        th_mid_low = mean_val - self.alpha * std_val
        th_mid_high = mean_val + self.alpha * std_val

        thresholds = []
        # Lower Side
        for i in range(self.N):
            th = h_min + i * (th_mid_low - h_min) / self.N
            thresholds.append(th)
        
        thresholds.append(th_mid_low)
        thresholds.append(th_mid_high)

        # Upper Side
        for i in range(1, self.N + 1):
            th = th_mid_high + i * (h_max - th_mid_high) / self.N
            thresholds.append(th)
        
        thresholds.sort()
        self.intervals = thresholds
        return thresholds

    def step2_calculate_guard_bands(self, signal):
        """Step 2: Calculate guard-band stats locally"""
        bins = np.digitize(signal, self.intervals)
        self.interval_stats = []
        num_intervals = len(self.intervals) + 1

        for i in range(1, num_intervals + 1):
            local_data = signal[bins == i]
            if len(local_data) > 0:
                l_mean = np.mean(local_data)
                l_std = np.std(local_data)
            else:
                l_mean = 0
                l_std = 0
            self.interval_stats.append({'mean': l_mean, 'std': l_std})

    def step3_generate_correction_info(self, signal):
        """Step 3: Generate correction info (pos, val)"""
        pos = []
        L_val = []
        
        for j, val in enumerate(signal):
            bin_idx = np.digitize(val, self.intervals) - 1 
            bin_idx = max(0, min(bin_idx, len(self.intervals) - 1))

            if bin_idx < len(self.interval_stats):
                stats = self.interval_stats[bin_idx]
                sigma_std = self.sigma * stats['std']
                local_mean = stats['mean']

                # Guard band bawah: [th_lower, th_lower + sigma*std]
                lower_bound_hit = False
                if bin_idx > 0:
                    th_lower = self.intervals[bin_idx]
                    if th_lower <= val <= (th_lower + sigma_std):
                        lower_bound_hit = True

                # Guard band atas: [th_upper - sigma*std, th_upper]
                upper_bound_hit = False
                if bin_idx + 1 < len(self.intervals):
                    th_upper = self.intervals[bin_idx + 1]
                    if (th_upper - sigma_std) <= val <= th_upper:
                        upper_bound_hit = True

                if lower_bound_hit or upper_bound_hit:
                    pos.append(j)
                    L_val.append(float(val - local_mean)) 
        
        return pos, L_val

    def apply_remote_correction(self, signal, pos_remote, L_remote):
        """Algorithm 2: Bob corrects his measurements using Alice's data"""
        corrected_signal = np.copy(signal)
        for idx, diff_val in zip(pos_remote, L_remote):
            if idx < len(corrected_signal):
                # hb[pos] = hb[pos] - LA
                corrected_signal[idx] = corrected_signal[idx] - diff_val
        return corrected_signal

    def step4_quantize_gray(self, signal):
        """Step 4: Encoding to Gray Code"""
        gray_codes_map = ['000', '001', '011', '010', '110', '111', '101', '100']
        bits = []
        indices = np.digitize(signal, self.intervals)
        for idx in indices:
            code_idx = min(idx, len(gray_codes_map) - 1)
            bits.append(gray_codes_map[code_idx])
        return bits

# =============================================================================
# MAIN PROGRAM (BOB SIDE - SERVER)
# =============================================================================

if __name__ == "__main__":
    # 1. Konfigurasi Input Bob
    # PASTIKAN FILE INI ADALAH DATA MILIK BOB YANG SUDAH DI-PREPROCESS
    # Sesuaikan nama file ini dengan yang ada di folder output Anda
    input_file = "output/preprocessed_synced_bob.csv" 
    
    print(f"--- MCQSG PROCESS (SIDE: BOB/SERVER) ---")
    
    if not os.path.exists(input_file):
        print(f"[ERROR] File input Bob tidak ditemukan: {input_file}")
        print("Pastikan Anda sudah menjalankan preprocessing untuk data Bob dan nama filenya benar.")
        exit()

    # Load Data
    df = pd.read_csv(input_file, header=None)
    rssi_bob = df.iloc[:, 0].values.astype(float)
    print(f"Data Loaded: {len(rssi_bob)} samples")

    # Inisialisasi Processor
    mcqsg = MCQSG_Processor(N=2, alpha=0.5, sigma=0.9)

    # 2. Setup Network Server
    HOST = os.getenv("IP_BOB") # Bind ke IP sendiri
    if not HOST: HOST = '0.0.0.0' # Fallback
    PORT = 65432

    print(f"[NET] Bob listening on {HOST}:{PORT}...")

    # Tambahkan opsi reuse address agar tidak error saat restart script
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((HOST, PORT))
        s.listen()
        conn, addr = s.accept() # Blocking, menunggu Alice
        
        with conn:
            print(f"[NET] Connected by Alice: {addr}")
            
            # --- TERIMA DATA DARI ALICE (Phase 1) ---
            chunks = []
            while True:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
                try:
                    json.loads(b"".join(chunks).decode())
                    break
                except json.JSONDecodeError:
                    continue
            data = b"".join(chunks)
            if not data:
                print("[ERROR] No data received")
                exit()

            alice_info = json.loads(data.decode())
            posA = alice_info['pos']
            LA = alice_info['val']
            print(f"[NET] Received posA ({len(posA)}) & LA from Alice.")

            # --- PROSES KOREKSI (Algorithm 2) ---
            # 1. Bob memperbaiki datanya pakai info Alice
            # "Bob corrects the measurements... hb = hb - LA" [cite: 396]
            corrected_rssi_bob = mcqsg.apply_remote_correction(rssi_bob, posA, LA)
            
            # 2. Bob menghitung koreksinya sendiri dari data yang SUDAH dikoreksi
            # [cite_start]"The new resultant sequence hb is used to perform the same operation as Alice" [cite: 398]
            mcqsg.step1_divide_intervals(corrected_rssi_bob)
            mcqsg.step2_calculate_guard_bands(corrected_rssi_bob)
            posB, LB = mcqsg.step3_generate_correction_info(corrected_rssi_bob)
            
            print(f"[BOB] Generated Correction Info: {len(posB)} points.")

            # --- KIRIM DATA KE ALICE (Phase 2) ---
            # [cite_start]"Bob sends correction information... to Alice" [cite: 399]
            payload = json.dumps({"pos": posB, "val": LB})
            conn.sendall(payload.encode())
            print(f"[NET] Sent posB & LB to Alice.")
            
            # 3. Finalisasi Kunci Bob
            # Bob menggunakan data 'corrected_rssi_bob' untuk generate key.
            # Catatan: Bob TIDAK menerapkan LB ke dirinya sendiri lagi.
            
            final_bits = mcqsg.step4_quantize_gray(corrected_rssi_bob)
            
            # Simpan Kunci
            output_key_file = "output/bob_initial_key.txt"
            with open(output_key_file, "w") as f:
                f.write("".join(final_bits))
                
            print(f"[SUCCESS] Initial Key Generated!")
            print(f"Key saved to: {output_key_file}")
            print(f"First 50 bits: {''.join(final_bits[:50])}...")
