#!/usr/bin/env python3
"""E35: apa yang menentukan rank ordering pada kondisi ON.

Read-only terhadap files/ dan hasil/harvest/. Menulis hanya hasil/e35/.

Butir 1  RO pra-pengali (fitur blok H-CAP mentah) lawan pasca-pengali (kode hidup), 514 ronde sah.
Butir 2  Pembalikan urutan per pasangan bin, dikelaskan: seri / dekat / jelas berbeda (pra-pengali).
Butir 3  Penyerang KONSTANTA-SAJA: RO dari level x u_b, tanpa sampel kanal. Jarak Cayley (petunjuk)
         dan DEKAPSULASI (jawaban): bob_decapsulate + safety_net persis Bob, lawan payload Alice.
         Kontrol: penyerang IDENTITAS (RO = (0..M-1), tanpa konstanta, tanpa kanal).
Butir 4  Sesi Eve: penyerang yang sama lawan payload Alice di 11 sesi Eve; irisan dengan ronde
         yang Eve benar-benar pulihkan; d(RO_Eve) lawan d(RO_const); FE khusus.

Pemangkasan yang sah: safety_net menerapkan paling banyak dua transposisi, dan jarak Cayley
adalah cacah transposisi minimum, jadi ronde dengan d >= 3 tidak mungkin dipulihkan; pencarian
hanya dijalankan pada d <= 2 (kurva M4: 0/269 pada d >= 3). Ronde d >= 3 dicatat 'exhausted*'.

SALINAN HOLD-OUT (29 Sep 2026). Perubahan terhadap e35_penentu_ro.py HANYA: direktori panen
(hasil/holdout_20260929/orig/harvest), direktori keluaran (hasil/holdout_20260929/e35_holdout), dan daftar
sesi SESS/EVE (HO_*; profil HO_A* aulia, lainnya mita, CONFIG_FROZEN.md §1). Label: A1-A3, B1-B4 outdoor;
C=HO_LAB1, D=HO_KORIDOR, E=HO_NLOS1 indoor (fungsi camp() asli memakai huruf pertama label).
PERINGATAN: bagian 'SESI EVE' e35 memakai panen HO_EVE_* (kedua sisi trace Eve) = jebakan pengukuran;
uji Eve yang sah untuk mode orig ada di r52_eve_selaras_asli_holdout.py.
"""
import csv, sys, random, statistics as st
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import ablasi_dither_layer1 as X
from m4_kurva_recovery import cayley
A, B = X.A, X.B
BASE = X.BASE; HV = BASE / 'hasil' / 'holdout_20260929' / 'orig' / 'harvest'
A.HARVEST = HV; B.HARVEST = HV
OUT = BASE / 'hasil' / 'holdout_20260929' / 'e35_holdout'; OUT.mkdir(exist_ok=True)

SESS = [('A1','HO_A1','aulia'),('A2','HO_A2','aulia'),('A3','HO_A3','aulia'),
        ('B1','HO_B1','mita'),('B2','HO_B2','mita'),('B3','HO_B3','mita'),('B4','HO_B4','mita'),
        ('C','HO_LAB1','mita'),('D','HO_KORIDOR','mita'),('E','HO_NLOS1','mita')]
EVE = [('A1E','HO_EVE_A1','aulia'),('A2E','HO_EVE_A2','aulia'),('A3E','HO_EVE_A3','aulia'),
       ('B1E','HO_EVE_B1','mita'),('B2E','HO_EVE_B2','mita'),('B3E','HO_EVE_B3','mita'),('B4E','HO_EVE_B4','mita'),
       ('CE','HO_EVE_LAB1','mita'),('DE','HO_EVE_KORIDOR','mita'),('EE','HO_EVE_NLOS1','mita')]
GRID = (-16.0, -30.0, -40.0, -50.0, -60.0, -75.0)
camp = lambda lab: 'outdoor' if lab[0] in 'AB' else 'indoor'


def u_of(b, n):
    return np.random.RandomState(A.NP_CONST + b).uniform(0.5, 1.5, n)


def feats_from(signal, blocks, nb, mode, level=None):
    """mode: 'post' (blk*u), 'pre' (blk), 'const' (level*u), 'blockmean' (mean(blk)*u)."""
    fa, ft = [], []
    for b in blocks:
        blk = signal[b*A.BLOCK_SIZE: min((b+1)*A.BLOCK_SIZE, len(signal))]
        u = u_of(b, len(blk))
        if mode == 'post': x = blk*u
        elif mode == 'pre': x = blk
        elif mode == 'const': x = level*u
        else: x = float(np.mean(blk))*u
        a_, t_ = A.extract_hybrid_features(x, nb); fa += a_.tolist(); ft += t_.tolist()
    return np.array(fa), np.array(ft)


def attack(ro1, ro2, aq, tq, spin, hsh, tmax, d_hint):
    """Jalankan dekapsulasi persis Bob. d_hint = Cayley ke RO Alice; d>=3 tak mungkin (<=2 transposisi)."""
    if B.bob_decapsulate(ro1, ro2, spin, hsh)[1]:
        return 'direct', 0
    if d_hint >= 3:
        return 'exhausted*', 0
    found, attempts, reason = B.safety_net(ro1, ro2, aq, tq, spin, hsh, tmax)
    if found:
        return ('depth1' if reason.startswith('CORRECTED_DEPTH_1') else 'depth2'), attempts
    return 'exhausted', attempts


def load_payload(scen):
    return list(csv.DictReader(open(HV/scen/'alice_public_payload.csv')))


def load_gt(scen):
    return list(csv.DictReader(open(HV/scen/'alice_groundtruth_PINs.csv')))


def load_decap(scen):
    return list(csv.DictReader(open(HV/scen/'bob_decapsulation_results.csv')))


def ok_reason(r):
    return r == 'HASH_VERIFIED' or r.startswith('CORRECTED')


def pair_classes(amp_pre, aq_pre, aq_post, quantum):
    """Kelaskan pasangan bin menurut pra-pengali; hitung diskordansi urutan pra lawan pasca."""
    n = len(aq_pre); res = Counter()
    for i in range(n):
        for j in range(i+1, n):
            if aq_pre[i] == aq_pre[j]:
                res[('seri', 'n')] += 1   # urutan pra sewenang-wenang; pembalikan tak bermakna
                continue
            cls = 'dekat' if abs(amp_pre[i] - amp_pre[j]) < quantum else 'jelas'
            spre = np.sign(aq_pre[i] - aq_pre[j]); spost = np.sign(aq_post[i] - aq_post[j])
            res[(cls, 'n')] += 1
            if spost == 0:
                res[(cls, 'post_seri')] += 1
            elif spost != spre:
                res[(cls, 'balik')] += 1
    return res


def run_sessions(sess_list, tag):
    rows = []; pairs = Counter(); mech = defaultdict(list)
    for label, scen, prof, *_ in sess_list:
        p = B.PROFILES[prof]; nb = p['NUM_BINS']; tmax = p['TMAX']
        sigA = A.load_signal(scen); pay = load_payload(scen); gt = load_gt(scen); dec = load_decap(scen)
        r_on, usable_on = X.alice_rounds(scen, nb, True); r_off, usable_off = X.alice_rounds(scen, nb, False)
        assert len(r_on) == len(pay) == len(gt) == len(dec) == len(r_off), (label, len(r_on), len(pay), len(gt), len(dec))
        # gerbang: RO Alice + payload
        for r, g, pr in zip(r_on, gt, pay):
            assert [int(x) for x in g['RO1'].split(',')] == r['ro1'].tolist() and [int(x) for x in g['RO2'].split(',')] == r['ro2'].tolist(), (label, 'RO')
            m, h = X.encapsulate(g['original_PIN_binary'], r['ro1'], r['ro2'])
            assert m == pr['masked_PIN_binary'] and h == pr['hash_ascon'], (label, 'payload')
        sigB = B.load_signal(scen, 'bob'); stB = B.load_states(scen, 'bob')
        lvl_sess = float(np.nanmean(sigA))
        for k, (r, ro, pr, d) in enumerate(zip(r_on, r_off, pay, dec)):
            assert r['blocks'] == ro['blocks']
            spin, hsh = pr['masked_PIN_binary'], pr['hash_ascon']
            ro1, ro2 = list(r['ro1']), list(r['ro2'])
            row = dict(S=label, round=k, block_idx=d['block_idx'], blocks=f"{r['blocks'][0]}-{r['blocks'][-1]}",
                       bob_reason=d['reason'], bob_ok=int(ok_reason(d['reason'])))
            # --- butir 1/2: pra lawan pasca
            fa_pre, ft_pre = feats_from(sigA, r['blocks'], nb, 'pre'); fa_post, ft_post = feats_from(sigA, r['blocks'], nb, 'post')
            p1, p2, aq_pre, tq_pre = B.generate_dual_ro(fa_pre, ft_pre, p); q1, q2, aq_post, tq_post = B.generate_dual_ro(fa_post, ft_post, p)
            assert list(q1) == ro1 and list(q2) == ro2
            row['d_pre_post'] = cayley(list(p1), ro1) + cayley(list(p2), ro2)
            row['pre_eq_post'] = int(list(p1) == ro1 and list(p2) == ro2)
            row['pre_identity'] = int(list(p1) == list(range(len(ro1))) and list(p2) == list(range(len(ro2))))
            row['post_identity'] = int(ro1 == list(range(len(ro1))) and ro2 == list(range(len(ro2))))
            for key, cnt in pair_classes(fa_pre, aq_pre, aq_post, p['AMP_QUANTUM']).items(): pairs[('amp', camp(label)) + key] += cnt
            for key, cnt in pair_classes(ft_pre, tq_pre, tq_post, p['TV_QUANTUM']).items(): pairs[('tv', camp(label)) + key] += cnt
            # mekanisme: suku pengali lawan suku kanal per bin
            fu, _ = feats_from(sigA, r['blocks'], nb, 'const', abs(lvl_sess)); mech[camp(label)+'_u'] += fu.tolist(); mech[camp(label)+'_ch'] += fa_pre.tolist()
            fixed = 0; tot = 0
            for i in range(len(fu)):
                for j in range(i+1, len(fu)):
                    tot += 1; fixed += int(abs(fu[i]-fu[j]) > 2*max(fa_pre[i], fa_pre[j]))
            mech[camp(label)+'_fixed'].append((fixed, tot))
            # --- butir 3: penyerang
            attackers = {'identitas': None, 'const_-50': ('const', -50.0), 'const_sesi': ('const', lvl_sess), 'const_blok': ('blockmean', None)}
            for lv in GRID: attackers[f'grid_{int(lv)}'] = ('const', lv)
            for name, spec in attackers.items():
                if spec is None:
                    c1 = np.arange(len(ro1)); c2 = np.arange(len(ro2)); aq = np.zeros(len(ro1)); tq = np.zeros(len(ro2))
                else:
                    fc, fct = feats_from(sigA, r['blocks'], nb, spec[0], spec[1]); c1, c2, aq, tq = B.generate_dual_ro(fc, fct, p)
                dd = cayley(list(c1), ro1) + cayley(list(c2), ro2)
                kind, att = attack(c1, c2, aq, tq, spin, hsh, tmax, dd)
                row[f'd_{name}'] = dd; row[f'ok_{name}'] = int(kind in ('direct', 'depth1', 'depth2')); row[f'kind_{name}'] = kind
            row['d_grid_min'] = min(row[f'd_grid_{int(lv)}'] for lv in GRID); row['ok_grid_any'] = int(any(row[f'ok_grid_{int(lv)}'] for lv in GRID))
            # --- RO penerima sebenarnya (Bob / Eve) dari trace sendiri, untuk pembanding jarak
            kind, att, rb1, rb2 = X.bob_round(scen, r['blocks'], spin, hsh, prof, True, sigB, stB)
            row['rx_kind'] = kind; row['d_rx'] = '' if rb1 is None else cayley(list(rb1), ro1) + cayley(list(rb2), ro2)
            rows.append(row)
        print(f"  {tag} {label} selesai ({len(r_on)} ronde)", flush=True)
    return rows, pairs, mech


def summarize(rows, pairs, mech, tag, fh):
    P = lambda *a: print(*a, file=fh)
    P(f"\n{'='*90}\n{tag}\n{'='*90}")
    groups = [('outdoor', [r for r in rows if camp(r['S']) == 'outdoor']), ('indoor', [r for r in rows if camp(r['S']) == 'indoor']), ('all', rows)]
    P("\n[butir 1] RO pra-pengali lawan pasca-pengali (ronde Alice)")
    for g, sub in groups:
        n = len(sub); ds = [r['d_pre_post'] for r in sub]
        P(f"  {g:<8} n={n:<4} identik {sum(r['pre_eq_post'] for r in sub)} ({100*sum(r['pre_eq_post'] for r in sub)/n:.1f}%)  pra=identitas {sum(r['pre_identity'] for r in sub)}  pasca=identitas {sum(r['post_identity'] for r in sub)}  Cayley median {st.median(ds)} mean {st.mean(ds):.2f}  d<=1 {sum(d<=1 for d in ds)}  d=2 {sum(d==2 for d in ds)}  d>=3 {sum(d>=3 for d in ds)}")
    P("\n[butir 2] pasangan bin, kelas menurut pra-pengali; 'balik' = urutan pasca berlawanan dengan pra; 'post_seri' = pasca menjadi seri")
    for feat in ('amp', 'tv'):
        for g in ('outdoor', 'indoor'):
            line = f"  {feat:<4}{g:<8}"
            for cls in ('seri', 'dekat', 'jelas'):
                n = pairs[(feat, g, cls, 'n')]; b = pairs[(feat, g, cls, 'balik')]; ps = pairs[(feat, g, cls, 'post_seri')]
                line += f" {cls}: n={n:<5} balik={b:<4}({100*b/n if n else 0:4.1f}%) post_seri={ps:<4}|"
            P(line)
    P("\n[mekanisme] fitur amplitudo: suku pengali |level|*range(u) lawan suku kanal (range blok mentah), per bin; 'urutan ditetapkan u saja' = |dU_ij| > 2*max(kanal_i, kanal_j)")
    for g in ('outdoor', 'indoor'):
        fu = mech[g+'_u']; fc = mech[g+'_ch']; fx = mech[g+'_fixed']
        if fu: P(f"  {g:<8} rerata suku pengali {st.mean(fu):.2f}  rerata suku kanal {st.mean(fc):.2f}  rasio {st.mean(fu)/st.mean(fc):.1f}x  pasangan ditetapkan u saja {sum(a for a,_ in fx)}/{sum(b for _,b in fx)} ({100*sum(a for a,_ in fx)/sum(b for _,b in fx):.1f}%)")
    rnd = [cayley(random.sample(range(8), 8), list(range(8))) + cayley(random.sample(range(8), 8), list(range(8))) for _ in range(10000)]
    P(f"\n[acuan acak] dua permutasi n=8, 10^4 sampel: mean {st.mean(rnd):.2f}, P(d<=1) {100*sum(d<=1 for d in rnd)/len(rnd):.2f}%, P(d<=2) {100*sum(d<=2 for d in rnd)/len(rnd):.2f}%  (analitik 2(8-H8)=10.56)")
    P("\n[butir 3] penyerang tanpa kanal: JARAK (petunjuk) dan DEKAPSULASI (jawaban). M_rx = penerima sebenarnya (Bob / Eve) dari harvest")
    names = ['identitas', 'const_-50', 'const_sesi', 'const_blok'] + [f'grid_{int(l)}' for l in GRID]
    for g, sub in groups:
        n = len(sub); P(f"  -- {g} n={n}, M_rx={sum(r['bob_ok'] for r in sub)}")
        for nm in names + ['grid_any']:
            if nm == 'grid_any':
                ok = sum(r['ok_grid_any'] for r in sub); ds = [r['d_grid_min'] for r in sub]
            else:
                ok = sum(r[f'ok_{nm}'] for r in sub); ds = [r[f'd_{nm}'] for r in sub]
            both = sum(1 for r in sub if r['bob_ok'] and (r['ok_grid_any'] if nm == 'grid_any' else r[f'ok_{nm}']))
            P(f"     {nm:<11} d mean {st.mean(ds):5.2f} median {st.median(ds):3}  d<=1 {sum(d<=1 for d in ds):4} ({100*sum(d<=1 for d in ds)/n:4.1f}%)  d=2 {sum(d==2 for d in ds):4}  | M_const {ok:4} ({100*ok/n:4.1f}%)  irisan dgn M_rx {both}")
    P("\n[per sesi] M_rx | M_identitas | M_const-50 | M_const_sesi | M_grid_any  (irisan dgn M_rx dalam kurung)")
    order = [x[0] for x in (SESS + EVE)]
    for lab in sorted(set(r['S'] for r in rows), key=order.index):
        sub = [r for r in rows if r['S'] == lab]
        f = lambda key: f"{sum(r[key] for r in sub)}({sum(1 for r in sub if r['bob_ok'] and r[key])})"
        P(f"  {lab:<4} R={len(sub):<4} M_rx={sum(r['bob_ok'] for r in sub):<4} identitas={f('ok_identitas'):<8} const-50={f('ok_const_-50'):<8} const_sesi={f('ok_const_sesi'):<8} grid_any={f('ok_grid_any'):<8}")
    P("\n[butir 4 / pembanding] jarak RO penerima sebenarnya (trace sendiri x u) lawan konstanta-saja, pada ronde yang bloknya tersedia")
    for g, sub in groups:
        s2 = [r for r in sub if r['d_rx'] != '']
        if not s2: continue
        P(f"  {g:<8} n={len(s2)} d_rx mean {st.mean(r['d_rx'] for r in s2):.2f}  d_const-50 mean {st.mean(r['d_const_-50'] for r in s2):.2f}  d_grid_min mean {st.mean(r['d_grid_min'] for r in s2):.2f}  ronde konstanta lebih dekat dari penerima {sum(1 for r in s2 if r['d_const_-50'] < r['d_rx'])}  sama {sum(1 for r in s2 if r['d_const_-50'] == r['d_rx'])}  penerima lebih dekat {sum(1 for r in s2 if r['d_const_-50'] > r['d_rx'])}")


def main():
    random.seed(1)
    with open(OUT/'keluaran.txt', 'w') as fh:
        for tag, sl in (('SESI SAH (penerima = Bob)', SESS), ('SESI EVE (penerima = Eve)', EVE)):
            rows, pairs, mech = run_sessions(sl, tag)
            fn = OUT/('legit_rounds.csv' if sl is SESS else 'eve_rounds.csv')
            with open(fn, 'w', newline='') as f2:
                w = csv.DictWriter(f2, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
            summarize(rows, pairs, mech, tag, fh); fh.flush()
            if sl is EVE:
                ev = [r for r in rows if r['bob_ok']]
                print(f"\n[butir 4] {len(ev)} ronde yang Eve pulihkan: dipulihkan juga oleh identitas {sum(r['ok_identitas'] for r in ev)}, const-50 {sum(r['ok_const_-50'] for r in ev)}, const_sesi {sum(r['ok_const_sesi'] for r in ev)}, grid_any {sum(r['ok_grid_any'] for r in ev)}; per sesi: {dict(Counter(r['S'] for r in ev))}", file=fh)
                fe = [r for r in rows if r['S'] == 'FE']
                print(f"  FE: R={len(fe)} Eve={sum(r['bob_ok'] for r in fe)} identitas={sum(r['ok_identitas'] for r in fe)} const-50={sum(r['ok_const_-50'] for r in fe)} const_sesi={sum(r['ok_const_sesi'] for r in fe)} grid_any={sum(r['ok_grid_any'] for r in fe)}; ronde Eve yang TIDAK dipulihkan penyerang tanpa kanal mana pun: {sum(1 for r in fe if r['bob_ok'] and not r['ok_grid_any'] and not r['ok_const_sesi'] and not r['ok_identitas'] and not r['ok_const_blok'])}", file=fh)
    print('selesai ->', OUT)


if __name__ == '__main__':
    main()
