#!/usr/bin/env python3
"""
Cek mandiri untuk perbaikan T0: tahap Noise Perturbation SIM-SKG (Eq. 2).
Jalankan: python3 test_eq2_perturbation.py
Tidak butuh Bob, tidak butuh jaringan, tidak menyentuh files/ manapun.
"""
import importlib.util
import numpy as np


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)          # aman: badan skrip ada di __main__
    return mod


alice = _load('1.noisePartubationclient.py', 'alice_pert')
bob = _load('bob_scripts/1.noisePartubationserver.py', 'bob_pert')

rng0 = np.random.default_rng(20260827)
S_A = rng0.normal(-55, 4, 700)
S_B = S_A + rng0.normal(0, 0.5, 700)      # Bob: terkorelasi, tidak identik
seed = 123456

# 1. Blokwise == matriks penuh. Ini inti perbaikannya; kalau ini salah,
#    Alice dan Bob memakai Pi yang berbeda dan hasilnya sampah diam-diam.
full = (S_A - S_A.mean()) @ np.random.default_rng(seed).random((700, 700))
for rb in (1, 7, 512, 700, 4096):
    assert np.allclose(alice.perturb_eq2(S_A, seed, rb), full, rtol=0, atol=1e-9), rb

# 2. Alice dan Bob memakai kode yang sama persis.
assert np.array_equal(alice.perturb_eq2(S_A, seed), bob.perturb_eq2(S_A, seed))

# 3. Kanal benar-benar masuk: masukan berbeda -> keluaran berbeda.
#    (Inilah yang gagal pada kode lama: P tidak bergantung pada S sama sekali.)
P_A, P_B = alice.perturb_eq2(S_A, seed), bob.perturb_eq2(S_B, seed)
assert not np.array_equal(P_A, P_B)
assert not np.array_equal(P_A, alice.perturb_eq2(S_A + 1e-3, seed))

# 4. Dimensi: vektor baris 1xN kali matriks NxN -> 1xN.
assert P_A.shape == (700,)

# 5. Zero-centre pakai rerata sisi sendiri: offset DC tidak mengubah apa pun.
assert np.allclose(alice.perturb_eq2(S_A + 17.0, seed), P_A)

# 6. Batas seragam tidak berpengaruh pada urutan sortir (klaim di docstring).
Pi = np.random.default_rng(seed).random((700, 700))
P_shift = (S_A - S_A.mean()) @ (-3.0 + 5.0 * Pi)       # U[-3, 2)
assert np.array_equal(np.argsort(P_shift), np.argsort(P_A))

# 7. Seed berbeda -> Pi berbeda -> urutan sortir berbeda.
assert not np.array_equal(np.argsort(alice.perturb_eq2(S_A, seed + 1)),
                          np.argsort(P_A))

print("OK — 7 cek lolos (blokwise==penuh, Alice==Bob, kanal terpakai, "
      "dimensi, invarian DC, invarian batas seragam, seed berpengaruh)")
