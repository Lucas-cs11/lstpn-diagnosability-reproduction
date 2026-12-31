"""C4 projection parsing and tail eligibility replay from canonical raw input.
Every support row is accepted only after independent complete STN enumeration
has generated identical bytes. All observation labels and suffix law bounds
are then derived from canonical transitions, not caller strings.
"""
from pathlib import Path
import csv,json,hashlib
from functools import lru_cache
from fractions import Fraction as F
from canonical_model import load_model
from support_mass import Leaf,get_caps,risk_bounds

def bind_paths(raw,path,reference):
    if path.read_bytes()!=reference.read_bytes():raise ValueError('independent support enumeration mismatch')
    c,m=load_model(raw);T=m['T'];scale=m['scale'];leaves=[]
    # A deterministic suffix certificate is keyed by the original prefix
    # firing history. Same prefix must have identical continuation and bounds.
    prefix_keys={}
    @lru_cache(None)
    def enabled(z):return tuple(i for i,x in enumerate(T) if all(a>=b for a,b in zip(z,x['pre'])))
    @lru_cache(None)
    def step(now,i):
        t=T[i]; en=enabled(now)
        mid=tuple(a-b for a,b in zip(now,t['pre']));z=tuple(a+b for a,b in zip(mid,t['post']))
        pp=set(en)&set(enabled(mid))&set(enabled(z))-{i}
        return z,pp
    for row in csv.DictReader(path.open()):
        seq=tuple(map(int,row['path'].split()));cl=int(row['class'])
        if any(not 0<=t<len(T) for t in seq):raise ValueError('bad transition ID')
        now=m['initial'];active={t:0 for t in enabled(now) if not T[t]['imm']};ok=[];word=[];f=None
        for j,i in enumerate(seq,1):
            en=enabled(now);t=T[i]
            if now in m['completion'] or i not in en:raise ValueError('unrealizable marking path')
            if any(T[u]['imm'] for u in en) and not t['imm']:raise ValueError('immediate priority')
            ok.append(len(en)==1 and not t['fault'] and (t['imm'] or active[i]==j-1))
            if t['label'] is not None:word.append(t['label'])
            if t['fault'] and f is None:f=j
            z,pp=step(now,i)
            active={u:active[u] if u in pp else j for u in enabled(z) if not T[u]['imm']}
            now=z
        if now not in m['completion']:raise ValueError('missing first completion')
        p=len(seq)
        while p>0 and ok[p-1]:p-=1
        if p!=int(row['prefix_count']):raise ValueError('tail eligibility/sampling mismatch')
        if f is None:
            if cl!=0 or row['first_fault_lo']!='-1' or row['first_fault_hi']!='-1':raise ValueError('no-fault class')
        else:
            flo,fhi=F(row['first_fault_lo'])/scale,F(row['first_fault_hi'])/scale
            if flo>fhi or (cl==1 and fhi>c.task.H_psi) or (cl==0 and flo<c.task.H_psi):raise ValueError('fault window')
        duration=tuple(F(row[k])/scale for k in ('lo','hi'))
        if not 0<=duration[0]<=duration[1]<=c.task.B_c:raise ValueError('completion upper')
        pref=tuple(F(row[k])/scale for k in ('prefix_lo','prefix_hi')) if p<len(seq) else None
        tail=tuple((T[t]['lo'],T[t]['hi']) for t in seq[p:])
        if tail:
            key=seq[:p]
            val=(seq[p:],pref)
            if key in prefix_keys and prefix_keys[key]!=val:raise ValueError('ambiguous tail continuation')
            prefix_keys[key]=val
        leaves.append(Leaf(tuple(T[i]['id'] for i in seq),cl,tuple(word),duration,pref,tail))
    if not leaves:raise ValueError('empty support')
    return c,leaves

def serial(o):
    if isinstance(o,F):return str(o)
    if isinstance(o,dict):return {str(k):serial(v) for k,v in o.items()}
    if isinstance(o,(list,tuple)):return [serial(v) for v in o]
    return o

def project(raw,path,reference):
    c,leaves=bind_paths(raw,path,reference);cap=get_caps(leaves)
    dec=c.decision;pe,g=risk_bounds(dec.pi0,dec.pi1,dec.delta,*cap['upper'])
    return c,leaves,cap,pe,g
