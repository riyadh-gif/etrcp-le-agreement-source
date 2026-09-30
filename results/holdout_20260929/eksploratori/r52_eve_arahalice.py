# EKSPLORATORI (tidak dipraregistrasi): Eve memakai trace arah-ALICE (eve_alice.csv -> alice_hcap_output.csv
# panen HO_EVE_*), bukan arah-Bob seperti prosedur baku. Selain baris itu dan path HERE, identik dengan sumbernya.
#!/usr/bin/env python3
"""R52 - uji Eve SELARAS untuk konfigurasi ASLI (bukan mean/bin-32).

Latar. Skenario `*_EVE_*` di run_pipeline_mr.py mengisi KEDUA sisi pipeline dengan
trace Eve, jadi "Match"/"fail-stop" pada run itu mengukur Eve-lawan-Eve, bukan
Eve-lawan-Alice (lihat bagian4_eve_rinci.py). Uji yang benar sudah pernah
dijalankan, tapi hanya untuk konfigurasi mean/bin-32.

Skrip ini menjalankan uji yang sama untuk konfigurasi asli, sebelas sesi:
  RO Eve dihitung dari trace Eve pada blok yang Alice umumkan, lewat jalur asli
  (noise_perturbation -> extract_hybrid_features -> generate_dual_ro), lalu
  didekapsulasi lawan komitmen Alice sesi sah dengan TMAX profil sesi -- persis
  seperti Bob. Sumber data: hasil/harvest.prev (94 ronde outdoor + 420 indoor).

Pakai: python3 analisis/r52_eve_selaras_asli.py

SALINAN HOLD-OUT (29 Sep 2026). Perubahan terhadap r52_eve_selaras_asli.py HANYA: direktori panen
(hasil/holdout_20260929/orig/harvest), daftar sesi SESS (HO_*; profil HO_A* aulia, lainnya mita,
CONFIG_FROZEN.md §1), pemetaan nama Eve HO_X -> HO_EVE_X, dan keluaran tambahan JSON per ronde
(env HOLDOUT_JSON: ok_bob, ok_eve, jarak Cayley d_eve yang SUDAH dihitung skrip asli) tanpa mengubah perhitungan.
"""
import csv, json, os, sys
import numpy as np
HERE='<ALICE_BASE>/analisis'; ROOT=os.path.dirname(HERE)
sys.path.insert(0,ROOT); sys.path.insert(0,HERE)
import ETRCP_LE_Alice as A
import m4_gerbang_bob as B
from m4_kurva_recovery import cayley

H=os.path.join(ROOT,'hasil','holdout_20260929','orig','harvest')
SESS=[('A1','HO_A1','aulia'),('A2','HO_A2','aulia'),('A3','HO_A3','aulia'),
      ('B1','HO_B1','mita'),('B2','HO_B2','mita'),('B3','HO_B3','mita'),('B4','HO_B4','mita'),
      ('C','HO_LAB1','mita'),('D','HO_KORIDOR','mita'),('E','HO_NLOS1','mita')]
ID=list(range(8))

def rows(p):
    with open(p) as f: return list(csv.DictReader(f))

def eve_name(s):
    return s.replace('HO_','HO_EVE_')

def ro_from_signal(sig, blks, prof):
    """Jalur fitur ASLI: dither publik per blok, lalu dA/TV per bin."""
    p=B.PROFILES[prof]; acc_a, acc_t = [], []
    for b in blks:
        blk=sig[b*B.BLOCK_SIZE:min((b+1)*B.BLOCK_SIZE,len(sig))]
        if len(blk)==0 or np.any(np.isnan(blk)): return None
        a,t=B.extract_hybrid_features(B.noise_perturbation(blk,b), p['NUM_BINS'])
        if len(a)==0: return None
        acc_a.extend(a.tolist()); acc_t.extend(t.tolist())
    if not acc_a: return None
    r1,r2,aq,tq=B.generate_dual_ro(np.array(acc_a),np.array(acc_t),p)
    return np.array(r1),np.array(r2),aq,tq

def decap(ro1,ro2,aq,tq,spin,hsh,tmax,d):
    if B.bob_decapsulate(list(ro1),list(ro2),spin,hsh)[1]: return 'direct'
    if d>=3: return 'exhausted*'
    found,att,reason=B.safety_net(ro1,ro2,aq,tq,spin,hsh,tmax)
    if not found: return 'exhausted'
    return 'depth1' if reason.startswith('CORRECTED_DEPTH_1') else 'depth2'

print(f"{'sesi':<6}{'skenario':<12}{'R':>5}{'Bob':>5}{'Eve':>5}{'Eve∩Bob':>9}"
      f"{'id':>4}{'Eve_id':>7}  catatan")
print("-"*72)
T=dict(R=0,bob=0,eve=0,both=0,idt=0,eve_id=0); per_camp={}; DUMP={}
for lbl,scen,prof in SESS:
    d=os.path.join(H,scen); ed=os.path.join(H,eve_name(scen))
    if not os.path.isdir(d): print(f"{lbl:<6}{scen:<12}  panen tak ada"); continue
    esig=A.load_hcap_signal(os.path.join(ed,'alice_hcap_output.csv')) if os.path.isdir(ed) else None
    gt={r['block_idx']:r for r in rows(os.path.join(d,'alice_groundtruth_PINs.csv'))}
    bob={r['block_idx']:r['reason'] for r in rows(os.path.join(d,'bob_decapsulation_results.csv'))}
    tmax=B.PROFILES[prof]['TMAX']
    R=nb=ne=nboth=nid=neid=0; miss=0; DUMP[scen]=[]
    for p in rows(os.path.join(d,'alice_public_payload.csv')):
        k=p['block_idx']; g=gt[k]; R+=1
        ro1=[int(x) for x in g['RO1'].split(',')]; ro2=[int(x) for x in g['RO2'].split(',')]
        is_id=(ro1==ID and ro2==ID); nid+=is_id
        rs=bob.get(k,'-'); ok_bob=rs=='HASH_VERIFIED' or rs.startswith('CORRECTED'); nb+=ok_bob
        ok_eve=False; dd=None
        if esig is not None:
            blks=[int(x) for x in p['valid_block_indices'].split(',')]
            if len(esig)>=(max(blks)+1)*B.BLOCK_SIZE:
                got=ro_from_signal(esig,blks,prof)
                if got is not None:
                    r1,r2,aq,tq=got
                    dd=cayley(list(r1),ro1)+cayley(list(r2),ro2)
                    spin=p.get('masked_PIN_binary') or p['shuffled_PIN_binary']
                    ok_eve=decap(r1,r2,aq,tq,spin,p['hash_ascon'],tmax,dd) \
                           in ('direct','depth1','depth2')
                else: miss+=1
            else: miss+=1
        ne+=ok_eve; neid+=ok_eve and is_id; nboth+=ok_eve and ok_bob
        DUMP[scen].append(dict(block_idx=k,ok_bob=bool(ok_bob),ok_eve=bool(ok_eve),d_eve=dd,is_id=bool(is_id)))
    note=f"{miss} blok Eve tak terpakai" if miss else ""
    print(f"{lbl:<6}{scen:<12}{R:>5}{nb:>5}{ne:>5}{nboth:>9}{nid:>4}{neid:>7}  {note}")
    camp='outdoor' if scen.startswith(('HO_A','HO_B')) else 'indoor'
    c=per_camp.setdefault(camp,dict(R=0,bob=0,eve=0,both=0,idt=0,eve_id=0))
    for kk,v in (('R',R),('bob',nb),('eve',ne),('both',nboth),('idt',nid),('eve_id',neid)):
        c[kk]+=v; T[kk]+=v
print("-"*72)
for camp in ('outdoor','indoor'):
    if camp in per_camp:
        c=per_camp[camp]
        print(f"{camp.upper():<18}R={c['R']}  Bob={c['bob']}  Eve={c['eve']}  "
              f"Eve∩Bob={c['both']}  ronde identitas={c['idt']}  Eve lewat identitas={c['eve_id']}")
print(f"{'TOTAL':<18}R={T['R']}  Bob={T['bob']}  Eve={T['eve']}  Eve∩Bob={T['both']}  "
      f"ronde identitas={T['idt']}  Eve lewat identitas={T['eve_id']}")
if os.environ.get('HOLDOUT_JSON'):
    json.dump(DUMP, open(os.environ['HOLDOUT_JSON'],'w'), indent=1)
