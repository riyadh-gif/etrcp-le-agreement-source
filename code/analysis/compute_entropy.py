#!/usr/bin/env python3
"""
compute_entropy.py, bahan SP 800-90B non-IID + tabel anggaran bit
===================================================================
Dua keluaran, satu topik (reviewer R1.4, R1.8):

(A) Berkas masukan untuk NIST SP 800-90B Entropy Assessment, per skenario ×
    per sisi × per LAPISAN × per skala, lalu MENJALANKAN perkakas resmi
    (ea_non_iid) di atas berkas itu dan mencatat estimator mana yang mengikat.
    Dua lapisan:
      hcap_rssi , sinyal RSSI pasca-H-CAP (<sisi>_hcap_output.csv). Ini bacaan
                   yang paling dekat dengan "sumber fisik sebenarnya" (R1.4)
                   dan sampelnya paling banyak (~1.165 outdoor, ~6.000 indoor).
      rank_order, simbol rank-order pra-HKDF (<sisi>_ro_symbols_scale<N>.csv),
                   sudah terkuantisasi, sampelnya jauh lebih sedikit (290..35).
    Skrip ini TIDAK menaksir min-entropy sendiri. Perkakas 800-90B yang
    menaksir; kalau tidak terpasang, skrip bilang begitu dan berhenti di situ.
    Mengganti dengan estimator buatan sendiri lalu menyebutnya "800-90B" persis
    kesalahan yang membuat paper ini ditolak.

(B) Tabel anggaran BIT per tahap: RSSI mentah -> pasca-H-CAP -> simbol
    rank-order -> P_bits (ETRCP) -> K_pool (pra-PA) -> kunci akhir.
    Ini cacah bit, BUKAN entropi. Kolomnya dinamai apa adanya.

Input  : hasil/harvest/<SKENARIO>/
Output : hasil/90b_input/<SKENARIO>_<sisi>_<lapisan><skala>.bin (1 bita/simbol)
         hasil/90b_manifest.csv        (n sampel, alfabet, bits/simbol, perintah)
         hasil/entropy_90b.csv         (hasil ea_non_iid + estimator pengikat)
         hasil/entropy_budget.csv
Pakai  : python3 compute_entropy.py [SKENARIO ...]
Uji    : python3 test_90b_pipeline.py
"""

import sys, os, csv, json, math, shutil, subprocess, tempfile, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harvest_common as H

# SP 800-90B 3.1.2/6.3: jalur non-IID butuh >= 1.000.000 sampel berurutan.
NONIID_MIN_SAMPLES = 1_000_000
TOOL = "ea_non_iid"
VENDORED_TOOL = os.environ.get("EA_NON_IID") or f"{H.BASE}/tools/SP800-90B_EntropyAssessment/cpp/{TOOL}"  # NIST SP 800-90B tool, not shipped
SYMBOL_COLS = ("symbol", "ro_symbol", "ro", "value", "rank", "sym")
HCAP_COL = "hcap_signal_dbm"
PIN_BITS = 256          # panjang PIN per ronde ETRCP (alice_groundtruth_PINs.PIN_length)
MR_BITS_PER_SCALE = 2048  # dijamin assert di MR_ETRCP_SC_Alice.py (mr_bits = n_scales*2048)

# Sepuluh estimator non-IID SP 800-90B 6.3. Nama kunci = testCaseDesc pada
# keluaran JSON ea_non_iid. Dua mekanisme:
#   bound    , batas-atas kepercayaan sebuah probabilitas, lalu -log2. Selang
#               melebar saat n mengecil, jadi H turun: konservatif TERHADAP
#               STATISTIKNYA SENDIRI. Buta pada struktur di luar statistik itu.
#   predictor, latih prediktor, ukur laju keberhasilannya, -log2 dari laju yang
#               sudah dibatasi. Prediktor kekurangan data latih -> laju ~ 1/k ->
#               H ~ log2(k), yaitu entropi PENUH.
#
# CARA BACA KOLOM estimator_type, arahnya berlawanan dengan tebakan pertama:
#   diikat predictor  = prediktor MENEMUKAN struktur (ia jadi minimum), jadi
#                       angkanya justru kredibel.
#   diikat bound      = tidak ada prediktor yang berhasil menekan angka. Kalau
#                       itu terjadi karena prediktornya kelaparan (n<=4096 ->
#                       multiMCW dilewati, n<=1000 -> compression dilewati),
#                       struktur autokorelasi deret waktu, persis sifat RSSI , 
#                       bisa lolos dari kesepuluhnya dan H jadi TERLALU TINGGI.
#                       Itulah arah bahaya yang sebenarnya di data ini.
EST_TYPE = {
    # bound, batas kepercayaan ZALPHA (=2.5758293035489008, shared/utils.h:40)
    "Most Common Value":                               "bound",  # most_common.h:26-27
    "Collision Test (for bit strings only)":           "bound",  # collision_test.h:53,66
    "Compression Test (for bit strings only)":         "bound",  # compression_test.h:142,229
    "T-Tuple Test":                                    "bound",  # lrs_test.h:241,246
    "LRS Test":                                        "bound",  # lrs_test.h:313,318
    # Markov -log2 juga, tapi dari MLE plug-in tanpa ZALPHA (markov_test.h:31-45);
    # yang membuatnya konservatif adalah rantai 128 simbol + fmin(...,1.0) di :105.
    # MLE yang over-fit pada n kecil terlihat LEBIH mudah ditebak, jadi arahnya
    # tetap menurunkan H, aman, tapi bukan lewat mekanisme yang sama.
    "Markov Test (for bit strings only)":              "bound",  # markov_test.h:105
    # predictor, semua lewat predictionEstimate (shared/utils.h:955).
    # curMax = max(1/k, p_global', p_local); entEst = -log2(curMax) (utils.h:961-975).
    # Prediktor yang tak sempat belajar -> p_global ~ 1/k -> H ~ log2(k) = entropi
    # PENUH. Itulah arah kegagalan optimistis yang berbahaya di n kecil.
    "Multi Most Common in Window Test":                "predictor",  # multi_mcw_test.h:88
    "Lag Prediction Test":                             "predictor",  # lag_test.h:110
    "Multi Markov Model with Counting Test (MultiMMC)": "predictor",  # multi_mmc_test.h:246
    "LZ78Y Test":                                      "predictor",  # lz78y_test.h:197
}
# kunci JSON per estimator -> (jalur, nilai). 'literal' = simbol apa adanya,
# 'bitstring' = simbol dipecah jadi bit. ea_non_iid melaporkan keduanya bila
# bits_per_symbol > 1, lalu mengambil min(H_original, w * H_bitstring).
JSON_TRACK = {"hOriginal": "literal", "lrsRes": "literal", "tTupleRes": "literal",
              "hBitstring": "bitstring", "binLrsRes": "bitstring",
              "binTTupleRes": "bitstring"}


# ── (A) bahan 800-90B ────────────────────────────────────────────────────────
def read_symbols(scen, path):
    """Baca urutan simbol; toleran terhadap nama kolom, tapi gagal keras kalau
    tidak jelas, lebih baik berhenti daripada menebak kolom yang salah."""
    with open(path, newline="") as f:
        rdr = csv.DictReader(f)
        rows = list(rdr)
        cols = rdr.fieldnames or []
    base = os.path.basename(path)
    if not rows:
        raise H.Missing(f"[{scen}] {base} kosong")
    col = next((c for c in cols if c.strip().lower() in SYMBOL_COLS), None)
    if col is None:
        cand = [c for c in cols if c.strip().lower() not in
                ("block_idx", "index", "idx", "scale", "side", "round")]
        if len(cand) != 1:
            raise H.Missing(
                f"[{scen}] {base}: tak bisa menentukan kolom simbol. "
                f"Header yang ada: {cols}. Beri nama salah satu kolom "
                f"'symbol' (satu simbol per baris) di penulis dump-nya.")
        col = cand[0]
    vals = []
    for i, r in enumerate(rows):
        raw = (r[col] or "").strip()
        # dukung juga satu baris berisi daftar dipisah koma (mis. "5,6,4,3")
        for tok in raw.split(",") if "," in raw else [raw]:
            tok = tok.strip()
            if tok == "":
                continue
            try:
                vals.append(int(tok))
            except ValueError:
                raise H.Missing(f"[{scen}] {base} baris {i+2} kolom '{col}': "
                                f"nilai bukan bilangan bulat: {tok!r}")
    if not vals:
        raise H.Missing(f"[{scen}] {base} kolom '{col}': tidak ada simbol terbaca")
    return col, vals


def densify(vals):
    """800-90B membaca 1 bita per sampel, jadi alfabet harus muat di 0..255.
    Kolom `symbol` pipeline memakai bilangan renggang (mis. 25, 85, 250, 272),
    jadi nilai dipetakan ulang secara bijektif ke 0..k-1. Semua estimator
    non-IID 800-90B hanya membandingkan kesamaan simbol, tidak besarannya,
    sehingga pemetaan bijektif tidak mengubah min-entropy. Pemetaannya dicatat
    di manifes supaya bisa ditelusuri balik."""
    alpha = sorted(set(vals))
    if len(alpha) > 256:
        raise ValueError(f"alfabet {len(alpha)} simbol > 256, tak muat 1 bita")
    m = {v: i for i, v in enumerate(alpha)}
    return [m[v] for v in vals], alpha


def read_hcap(scen, side):
    """Sinyal RSSI pasca-H-CAP, satu nilai dBm per baris.

    Dua penyesuaian, keduanya wajib dan keduanya dicatat:

    1. Blok ber-state DROP ditulis pipeline sebagai NaN (hcap_alice.py:138).
       Itu penanda blok dibuang, BUKAN sampel kanal, jadi tidak ikut dinilai
       dan cacahnya dilaporkan di kolom n_excluded.

    2. Nilai dibulatkan kembali ke kisi 1 dBm, kisi asli radionya. Kolom
       wlan_radio.signal_dbm pada CSV RSSI mentah SELALU bilangan bulat
       (diperiksa: 54 nilai berbeda, semuanya bulat). Resolusi sub-dBm pada
       keluaran H-CAP seluruhnya bikinan tapis publik yang deterministik , 
       Butterworth filtfilt untuk blok DYNAMIC, dither RandomState(42) untuk
       blok STATIC (hcap_alice.py:76-84). MITA_S1 sisi Alice: 782 nilai
       berbeda dari 911 sampel, tapi hanya 51 di kisi 1 dBm. Menilai entropi
       pada 782 simbol berarti mengukur tapisnya, bukan kanalnya, persis
       kesalahan yang dikeluhkan R1.4, hanya berpindah tahap. Pembulatan ini
       many-to-one, jadi arahnya konservatif: H_min(f(X)) <= H_min(X) untuk f
       deterministik. Kalau alfabetnya tetap > 256 skenario tetap dilewati.
    """
    name = f"{side}_hcap_output.csv"
    r = H.rows(scen, name)
    H.need_cols(scen, name, r, [HCAP_COL])
    vals, nan = [], 0
    for i, row in enumerate(r):
        tok = (row[HCAP_COL] or "").strip()
        try:
            x = float(tok)
        except ValueError:
            raise H.Missing(f"[{scen}] {name} baris {i+2}: '{HCAP_COL}' bukan "
                            f"bilangan: {tok!r}")
        if x != x:      # NaN
            nan += 1
        else:
            vals.append(int(round(x)))
    if not vals:
        raise H.Missing(f"[{scen}] {name}: semua {nan} sampel NaN (semua blok "
                        f"H-CAP ber-state DROP), tidak ada sinyal untuk dinilai")
    return name, f"{HCAP_COL}@1dBm", vals, nan


def _one_input(scen, side, layer, scale, src, col, raw, excl, outdir):
    """Densify -> tulis .bin -> satu baris manifes."""
    try:
        v, alpha = densify(raw)
    except ValueError as e:
        raise H.Missing(f"[{scen}] {src} ({side}/{layer}): {e}")
    k = len(alpha)
    bps = max(1, math.ceil(math.log2(k)) if k > 1 else 1)
    tag = f"{layer}{scale}" if scale != "" else layer
    binp = f"{outdir}/{scen}_{side}_{tag}.bin"
    with open(binp, "wb") as f:
        f.write(bytes(v))
    return {
        "scenario": scen, "side": side, "layer": layer, "scale": scale,
        "source_csv": src, "symbol_column": col,
        "n_samples": len(v), "n_excluded": excl,
        "alphabet_min": alpha[0], "alphabet_max": alpha[-1],
        "alphabet_distinct": k,
        "alphabet_original": ";".join(str(x) for x in alpha[:32]),
        "remapped_to_dense": alpha != list(range(k)),
        "max_minentropy_bits_per_symbol": round(math.log2(k), 3) if k > 1 else 0.0,
        "bits_per_symbol": bps,
        "bin_path": os.path.relpath(binp, H.BASE),
        "noniid_sample_req_met": len(v) >= NONIID_MIN_SAMPLES,
        "shortfall_samples": max(0, NONIID_MIN_SAMPLES - len(v)),
        "cmd": f"{TOOL} -i -a {os.path.relpath(binp, H.BASE)} {bps}",
    }


def prep_90b(scen, outdir):
    out = []
    for side in ("alice", "bob"):
        src, col, raw, nan = read_hcap(scen, side)
        out.append(_one_input(scen, side, "hcap_rssi", "", src, col, raw, nan, outdir))
        for scale, path in H.ro_scales(scen, side).items():
            col, raw = read_symbols(scen, path)
            out.append(_one_input(scen, side, "rank_order", scale,
                                  os.path.basename(path), col, raw, 0, outdir))
    return out


# ── (A2) jalankan perkakas resmi & catat estimator pengikat ──────────────────
def tool_path():
    return shutil.which(TOOL) or (VENDORED_TOOL if os.access(VENDORED_TOOL, os.X_OK)
                                  else None)


def parse_90b(doc):
    """JSON ea_non_iid -> (H_assessed bit/simbol, nama estimator pengikat, jalur).
    Perkakas mengambil min(H_original, w * H_bitstring); H_original sendiri
    adalah min semua estimator jalur literal, H_bitstring min jalur bitstring.
    Yang mengikat = argmin pada jalur yang menang, jadi dicari dua tingkat."""
    tracks = {"literal": {}, "bitstring": {}}
    overall = None
    for tc in (doc.get("testCases") or []):
        name = tc.get("testCaseDesc")
        if name == "Overall":
            overall = tc
            continue
        for jkey, track in JSON_TRACK.items():
            if jkey in tc:
                tracks[track][name] = tc[jkey]
    if overall is None or "hAssessed" not in overall:
        return None, "", ""
    w = overall.get("dataWordSize", 1.0)
    cand = []
    if "hOriginal" in overall and tracks["literal"]:
        cand.append((overall["hOriginal"], "literal"))
    if "hBitstring" in overall and tracks["bitstring"]:
        cand.append((w * overall["hBitstring"], "bitstring"))
    if not cand:
        return overall["hAssessed"], "", ""
    _, track = min(cand)
    d = tracks[track]
    return overall["hAssessed"], min(d, key=d.get), track


def run_90b(man, exe):
    """Satu proses ea_non_iid per berkas .bin. Tidak ada estimator buatan
    sendiri di sini, angka apa pun di entropy_90b.csv datang dari exe."""
    out = []
    for m in man:
        binp = f"{H.BASE}/{m['bin_path']}"
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
            jp = tf.name
        rc, doc = "?", None
        try:
            try:
                p = subprocess.run([exe, "-i", "-a", "-o", jp, binp,
                                    str(m["bits_per_symbol"])],
                                   capture_output=True, text=True, timeout=1800)
                rc, txt = p.returncode, (p.stdout or "") + (p.stderr or "")
            except (OSError, subprocess.TimeoutExpired) as e:
                # satu berkas macet tidak boleh menghanguskan 257 hasil lain
                rc, txt = "?", f"ea_non_iid tidak selesai: {e}"
            # estimator yang dilewati/gagal ikut dicatat: pada n kecil hanya
            # sebagian dari sepuluh estimator yang benar-benar jalan.
            warn = "; ".join(sorted({ln.strip(" *\t")
                                     for ln in txt.splitlines()
                                     if "arning" in ln or "not enough" in ln
                                     or "failed" in ln or "tidak selesai" in ln}))
            try:
                with open(jp) as f:
                    doc = json.load(f)
            except (OSError, ValueError):
                doc = None
        finally:
            if os.path.exists(jp):
                os.unlink(jp)
        h, est, track = parse_90b(doc) if doc is not None else (None, "", "")
        if h is None and m["alphabet_distinct"] <= 1:
            # alfabet 1 simbol: perkakas menolak menilai. Itu H = 0, bukan hilang.
            h, warn = 0.0, (warn + "; " if warn else "") + "alfabet 1 simbol"
        elif h is None:
            warn = (warn + "; " if warn else "") + f"ea_non_iid rc={rc}, hasil tak terbaca"
        out.append({
            "scenario": m["scenario"], "side": m["side"], "layer": m["layer"],
            "scale": m["scale"], "n": m["n_samples"],
            "alphabet": m["alphabet_distinct"],
            # perkakas menulis "-0.000000" saat p_u ter-clamp ke 1 (mis. n=35,
            # mode 34/35); itu H = 0, bukan entropi negatif.
            "H_min_bits_per_symbol": "" if h is None else round(h, 4) + 0.0 or 0.0,
            "binding_estimator": est + (f" [{track}]" if track else ""),
            "estimator_type": EST_TYPE.get(est, ""),
            "tool_warnings": warn,
        })
    return out


# ── (B) anggaran bit per tahap ───────────────────────────────────────────────
def budget_one(scen):
    a_h = H.rows(scen, "alice_hcap_output.csv")
    b_h = H.rows(scen, "bob_hcap_output.csv")
    st  = H.rows(scen, "alice_hcap_statelog.csv")
    H.need_cols(scen, "alice_hcap_statelog.csv", st, ["state"])
    dec = H.rows(scen, "bob_decapsulation_results.csv")
    H.need_cols(scen, "bob_decapsulation_results.csv", dec, ["status"])
    mr = H.load_json(scen, "bob_mr_result.json")
    for k in ("n_samples", "scales_used", "ro_lengths", "etrcp_bits_count",
              "mr_bits_count", "combined_prepa_count", "key_hex"):
        if k not in mr:
            raise H.Missing(f"[{scen}] bob_mr_result.json kurang kunci '{k}'")

    kept = sum(1 for r in st if r["state"].strip().upper() != "DROP")
    recov = sum(1 for r in dec if r["status"].strip().upper() == "SUCCESS")

    # diturunkan dari artefak, lalu diadu dengan angka yang dilaporkan pipeline
    etrcp_derived = recov * PIN_BITS
    mr_derived    = len(mr["scales_used"]) * MR_BITS_PER_SCALE
    prepa_derived = etrcp_derived + mr_derived
    ro_total_bob  = sum(int(v) for v in mr["ro_lengths"].values())
    # panjang RO Alice dibaca dari dump-nya sendiri, bob_mr_result.json hanya
    # tahu sisi Bob, dan kedua sisi memang berbeda (N sampel tidak sama).
    try:
        ro_alice = {sc: len(read_symbols(scen, pth)[1])
                    for sc, pth in H.ro_scales(scen, "alice").items()}
    except H.Missing:
        ro_alice = {}

    ok = (etrcp_derived == mr["etrcp_bits_count"]
          and mr_derived == mr["mr_bits_count"]
          and prepa_derived == mr["combined_prepa_count"])
    return {
        "scenario":            scen,
        # RSSI mentah tidak ada di arsip, lihat laporan, ini harus diperbaiki
        "n_rssi_raw_alice":    "",
        "n_rssi_raw_bob":      "",
        "n_posthcap_alice":    len(a_h),
        "n_posthcap_bob":      len(b_h),
        "n_samples_mr_input_bob": mr["n_samples"],
        "hcap_blocks_total":   len(st),
        "hcap_blocks_kept":    kept,
        "l1_rounds_recovered": recov,
        "n_ro_symbols_alice":  sum(ro_alice.values()) if ro_alice else "",
        "ro_lengths_alice":    ";".join(f"{k}:{v}" for k, v in sorted(ro_alice.items())),
        "n_ro_symbols_bob":    ro_total_bob,
        "ro_lengths_bob":      ";".join(f"{k}:{v}" for k, v in
                                        sorted(mr["ro_lengths"].items(),
                                               key=lambda kv: int(kv[0]))),
        "P_bits_etrcp":        mr["etrcp_bits_count"],
        "mr_bits":             mr["mr_bits_count"],
        "K_pool_bits_pre_pa":  mr["combined_prepa_count"],
        "overhead_bits":       mr.get("overhead_bits", ""),
        "key_bits":            len(mr["key_hex"]) * 4,
        "derivation_consistent": ok,
    }


BFIELDS = ["scenario", "n_rssi_raw_alice", "n_rssi_raw_bob", "n_posthcap_alice",
           "n_posthcap_bob", "n_samples_mr_input_bob", "hcap_blocks_total",
           "hcap_blocks_kept", "l1_rounds_recovered",
           "n_ro_symbols_alice", "ro_lengths_alice",
           "n_ro_symbols_bob", "ro_lengths_bob",
           "P_bits_etrcp", "mr_bits", "K_pool_bits_pre_pa",
           "overhead_bits", "key_bits", "derivation_consistent"]
MFIELDS = ["scenario", "side", "layer", "scale", "source_csv", "symbol_column",
           "n_samples", "n_excluded",
           "alphabet_min", "alphabet_max", "alphabet_distinct", "alphabet_original",
           "remapped_to_dense", "max_minentropy_bits_per_symbol", "bits_per_symbol",
           "bin_path", "noniid_sample_req_met", "shortfall_samples", "cmd"]
def scenario_class(scen):
    """'eve' untuk skenario penyadap, 'sah' untuk link legitimate.

    Wajib ada di keluaran. Kanal Eve terdekorelasi menurut rancangan, jadi
    menggabungkannya ke satu median berarti mengukur dua populasi berbeda
    sebagai satu. Tanpa kolom ini, siapa pun yang mengagregasi CSV ini akan
    mengulang kesalahan yang sama: median gabungan MENAIKKAN skala mati
    (skala 128: 0,0020 sah menjadi 0,0732 gabungan) dan MENURUNKAN skala
    produktif (RSSI pasca-H-CAP: 0,8427 sah menjadi 0,6806 gabungan)."""
    return "eve" if "EVE" in scen.upper() else "sah"


EFIELDS = ["scenario", "scenario_class", "side", "layer", "scale", "n", "alphabet",
           "H_min_bits_per_symbol", "binding_estimator", "estimator_type",
           "tool_warnings"]


def _summary_per_class(est):
    """Median dipisah sah dan eve. Angka yang dikutip di paper HARUS yang sah."""
    import statistics as _st
    g = collections.defaultdict(list)
    for r in est:
        h = r.get("H_min_bits_per_symbol")
        if h in (None, ""):
            continue
        g[(r["layer"], str(r["scale"]), r["scenario_class"])].append(float(h))
    print("\n=== Median min-entropy, DIPISAH per kelas skenario ===")
    print("  Angka untuk paper adalah kolom 'sah'. Kolom 'eve' hanya pembanding;")
    print("  kanal Eve terdekorelasi menurut rancangan, bukan populasi yang sama.")
    print(f"  {'lapisan':<12}{'skala':>6}{'n sah':>7}{'H sah':>9}{'n eve':>7}{'H eve':>9}")
    keys = sorted({(k[0], k[1]) for k in g},
                  key=lambda t: (t[0], int(t[1]) if t[1].isdigit() else 0))
    for layer, scale in keys:
        a = g.get((layer, scale, "sah"), [])
        b = g.get((layer, scale, "eve"), [])
        ha = f"{_st.median(a):.4f}" if a else "-"
        hb = f"{_st.median(b):.4f}" if b else "-"
        print(f"  {layer:<12}{scale:>6}{len(a):>7}{ha:>9}{len(b):>7}{hb:>9}")


def main():
    scens = H.scenarios()
    outdir = f"{H.OUT}/90b_input"
    os.makedirs(outdir, exist_ok=True)

    man, skip_a = H.run(lambda s: prep_90b(s, outdir), "compute_entropy/90B", scens)
    bud, skip_b = H.run(budget_one, "compute_entropy/budget", scens)

    if man:
        H.write_csv(f"{H.OUT}/90b_manifest.csv", man, MFIELDS)
        pooled = collections.Counter()
        for m in man:
            pooled[(m["side"], m["layer"], m["scale"])] += m["n_samples"]
        print("\n=== Bahan SP 800-90B non-IID (R1.4/R1.8) ===")
        print(f"  {len(man)} berkas .bin ditulis ke {os.path.relpath(outdir, H.BASE)}/")
        print("  total sampel per (sisi, lapisan, skala) digabung semua skenario:")
        for (side, layer, scale), n in sorted(pooled.items(), key=lambda kv: str(kv[0])):
            gap = NONIID_MIN_SAMPLES - n
            mark = "CUKUP" if gap <= 0 else f"KURANG {gap:,}"
            print(f"    {side:<6} {layer:<11}{str(scale):<5} n={n:>10,}   {mark}")
        thin = [m for m in man if m["alphabet_distinct"] <= 8]
        if thin:
            print(f"\n  !!! {len(thin)}/{len(man)} berkas beralfabet <= 8 simbol. "
                  f"Batas atas min-entropy = log2(k) bit/simbol, lihat kolom "
                  f"max_minentropy_bits_per_symbol; skala 64 hanya 2 simbol = 1 bit.")
        short = [m for m in man if not m["noniid_sample_req_met"]]
        if short:
            print(f"\n  !!! {len(short)}/{len(man)} berkas di bawah "
                  f"{NONIID_MIN_SAMPLES:,} sampel yang diwajibkan SP 800-90B "
                  f"untuk jalur non-IID. Taksiran min-entropy dari berkas segitu "
                  f"TIDAK boleh disebut hasil 800-90B.")

    have = tool_path()
    print(f"\n=== Perkakas 800-90B ===")
    if have and man:
        print(f"  {TOOL}: {have}\n  menjalankan {len(man)} berkas ...")
        est = run_90b(man, have)
        for r in est:
            r["scenario_class"] = scenario_class(r["scenario"])
        H.write_csv(f"{H.OUT}/entropy_90b.csv", est, EFIELDS)
        _summary_per_class(est)
        print(f"\n  {'skenario':<14}{'sisi':<7}{'lapisan':<11}{'skala':>6}"
              f"{'n':>7}{'k':>5}{'H(bit/simbol)':>15}  estimator pengikat")
        for r in est:
            print(f"  {r['scenario']:<14}{r['side']:<7}{r['layer']:<11}"
                  f"{str(r['scale']):>6}{r['n']:>7}{r['alphabet']:>5}"
                  f"{str(r['H_min_bits_per_symbol']):>15}  "
                  f"{r['binding_estimator']} ({r['estimator_type'] or '-'})")
        starved = [r for r in est if "multiMCW" in r["tool_warnings"]]
        blind = [r for r in est if r["estimator_type"] == "bound"
                 and "multiMCW" in r["tool_warnings"]]
        nores = [r for r in est if r["H_min_bits_per_symbol"] == ""]
        print(f"\n  {sum(1 for r in est if r['estimator_type'] == 'predictor')}"
              f"/{len(est)} angka diikat estimator PREDICTOR, di baris itu "
              f"prediktor justru BERHASIL menemukan struktur, jadi angkanya "
              f"kredibel.")
        if blind:
            print(f"  !!! {len(blind)}/{len(est)} angka diikat estimator BOUND "
                  f"padahal sebagian prediktor tidak sempat jalan ({len(starved)} "
                  f"baris n<=4096 -> multiMCW dilewati). Estimator bound hanya "
                  f"melihat pengulangan simbol; struktur autokorelasi deret waktu "
                  f"adalah tugas prediktor. Kalau prediktornya kelaparan, struktur "
                  f"itu bisa lolos dari SEPULUH-duanya dan H jadi TERLALU TINGGI. "
                  f"Ini arah yang wajib diakui di paper, bukan yang sebaliknya.")
        if nores:
            print(f"  !!! {len(nores)}/{len(est)} berkas TIDAK menghasilkan angka "
                  f"sama sekali, lihat kolom tool_warnings di entropy_90b.csv.")
        print(f"\n  Semua n jauh di bawah {NONIID_MIN_SAMPLES:,}. Kalibrasi: pada n "
              f"sebesar ini perkakas menghukum bahkan CSPRNG sempurna, lihat "
              f"test_90b_pipeline.py untuk langit-langitnya.")
    elif have:
        print(f"  {TOOL}: {have}. Tidak ada berkas untuk dinilai.")
    else:
        print(f"  {TOOL} TIDAK terpasang di mesin ini. Skrip ini sengaja tidak "
              f"menaksir min-entropy sendiri.\n"
              f"  Pasang: git clone https://github.com/usnistgov/SP800-90B_EntropyAssessment\n"
              f"          cd SP800-90B_EntropyAssessment/cpp && make non_iid\n"
              f"  Perintah per berkas ada di kolom `cmd` pada hasil/90b_manifest.csv.")

    if bud:
        H.write_csv(f"{H.OUT}/entropy_budget.csv", bud, BFIELDS)
        print("\n=== Anggaran bit per tahap (cacah bit, BUKAN entropi) ===")
        print(f"  {'skenario':<18}{'pasca-HCAP A/B':>18}{'blok':>10}{'RO A/B':>10}"
              f"{'P_bits':>9}{'mr_bits':>9}{'K_pool':>9}{'kunci':>7}")
        for r in bud:
            print(f"  {r['scenario']:<18}"
                  f"{r['n_posthcap_alice']:>8}/{r['n_posthcap_bob']:<9}"
                  f"{r['hcap_blocks_kept']:>4}/{r['hcap_blocks_total']:<5}"
                  f"{str(r['n_ro_symbols_alice']) + '/' + str(r['n_ro_symbols_bob']):>10}"
                  f"{r['P_bits_etrcp']:>9}"
                  f"{r['mr_bits']:>9}{r['K_pool_bits_pre_pa']:>9}{r['key_bits']:>7}")
        bad = [r["scenario"] for r in bud if not r["derivation_consistent"]]
        if bad:
            print(f"\n  !!! angka turunan != angka yang dilaporkan bob_mr_result.json "
                  f"di {bad}. Jangan kutip sebelum ini dijelaskan.")
        print("\n  n_rssi_raw_* KOSONG: arsip panen hanya memuat files/output, "
              "sedangkan CSV RSSI mentah ada di files/<dataset>/. Kolom itu tidak "
              "bisa diisi tanpa perubahan pipeline, lihat laporan.")
    return 1 if (skip_a or skip_b) else 0


if __name__ == "__main__":
    sys.exit(main())
