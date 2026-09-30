#!/usr/bin/env python3
"""C6: angka untuk (1) tabel KGR gabungan 11 sesi, (2) tabel waktu eksekusi 5 metode x 2 kampanye,
(3) tabel matched-yield blok indoor. Read-only. Sumber:
  hasil/sweep_final_20260825.log      probing, exec, KGR per sesi ETRCP-LE (Tabel KGR & Tabel 21 naskah)
  hasil/harvest/<S>/bob_decapsulation_results.csv   M (ronde terpulihkan)
  hasil/baseline_paramiko.csv          empat baseline, kedua kampanye, kedua kondisi
"""
import csv, re, statistics as st
from pathlib import Path
import analysis_root as _AR; BASE = Path(_AR.ROOT)
SESS = [('A1','AULIA_S1'),('A2','AULIA_S2'),('A3','AULIA_S3'),('B1','MITA_S1'),('B2','MITA_S2'),('B3','MITA_S3'),('B4','MITA_S4'),
        ('C','IN_LAB1'),('D','IN_KORIDOR'),('E','IN_NLOS1'),('F','IN_NLOS2')]
OUT = [s for l, s in SESS if l[0] in 'AB']; IN = [s for l, s in SESS if l[0] in 'CDEF']

# --- ETRCP-LE per sesi dari log sweep ---
log = (BASE/'hasil'/'sweep_final_20260825.log').read_text().splitlines()
tt = {}
for i, ln in enumerate(log):
    m = re.search(r'Total time:\s+([\d.]+)s\s+\(probing ([\d.]+)s \+ exec ([\d.]+)s\)', ln)
    if m:
        for j in range(i, min(i+4, len(log))):
            h = re.search(r'\[HARVEST\] (\S+):', log[j])
            if h: tt[h.group(1)] = dict(T=float(m.group(1)), probing=float(m.group(2)), exec=float(m.group(3))); break
rows = []
for lab, S in SESS:
    dec = list(csv.DictReader(open(BASE/'hasil'/'harvest'/S/'bob_decapsulation_results.csv')))
    M = sum(1 for r in dec if r['hash_match'] == 'True' or r['reason'] == 'HASH_VERIFIED' or r['reason'].startswith('CORRECTED'))
    etrcp = M*256; pre = etrcp + 8192; t = tt[S]
    rows.append(dict(lab=lab, S=S, M=M, probing=t['probing'], exec=t['exec'], T=t['T'], etrcp=etrcp, pre=pre,
                     pool=pre/t['T'], deliv=etrcp/t['T']))
def pm(v, d=2):
    return f"{st.mean(v):.{d}f}$\\pm${st.stdev(v):.{d}f}"
print('=== TABEL KGR GABUNGAN (LaTeX rows) ===')
print('Trial & Probing\\,(s) & ETRCP\\,(bit) & MR\\,(bit) & Pre-PA\\,(bit) & Pool\\,(bit/s) & Delivery\\,(bit/s) \\\\')
for r in rows:
    print(f"{r['lab']} & {r['probing']:.2f} & {r['etrcp']:,} & 8{{,}}192 & {r['pre']:,} & {r['pool']:.2f} & {r['deliv']:.2f} \\\\".replace(',', '{,}').replace('8{{,}}192','8{,}192'))
    if r['lab'] == 'B4': print('MIDRULE')
for name, S in (('Mean outdoor', OUT), ('Mean indoor', IN)):
    sub = [r for r in rows if r['S'] in S]
    print(f"{name} & {pm([r['probing'] for r in sub])} & {pm([r['etrcp'] for r in sub],0)} & 8{{,}}192 & {pm([r['pre'] for r in sub],0)} & {pm([r['pool'] for r in sub])} & {pm([r['deliv'] for r in sub])} \\\\")
print('\nexec ETRCP-LE per sesi (s):', {r['lab']: r['exec'] for r in rows})
for name, S in (('outdoor', OUT), ('indoor', IN)):
    sub = [r for r in rows if r['S'] in S]; ex = [r['exec'] for r in sub]
    print(f"  exec {name}: mean {st.mean(ex):.2f} sd {st.stdev(ex):.2f} min {min(ex):.2f} max {max(ex):.2f}; fraksi exec/T: {st.mean([r['exec']/r['T'] for r in sub])*100:.1f}%")
    print(f"  pool {name}: mean {st.mean([r['pool'] for r in sub]):.2f} sd {st.stdev([r['pool'] for r in sub]):.2f}; deliv mean {st.mean([r['deliv'] for r in sub]):.2f} sd {st.stdev([r['deliv'] for r in sub]):.2f} min {min(r['deliv'] for r in sub):.2f} max {max(r['deliv'] for r in sub):.2f}")

# --- baseline ---
bl = list(csv.DictReader(open(BASE/'hasil'/'baseline_paramiko.csv')))
NAMES = {'No1': 'MCQSG+Cascade', 'No2': 'SIM-SKG', 'No3': 'KeyCome', 'No4': 'TRCP+BCH'}
def fl(x):
    try: return float(x)
    except: return None
print('\n=== WAKTU EKSEKUSI (paramiko, kondisi full) ===')
for b in ('No1', 'No2', 'No3', 'No4'):
    line = f"{NAMES[b]:<14}"
    for camp, S in (('outdoor', OUT), ('indoor', IN)):
        ex = [fl(r['exec_time_s']) for r in bl if r['baseline'] == b and r['scenario'] in S and r['condition'] == 'full']
        ex = [x for x in ex if x is not None]
        line += f"  {camp} n={len(ex)} mean={st.mean(ex):6.2f} sd={st.stdev(ex):5.2f} min={min(ex):6.2f} max={max(ex):6.2f}"
    print(line)
print('\n=== MATCHED YIELD (paramiko), kedua kampanye ===')
for camp, S in (('outdoor', OUT), ('indoor', IN)):
    print(f"-- {camp}")
    for b in ('No1', 'No2', 'No3', 'No4'):
        cells = []
        for cond in ('full', 'hcap'):
            sub = [r for r in bl if r['baseline'] == b and r['scenario'] in S and r['condition'] == cond]
            kd = [fl(r['kdr_pre_pct']) for r in sub]; kb = [fl(r['key_bits_final']) for r in sub]
            cells.append(f"kdr {st.mean(kd):5.2f} [{min(kd):.2f}-{max(kd):.2f}]  key {st.mean(kb):8.1f}")
        keyfull = st.mean([fl(r['key_bits_final']) for r in bl if r['baseline']==b and r['scenario'] in S and r['condition']=='full'])
        keyh = st.mean([fl(r['key_bits_final']) for r in bl if r['baseline']==b and r['scenario'] in S and r['condition']=='hcap'])
        print(f"  {NAMES[b]:<14} full: {cells[0]}   hcap: {cells[1]}   key loss {100*(1-keyh/keyfull):5.1f}%")
