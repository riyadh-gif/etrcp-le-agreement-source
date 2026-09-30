import numpy as np
import pandas as pd
import socket
import json
import os
from dotenv import load_dotenv

# Load Environment Variables (IP Bob)
load_dotenv()

class MCQSG_Processor:
    def __init__(self, N=2, alpha=0.5, sigma=0.9):
        """
        Inisialisasi Parameter MCQSG sesuai Jurnal Lin et al. (2020)
        N     : Jumlah interval di satu sisi (Total interval = 2N + 1) [cite: 271]
        alpha : Fluctuation factor (Eq 8,9)
        sigma : Corrective coefficient (Section 5.2.2, optimal ~0.9) [cite: 653]
        """
        self.N = N
        self.alpha = alpha
        self.sigma = sigma
        self.intervals = [] # Menyimpan batas-batas interval (thresholds)
        self.interval_stats = [] # Menyimpan mean dan std tiap interval

    def step1_divide_intervals(self, signal):
        """
        Step 1: Divide the interval (Section 4.2, Eq 8-12)
        """
        mean_val = np.mean(signal)
        std_val = np.std(signal)
        h_max = np.max(signal)
        h_min = np.min(signal)

        # 1. Intermediate Interval (Eq 8 & 9)
        # th_N+1 = mean - alpha * std
        # th_N+2 = mean + alpha * std
        # Note: Indexing python 0-based, jadi th_mid_low & th_mid_high
        th_mid_low = mean_val - self.alpha * std_val
        th_mid_high = mean_val + self.alpha * std_val

        thresholds = []
        
        # 2. Lower Side Intervals (Eq 10)
        # Membagi range [min, th_mid_low] menjadi N bagian
        for i in range(self.N):
            # Formula Eq 10: h_min + i * (th_mid_low - h_min) / N
            th = h_min + i * (th_mid_low - h_min) / self.N
            thresholds.append(th)
        
        # Masukkan batas tengah
        thresholds.append(th_mid_low)
        thresholds.append(th_mid_high)

        # 3. Upper Side Intervals (Eq 11)
        # Membagi range [th_mid_high, max] menjadi N bagian
        for i in range(1, self.N + 1):
            # Formula Eq 11: th_mid_high + i * (h_max - th_mid_high) / N
            th = th_mid_high + i * (h_max - th_mid_high) / self.N
            thresholds.append(th)
        
        # Pastikan terurut
        thresholds.sort()
        self.intervals = thresholds
        return thresholds

    def step2_calculate_guard_bands(self, signal):
        """
        Step 2: Calculate guard-band of each interval (Fig 6b) [cite: 386-390]
        Hitung mean dan std LOKAL untuk setiap interval.
        """
        # Digitalkan sinyal untuk tahu data mana masuk interval mana
        # bins indices: 1 sampai len(intervals)+1
        bins = np.digitize(signal, self.intervals)
        
        self.interval_stats = []
        num_intervals = len(self.intervals) + 1 # Total bin (termasuk ujung)

        for i in range(1, num_intervals + 1):
            # Ambil data yang jatuh di bin ke-i
            local_data = signal[bins == i]
            
            if len(local_data) > 0:
                l_mean = np.mean(local_data)
                l_std = np.std(local_data)
            else:
                l_mean = 0
                l_std = 0
            
            self.interval_stats.append({'mean': l_mean, 'std': l_std})

    def step3_generate_correction_info(self, signal):
        """
        Step 3.1: Alice identifies data in guard-bands (Algorithm 1) [cite: 392-394]
        Output: Lists posA (indices) and LA (differences)
        """
        posA = []
        LA = []
        
        # Loop semua data sinyal
        for j, val in enumerate(signal):
            # Cari interval mana
            # np.digitize returns 1-based index, we convert to 0-based for list access
            bin_idx = np.digitize(val, self.intervals) - 1 
            
            # Handle edge cases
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

                # Jika kena salah satu guard-band, catat koreksinya
                if lower_bound_hit or upper_bound_hit:
                    posA.append(j)
                    # LA = h[j] - mean[current_interval] [cite: 392]
                    LA.append(float(val - local_mean)) 
        
        return posA, LA

    def apply_remote_correction(self, signal, pos_remote, L_remote):
        """
        Algorithm 2: Correct measurements based on remote info [cite: 396]
        Alice memperbaiki datanya berdasarkan feedback Bob (posB, LB).
        """
        corrected_signal = np.copy(signal)
        
        for idx, diff_val in zip(pos_remote, L_remote):
            if idx < len(corrected_signal):
                # Rumus: h_new[pos] = h_old[pos] - L [cite: 396]
                corrected_signal[idx] = corrected_signal[idx] - diff_val
                
        return corrected_signal

    def step4_quantize_gray(self, signal):
        """
        Step 4: Encoding to Gray Code [cite: 400-403]
        Map nilai akhir ke bit Gray Code.
        """
        # Total interval = 2N + 1. Jika N=2 -> 5 Interval.
        # Kita butuh 3 bit (karena 2^2=4 < 5 < 2^3=8).
        # Gray Codes untuk 5 level: 000, 001, 011, 010, 110 (Contoh mapping)
        
        gray_codes_map = ['000', '001', '011', '010', '110', '111', '101', '100']
        bits = []
        
        indices = np.digitize(signal, self.intervals)
        
        for idx in indices:
            # Pastikan index dalam range map
            code_idx = min(idx, len(gray_codes_map) - 1)
            bits.append(gray_codes_map[code_idx])
            
        return bits

# =============================================================================
# MAIN PROGRAM (ALICE SIDE)
# =============================================================================

if __name__ == "__main__":
    # 1. Setup Input/Output
    input_file = "output/preprocessed_synced_alice.csv"
    
    if not os.path.exists(input_file):
        print(f"[ERROR] File input tidak ditemukan: {input_file}")
        exit(1)

    # Load data (tanpa header, kolom pertama)
    df = pd.read_csv(input_file, header=None)
    rssi_alice = df.iloc[:, 0].values.astype(float)
    
    print(f"--- MCQSG PROCESS (SIDE: ALICE) ---")
    print(f"Data Loaded: {len(rssi_alice)} samples")

    # Inisialisasi MCQSG
    mcqsg = MCQSG_Processor(N=2, alpha=0.5, sigma=0.9)

    # 2. Perhitungan Lokal Alice
    mcqsg.step1_divide_intervals(rssi_alice)
    mcqsg.step2_calculate_guard_bands(rssi_alice)
    posA, LA = mcqsg.step3_generate_correction_info(rssi_alice)
    
    print(f"[ALICE] Generated Correction Info: {len(posA)} points found in guard-band.")

    # 3. Networking: Kirim ke Bob & Tunggu Balasan
    # Ambil IP Bob dari .env
    BOB_IP = os.getenv("IP_BOB")
    PORT = 65432  # Port bebas yang disepakati

    print(f"[NET] Connecting to Bob at {BOB_IP}:{PORT}...")
    
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.connect((BOB_IP, PORT))
            
            # --- KIRIM DATA (Phase 1) ---
            # Alice kirim posA dan LA ke Bob
            payload = json.dumps({"pos": posA, "val": LA})
            s.sendall(payload.encode())
            print(f"[NET] Sent posA & LA to Bob.")
            
            # --- TERIMA DATA (Phase 2) ---
            print(f"[NET] Waiting for Bob's correction info...")
            chunks = []
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
                try:
                    json.loads(b"".join(chunks).decode())
                    break
                except json.JSONDecodeError:
                    continue
            response = json.loads(b"".join(chunks).decode())
            
            posB = response['pos']
            LB = response['val']
            print(f"[NET] Received posB ({len(posB)}) & LB from Bob.")

        # 4. Koreksi Data Alice
        # Alice memperbaiki datanya sendiri menggunakan info dari Bob (Algorithm 2 di Jurnal, Step 3 point (3))
        # [cite: 399] "Alice performs the same correction operation as Bob"
        corrected_rssi = mcqsg.apply_remote_correction(rssi_alice, posB, LB)
        
        # 5. Hitung ulang intervals dari data terkoreksi (simetris dengan Bob)
        # Bob menghitung ulang step1,2 dari corrected_rssi_bob sebelum quantize
        mcqsg.step1_divide_intervals(corrected_rssi)
        mcqsg.step2_calculate_guard_bands(corrected_rssi)
        
        # 6. Generate Kunci (Quantization & Encoding)
        # Sekarang RSSI Alice sudah 'sinkron' dengan Bob, saatnya diubah ke bit
        final_bits = mcqsg.step4_quantize_gray(corrected_rssi)
        
        # Simpan Kunci
        output_key_file = "output/alice_initial_key.txt"
        with open(output_key_file, "w") as f:
            f.write("".join(final_bits))
            
        print(f"[SUCCESS] Initial Key Generated!")
        print(f"Key saved to: {output_key_file}")
        print(f"First 50 bits: {''.join(final_bits[:50])}...")

    except ConnectionRefusedError:
        print(f"[ERROR] Gagal konek ke Bob. Pastikan script 'Bob' sudah jalan duluan di {BOB_IP}.")
        exit(1)
    except Exception as e:
        print(f"[ERROR] {e}")
        exit(1)
