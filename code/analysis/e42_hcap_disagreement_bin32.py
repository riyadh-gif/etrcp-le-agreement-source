#!/usr/bin/env python3
"""R1.3 lanjutan: disagreement label H-CAP pada konfigurasi bin-32 (Seksi VIII).

Read-only. H-CAP sendiri tidak diubah oleh konfigurasi bin-32, jadi label per blok identik di
kedua konfigurasi; yang berubah adalah unit yang terdampak satu ketidaksepakatan. Skrip ini
mengukur keduanya: (a) disagreement per pasangan blok, penyebut sama seperti angka 0,2012 lama,
dan (b) eksposur per ronde di kedua konfigurasi, karena ronde bin-32 memuat beberapa blok.

Pakai: python3 analisis/e42_hcap_disagreement_bin32.py
"""
import csv, glob, os, sys
import numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); import analysis_root as _AR; ROOT=_AR.ROOT
sys.path.insert(0,ROOT); sys.path.insert(0,HERE)
from e40_hcap_static import hcap, load_raw, SESS, HARVEST, BLOCK, NAMES

def rounds_mean32(sta, stb, sig):
    """Pengelompokan mean32x seperti kode hidup: blok bukan DROP di Alice dan bukan DROP di Bob."""
    out=[]; acc=0; blocks=[]
    for b,st in enumerate(sta):
        if st==4 or b>=len(stb) or stb[b]==4: continue
        blk=sig[b*BLOCK:min((b+1)*BLOCK,len(sig))]
        if len(blk)==0 or np.any(np.isnan(blk)): continue
        acc+=len(blk); blocks.append(b)
        if acc>=256: out.append(list(blocks)); acc=0; blocks=[]
    return out

def rounds_live(sta, sig, nb):
    """Pengelompokan konfigurasi asli: akumulasi bin sampai 8, blok DROP Alice dilewati."""
    out=[]; nbin=0; blocks=[]
    for b,st in enumerate(sta):
        if st==4: continue
        blk=sig[b*BLOCK:min((b+1)*BLOCK,len(sig))]
        if len(blk)==0 or np.any(np.isnan(blk)): continue
        nbin+=nb; blocks.append(b)
        if nbin>=8: out.append(list(blocks)); nbin=0; blocks=[]
    return out

if __name__=='__main__':
    tot={'pair':0,'diff':0}
    per_camp={'outdoor':{'pair':0,'diff':0,'r32':0,'r32_hit':0,'rlive':0,'rlive_hit':0,'b32':0,'b32_diff':0},
              'indoor' :{'pair':0,'diff':0,'r32':0,'r32_hit':0,'rlive':0,'rlive_hit':0,'b32':0,'b32_diff':0}}
    print("per sesi: pasangan blok berlabel, beda label, ronde terdampak\n")
    for lab,(pa,pb,prof) in SESS.items():
        camp='outdoor' if lab[0] in 'AB' else 'indoor'
        nb=4 if prof=='aulia' else 8
        sa,sta=hcap(load_raw(pa),True); sb,stb=hcap(load_raw(pb),True)
        n=min(len(sta),len(stb))
        pair=n; diff=sum(1 for i in range(n) if sta[i]!=stb[i])
        r32=rounds_mean32(sta,stb,sa); rlive=rounds_live(sta,sa,nb)
        hit32=sum(1 for r in r32 if any(b<n and sta[b]!=stb[b] for b in r))
        hitlive=sum(1 for r in rlive if any(b<n and sta[b]!=stb[b] for b in r))
        b32=sum(len(r) for r in r32); b32d=sum(1 for r in r32 for b in r if b<n and sta[b]!=stb[b])
        c=per_camp[camp]
        c['pair']+=pair; c['diff']+=diff; c['r32']+=len(r32); c['r32_hit']+=hit32
        c['rlive']+=len(rlive); c['rlive_hit']+=hitlive; c['b32']+=b32; c['b32_diff']+=b32d
        print(f"  {lab:3} pasangan {pair:3} beda {diff:3} ({100*diff/pair:5.1f}%)  "
              f"ronde bin-32 {len(r32):2} terdampak {hit32:2}  |  ronde hidup {len(rlive):3} terdampak {hitlive:3}")
    print()
    for camp,c in per_camp.items():
        print(f"{camp:8} pasangan blok {c['pair']:3}  beda {c['diff']:3}  disagreement {c['diff']/c['pair']:.4f}")
        print(f"{'':8} blok di ronde bin-32 {c['b32']:3}, beda {c['b32_diff']:3} ({c['b32_diff']/c['b32'] if c['b32'] else 0:.4f})")
        print(f"{'':8} ronde bin-32 {c['r32']:2}, memuat >=1 blok beda: {c['r32_hit']:2} ({100*c['r32_hit']/c['r32'] if c['r32'] else 0:.0f}%)")
        print(f"{'':8} ronde konfigurasi asli {c['rlive']:3}, memuat >=1 blok beda: {c['rlive_hit']:3} ({100*c['rlive_hit']/c['rlive'] if c['rlive'] else 0:.0f}%)")
    P=sum(c['pair'] for c in per_camp.values()); D=sum(c['diff'] for c in per_camp.values())
    print(f"\nGABUNGAN pasangan {P} beda {D} disagreement {D/P:.4f}  (naskah lama: 134/666 = 0,2012)")
