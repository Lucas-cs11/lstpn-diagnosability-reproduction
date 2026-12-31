"""Strict support-derived probabilities, not a full high-dimensional solver.

For r=36.4 only, the full logical support intersection lies in a single
word/band, and every contributing path ends with two solo independent uniform
clocks. Condition on the disjoint prefixes at the fresh final t15. This yields
a rigorous and useful upper bound in addition to the independently constructed
strict positive density lower bound. Counts never stand in for probability.
"""
from pathlib import Path
from fractions import Fraction as F
from collections import defaultdict
from hashlib import sha256
import json,sys
from verify_support_and_probability import graph,read,ck
from source_preflight import dbm
ROOT=Path(__file__).resolve().parents[1]
def prefix_times(model,g,seq):
    m=g['initial'];active={u:0 for u in g['enabled'](m)};es=[];trace=[]
    for j,i in enumerate(seq,1):
        t=i-1;en=g['enabled'](m);ck(t in active,'disabled')
        es.append((j-1,j,F(0)))
        for u,e in active.items():es.append((j,e,F(model['transitions'][u]['interval_s'][1])))
        es.append((active[t],j,-F(model['transitions'][t]['interval_s'][0])))
        mid=g['mid'](m,t);z=g['fire'](m,t);after=g['enabled'](z)
        persist=set(en)&set(g['enabled'](mid))&set(after)-{t}
        ac={u:active[u] if u in persist else j for u in after}
        trace.append((m,t,active,z,ac,persist));m=z;active=ac
    D=dbm(len(seq)+1,es);ck(D is not None,'prefix interval infeasible')
    return (-D[0][-1],D[-1][0]),m,active,trace

def r364_upper():
    r='36.4';model=json.loads((ROOT/'models'/('cell_r_'+r+'.json')).read_text());g=graph(model)
    a=read(ROOT/'cases'/r/'paths_A_extended.csv');b=read(ROOT/'cases'/r/'paths_B.csv')
    ck(a.keys()==b.keys(),'A/B identity')
    groups=defaultdict(lambda:[[],[]])
    for seq,x in a.items():groups[x['word']][0 if x['class']=='N' else 1].append((seq,int(x['lo_ds']),int(x['hi_ds'])))
    paths=[set(),set()];intersection=set();count=0
    for w,(n,f) in groups.items():
        for ns,nl,nh in n:
            for fs,fl,fh in f:
                l,h=max(nl,fl),min(nh,fh)
                if h>=l:
                    ck(h>l,'unexpected singleton outside original positive band')
                    intersection.add((w,l,h));paths[0].add(ns);paths[1].add(fs);count+=1
    ck(count==24 and len(intersection)==1,'unexpected common support')
    word,L,H=next(iter(intersection));L=F(L,10);H=F(H,10)
    ck((L,H)==(F('86.2'),F('86.3')),'unexpected exact overlap band')
    ck([len(s) for s in paths]==[6,4],'unexpected overlapping path count')
    # t15 [0,3], t16 [1.9,2.1], t17 instantaneous; t15 starts fresh at final t11.
    t15,t16,t17=[model['transitions'][j] for j in (14,15,16)]
    ck(t15['law']['kind']==t16['law']['kind']=='uniform' and t17['law']['kind']=='immediate','tail law')
    a0,b0=map(F,t15['interval_s']);a1,b1=map(F,t16['interval_s'])
    ck((a0,b0,a1,b1)==(F(0),F(3),F('1.9'),F('2.1')),'tail supports')
    out=[]
    for c,S in zip(('N','F'),paths):
        prefixes=[seq[:-3] for seq in S]
        ck(len(set(prefixes))==len(prefixes),'duplicate prefix')
        ck(not any(x!=y and len(x)<len(y) and y[:len(x)]==x for x in prefixes for y in prefixes),'nonexclusive event prefixes')
        for seq in sorted(S):
            ck(seq[-4:]==(11,15,16,17),'unexpected tail')
            prefix=seq[:-3]
            (lo,hi),m,active,tr=prefix_times(model,g,prefix)
            ck(list(active)==[14] and active[14]==len(prefix) and 14 not in tr[-1][-1],'final t15 not sole freshly enabled')
            ck(m[model['places'].index('p15')]==1,'first unload not already ended')
            ck((c=='F')==(3 in prefix),'fault class not fixed before fresh tail')
            m2=g['fire'](m,14);ck(g['enabled'](m2)==[15],'final t16 not sole')
            m3=g['fire'](m2,15);ck(g['enabled'](m3)==[16],'t17 not sole')
            ck(g['fire'](m3,16) in g['terminal'],'tail completion')
            # No H/L truncation: complete model structural bounds already
            # proved inside L/H. Thus prefix support Minkowski-sum exact.
            ck(lo+a0+a1==F(a[seq]['lo_ds'])/10 and hi+b0+b1==F(a[seq]['hi_ds'])/10,'tail support not equal independent path result')
            if c=='N':ck(hi==F('81.2'),'normal prefix support upper')
            else:ck(lo==F('84.3'),'fault prefix support lower')
            out.append(dict(class_id=c,prefix=list(prefix),prefix_time=[str(lo),str(hi)],full_interval=[a[seq]['lo_ds'],a[seq]['hi_ds']],fresh_solo_tail=True))
    # Condition on each prefix up to new t15. Since the terminal class and
    # word are already fixed (last label UD), membership in the union
    # of prefixes has probability <=q_i. The two fresh independent samples
    # X~U[0,3],Y~U[1.9,2.1]. N needs X+Y>=5; F needs X+Y<=2.
    # Both cut triangles of leg .1 out of the rectangle of area .6.
    e=F(1,10);tail=e*e/(2*(b0-a0)*(b1-a1));ck(tail==F(1,120),'triangle probability')
    return dict(word=word,interval=[str(L),str(H)],common_pairs=count,contributing_prefixes=out,normal_prefixes=6,fault_prefixes=4,
                conditional_common_mass_upper_by_class=[str(tail),str(tail)],source='all support pairs exhaustively checked; fresh t15 and t16 solo clocks; path prefix probability sum <= q_i')
def main():
    sp=json.loads((ROOT/'proofs/support_probability.json').read_text())
    upper=r364_upper()
    result={}
    for r in ('15.9','36.4','36.5','36.6'):
        v=sp['models'][r];risk=[]
        for pi1 in (F(1,2),F(9,10)):
            pi0=1-pi1;delta=F(3,20);epsilon=F(1,5);target=F(4,5)
            if r in ('36.5','36.6'):
                lo=hi=F(0);gl=gh=F(1)
            else:
                p=json.loads((ROOT/'proofs'/f'r{r}_positive_density.json').read_text())
                lo=F(next(x['Pe_lower'] for x in p['positive_risk'] if F(x['pi1'])==pi1))
                hi=min(pi0,pi1)*(F(1,120) if r=='36.4' else F(1))
                ck(0<lo<=hi,'incompatible risk bounds')
                gl=max(F(0),1-hi/delta);gh=min(F(1),(F(1,2)-lo)/(F(1,2)-delta))
            vc=v['probability_support']['vc'];ap=v['probability_support']['ap']
            vp='1' if ap==vc==1 and hi<=epsilon and gl>=target else '0' if ap==1 and (vc==0 or lo>epsilon or gh<target) else '⊥'
            risk.append(dict(pi0=str(pi0),pi1=str(pi1),delta=str(delta),epsilon=str(epsilon),gamma_target=str(target),
                             Pe=[str(lo),str(hi)],Gamma=[str(gl),str(gh)],aP=ap,vc=vc,vP_mathematical=vp,
                             classification='EXACT_SUPPORT_THEOREM' if lo==hi else 'STRICT_ANALYTIC_ENCLOSURE'))
        result[r]=risk
    out=dict(observation='observable word plus continuous exact first completion duration',
             source='derived model aligned to the declared source domain and directed regions; full probability solver is not invoked by this proof',
             r36_4_common_support_upper=upper,risk=result)
    (ROOT/'proofs/strict_risk_results.json').write_text(json.dumps(out,sort_keys=True,indent=2)+'\n')
    for r,x in result.items():
        print(r,[(p['pi1'],float(F(p['Pe'][0])),float(F(p['Pe'][1])),float(F(p['Gamma'][0])),float(F(p['Gamma'][1])),p['vP_mathematical']) for p in x])
if __name__=='__main__':main()
