#!/usr/bin/env python3
"""R55 - uji Eve SELARAS (pemotongan blok disamakan E35) konfigurasi ASLI, payload direkonstruksi pasca-P0.

Menggantikan R52/R53 yang ditarik: `hasil/harvest.prev` campuran vintage, lima
sesi memakai payload pra-mask sehingga dekapsulasi kode sekarang mustahil
berhasil di sana (nol struktural).

Perbaikan: payload dibangun ulang dari PIN tersimpan + RO Alice dengan kode
pasca-P0. Yang direkonstruksi hanya enkoding; PIN, rank order, dan hasil Bob
tetap dari run lapangan.

DUA GERBANG, dijalankan lewat jalur yang diuji:
  G1  RO asli Alice harus membuka payload rekonstruksi  -> wajib 100% per sesi
  G2  komitmen rekonstruksi harus sama dengan arsip     -> wajib 100% per sesi
Kalau salah satu gagal, sesi itu dibuang, bukan dilaporkan sebagai nol.

Pihak yang diadu pada komitmen yang sama:
  Bob      : dari bob_decapsulation_results.csv (hasil run sah)
  Eve      : RO dari trace Eve pada blok yang Alice umumkan
  konstan  : enam level dBm, tanpa kanal (kontrol silang lawan E35: 241 / irisan 103)
  identitas: RO = (0..7), tanpa masukan apa pun (kontrol silang E35: 3/514)
"""
import csv, os, sys
import numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT=_AR.ROOT
sys.path.insert(0,ROOT); sys.path.insert(0,HERE)
import ETRCP_LE_Alice as A
import m4_gerbang_bob as B
from m4_kurva_recovery import cayley
import ascon
H=os.path.join(ROOT,'hasil','harvest.prev')
GRID=(-16.0,-30.0,-40.0,-50.0,-60.0,-75.0)
SESS=[('A1','AULIA_S1','aulia'),('A2','AULIA_S2','aulia'),('A3','AULIA_S3','aulia'),
      ('B1','MITA_S1','mita'),('B2','MITA_S2','mita'),('B3','MITA_S3','mita'),
      ('B4','MITA_S4','mita'),('C','IN_LAB1','mita'),('D','IN_KORIDOR','mita'),
      ('E','IN_NLOS1','mita'),('F','IN_NLOS2','mita')]
ID8=list(range(8))
def rows(p):
    with open(p) as f: return list(csv.DictReader(f))
def evename(s):
    return s.replace('AULIA_','AULIA_EVE_').replace('MITA_','MITA_EVE_').replace('IN_','IN_EVE_')
def rebuild(pin, ro1, ro2):
    sb=B.ro_seed_bytes(ro1,ro2)
    pat=B.derive_shuffle_pattern(sb,B.PIN_LENGTH)
    shuf=''.join(pin[pat[i]] for i in range(B.PIN_LENGTH))
    return B.xor_bits(shuf,B.pin_mask(sb,B.PIN_LENGTH)), \
           ascon.hash(pin.encode(),variant='Ascon-Hash',hashlength=32).hex()
def ro_from(sig, blks, prof, ext=None):
    p=B.PROFILES[prof]; aa,tt=[],[]
    for b in blks:
        end=min((b+1)*B.BLOCK_SIZE, ext if ext else len(sig))
        if end>len(sig): return None
        blk=sig[b*B.BLOCK_SIZE:end]
        if len(blk)==0 or np.any(np.isnan(blk)): return None
        a,t=B.extract_hybrid_features(B.noise_perturbation(blk,b),p['NUM_BINS'])
        if len(a)==0: return None
        aa.extend(a.tolist()); tt.extend(t.tolist())
    if not aa: return None
    r1,r2,aq,tq=B.generate_dual_ro(np.array(aa),np.array(tt),p)
    return np.array(r1),np.array(r2),aq,tq
def hits(v,spin,hsh,tmax,ro1,ro2):
    r1,r2,aq,tq=v
    if B.bob_decapsulate(list(r1),list(r2),spin,hsh)[1]: return True
    if cayley(list(r1),ro1)+cayley(list(r2),ro2)>=3: return False
    return B.safety_net(r1,r2,aq,tq,spin,hsh,tmax)[0]

K=('R','bob','eve','konst','idt','eve_bob','eve_konst','eve_bob_konst','gap')
TOT={k:0 for k in K}; CAMP={}; PER=[]
for lbl,scen,prof in SESS:
    d=os.path.join(H,scen); ed=os.path.join(H,evename(scen))
    pay=rows(os.path.join(d,'alice_public_payload.csv'))
    gt={r['block_idx']:r for r in rows(os.path.join(d,'alice_groundtruth_PINs.csv'))}
    bobr={r['block_idx']:r['reason'] for r in rows(os.path.join(d,'bob_decapsulation_results.csv'))}
    tmax=B.PROFILES[prof]['TMAX']
    esig=A.load_hcap_signal(os.path.join(ed,'bob_hcap_output.csv')) if os.path.isdir(ed) else None
    asig=A.load_hcap_signal(os.path.join(d,'alice_hcap_output.csv')); ALEN=len(asig)
    # ---- gerbang ----
    g1=g2=0
    built={}
    for p in pay:
        g=gt[p['block_idx']]
        ro1=[int(x) for x in g['RO1'].split(',')]; ro2=[int(x) for x in g['RO2'].split(',')]
        m,c=rebuild(g['original_PIN_binary'],ro1,ro2)
        built[p['block_idx']]=(m,c,ro1,ro2)
        g2 += (c==p['hash_ascon'])
        g1 += B.bob_decapsulate(ro1,ro2,m,c)[1]
    if g1!=len(pay) or g2!=len(pay):
        print(f"  {lbl} {scen}: GERBANG GAGAL (G1 {g1}/{len(pay)}, G2 {g2}/{len(pay)}) - sesi dibuang")
        continue
    c=CAMP.setdefault('outdoor' if scen.startswith(('AULIA','MITA')) else 'indoor',{k:0 for k in K})
    s={k:0 for k in K}
    for p in pay:
        k=p['block_idx']; m,cm,ro1,ro2=built[k]; s['R']+=1
        rs=bobr.get(k,'-'); ok_bob=rs=='HASH_VERIFIED' or rs.startswith('CORRECTED'); s['bob']+=ok_bob
        blks=[int(x) for x in p['valid_block_indices'].split(',')]
        n=min((max(blks)+1)*B.BLOCK_SIZE, ALEN)
        s['idt'] += (ro1==ID8 and ro2==ID8)
        ok_eve=False
        if esig is not None and len(esig)>=n:
            v=ro_from(esig,blks,prof,ALEN)
            if v is not None: ok_eve=hits(v,m,cm,tmax,ro1,ro2)
            else: s['gap']+=1
        else: s['gap']+=1
        ok_k=False
        for L in GRID:
            v=ro_from(np.full(ALEN,L),blks,prof,ALEN)
            if v is not None and hits(v,m,cm,tmax,ro1,ro2): ok_k=True; break
        s['eve']+=ok_eve; s['konst']+=ok_k
        s['eve_bob']+=ok_eve and ok_bob
        s['eve_konst']+=ok_eve and ok_k
        s['eve_bob_konst']+=ok_eve and ok_bob and ok_k
    PER.append((lbl,scen,s))
    for kk in K: c[kk]+=s[kk]; TOT[kk]+=s[kk]

print(f"\n{'sesi':<5}{'skenario':<12}{'R':>5}{'Bob':>5}{'Eve':>5}{'konst':>7}{'E∩B':>6}{'E∩k':>6}{'E∩B∩k':>8}{'gap':>5}")
print("-"*70)
for lbl,scen,s in PER:
    print(f"{lbl:<5}{scen:<12}{s['R']:>5}{s['bob']:>5}{s['eve']:>5}{s['konst']:>7}"
          f"{s['eve_bob']:>6}{s['eve_konst']:>6}{s['eve_bob_konst']:>8}{s['gap']:>5}")
print("-"*70)
for nm in ('outdoor','indoor'):
    if nm in CAMP:
        c=CAMP[nm]
        print(f"{nm.upper():<17}{c['R']:>5}{c['bob']:>5}{c['eve']:>5}{c['konst']:>7}"
              f"{c['eve_bob']:>6}{c['eve_konst']:>6}{c['eve_bob_konst']:>8}{c['gap']:>5}")
print(f"{'TOTAL':<17}{TOT['R']:>5}{TOT['bob']:>5}{TOT['eve']:>5}{TOT['konst']:>7}"
      f"{TOT['eve_bob']:>6}{TOT['eve_konst']:>6}{TOT['eve_bob_konst']:>8}{TOT['gap']:>5}")
print(f"\nkontrol identitas RO Alice: {TOT['idt']}/{TOT['R']}   (E35: 3/514)")
print(f"kontrol silang konstan: {TOT['konst']} pulih, irisan Bob {TOT['eve_bob_konst']}+   (E35: 241 pulih, irisan 103)")
