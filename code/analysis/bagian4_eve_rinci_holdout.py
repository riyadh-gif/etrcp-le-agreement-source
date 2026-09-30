#!/usr/bin/env python3
"""Bagian 4: siapa memulihkan ronde apa di sesi indoor mean/bin-32.

PENTING. Skenario `IN_EVE_*` di `run_pipeline_mr.py:328-353` mengisi KEDUA sisi pipeline
dengan trace Eve (`*_eve_alice.csv` sebagai "Alice", `*_eve_bob.csv` sebagai "Bob"), sehingga
kolom Match / "KDR 0.0000% (MATCH)" pada run itu berarti dua trace Eve saling cocok
(`key_match = alice_key_hex == bob_key_hex`, `run_pipeline_mr.py:1681-1683`), BUKAN Eve
mencocokkan kunci Alice. Skrip ini menjalankan uji yang benar: RO Eve dihitung dari trace Eve
pada blok yang Alice umumkan, lalu didekapsulasi lawan komitmen Alice sesi sah, persis
seperti Bob. Keluaran: per ronde, siapa yang berhasil dan apakah ronde itu degenerasi.

Pakai: python3 analisis/bagian4_eve_rinci.py

SALINAN HOLD-OUT (29 Sep 2026). Perubahan terhadap bagian4_eve_rinci.py HANYA: direktori panen
(hasil/holdout_20260929/mean32x/harvest_sfx), pemetaan nama Eve HO_X -> HO_EVE_X, dan daftar sesi/profil
di __main__ (CONFIG_FROZEN.md §1: HO_A* aulia, lainnya mita).
"""
import csv, glob, os, sys
import numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT=_AR.ROOT
sys.path.insert(0,ROOT); sys.path.insert(0,HERE)
import ETRCP_LE_Alice as A, m4_gerbang_bob as B
from m4_kurva_recovery import cayley
H=os.path.join(ROOT,'hasil/holdout_20260929/mean32x/harvest_sfx'); ID=list(range(8))

def latest(pat):
    c=sorted(glob.glob(os.path.join(H,pat+'_*')));  return c[-1] if c else None

def run(pats, prof):
    tot=dict(R=0,M=0,idt=0,eve=0,eve_id=0)
    for pat in pats:
        d=latest(pat); ed=latest(pat.replace('HO_','HO_EVE_'))
        esig=A.load_hcap_signal(os.path.join(ed,'bob_hcap_output.csv')) if ed else None
        gt={r['block_idx']:r for r in csv.DictReader(open(os.path.join(d,'alice_groundtruth_PINs.csv')))}
        bob={r['block_idx']:r['reason'] for r in csv.DictReader(open(os.path.join(d,'bob_decapsulation_results.csv')))}
        tmax=B.PROFILES[prof]['TMAX']; det=[]; R=M=idt=eve=eve_id=0
        for p in csv.DictReader(open(os.path.join(d,'alice_public_payload.csv'))):
            k=p['block_idx']; g=gt[k]; R+=1
            ro1=[int(x) for x in g['RO1'].split(',')]; ro2=[int(x) for x in g['RO2'].split(',')]
            is_id=(ro1==ID and ro2==ID); idt+=is_id
            rs=bob.get(k,'-'); ok_bob=rs=='HASH_VERIFIED' or rs.startswith('CORRECTED'); M+=ok_bob
            blks=[int(x) for x in p['valid_block_indices'].split(',')]; ok_eve=False; dd=None
            if esig is not None and len(esig)>=(max(blks)+1)*A.BLOCK_SIZE:
                s=np.concatenate([esig[i*A.BLOCK_SIZE:(i+1)*A.BLOCK_SIZE] for i in blks])
                if not np.isnan(s).any():
                    amp,tv=A.mean32_features(s); r1,r2,aq,tq=A.generate_dual_ro(amp,tv)
                    dd=cayley(list(r1),ro1)+cayley(list(r2),ro2)
                    ok_eve=B.bob_decapsulate(list(r1),list(r2),p['masked_PIN_binary'],p['hash_ascon'])[1] or \
                           (dd<3 and B.safety_net(np.array(r1),np.array(r2),aq,tq,p['masked_PIN_binary'],p['hash_ascon'],tmax)[0])
            eve+=ok_eve; eve_id+=ok_eve and is_id
            if ok_bob or ok_eve:
                det.append(f"blok{k}(d_eve={dd},{'RO Alice identitas' if is_id else 'bukan identitas'},"
                           f"{'Bob' if ok_bob else ''}{'+' if ok_bob and ok_eve else ''}{'Eve' if ok_eve else ''})")
        print(f"{pat:14} R={R:2} M_Bob={M} RO_Alice_identitas={idt} Eve={eve} (dari ronde identitas: {eve_id})  "+' '.join(det))
        for k in ('R','M','idt','eve','eve_id'): tot[k]+= {'R':R,'M':M,'idt':idt,'eve':eve,'eve_id':eve_id}[k]
    print(f"  TOTAL R={tot['R']} M_Bob={tot['M']} identitas={tot['idt']} Eve={tot['eve']} (identitas {tot['eve_id']})\n")

if __name__=='__main__':
    print("INDOOR HOLD-OUT (profil mita)"); run(['HO_LAB1','HO_KORIDOR','HO_NLOS1'],'mita')
    print("OUTDOOR HOLD-OUT A (profil aulia)"); run(['HO_A1','HO_A2','HO_A3'],'aulia')
    print("OUTDOOR HOLD-OUT B (profil mita)"); run(['HO_B1','HO_B2','HO_B3','HO_B4'],'mita')
