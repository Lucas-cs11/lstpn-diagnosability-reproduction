#!/usr/bin/env python3
"""Independent fixed-path and ledger acceptance, exact rational arithmetic only.
The model is reconstructed from thesis Fig 2.1 and Sec 2.6, not historical raw model.
Default execution covers 8 witness replays and one constructive shared-density proof.
"""
from fractions import Fraction as F
from collections import defaultdict, Counter
import json, csv, argparse, hashlib, pathlib
P=pathlib.Path(__file__).parent

ARCS={
1:({1:1,16:1},{2:1}),2:({2:1},{4:1,16:1}),
3:({2:1,20:1},{3:1}),4:({3:1},{2:1}),
5:({4:1,17:1},{5:1}),6:({5:1},{6:1,17:1}),
7:({6:1,16:1},{7:1}),8:({7:1},{8:1,16:1}),
9:({8:1,18:1},{9:1}),10:({9:1},{10:1}),
11:({10:1},{11:1,18:1}),12:({10:1,21:1},{13:1,18:1}),
13:({13:1,16:1},{14:1}),14:({14:1},{4:1,16:1}),
15:({11:1,16:1},{12:1}),16:({12:1},{15:1,16:1}),
17:({15:2},{19:1})
}
M0={1:2,16:1,17:1,18:1,20:1,21:1}
LABEL={2:'LD',6:'MD',8:'TD',11:'IP',12:'IR',14:'RR',16:'UD'}
R=(F('15.9'),F('36.4'),F('36.5'),F('36.6'))
Z=(7,8,9,10,12,13,14,5,6,7,8,9,10,11,15,16,17)
NORMAL=(1,2,1,2,5,6,5,7,8,9,10,11,6,15,16)+Z
FAULT=(1,3,4,2,1,5,2,6,5,7,8,9,10,11,15,6,16)+Z
EXPECTED={
    F('15.9'):(132267,10047,764832),
    F('36.4'):(907122,0,24),
    F('36.5'):(907122,24,0),
    F('36.6'):(907146,0,0),
}

def ranges(r):
    v={i:(F(0),F(3)) for i in (1,5,7,9,13,15)}
    for i,c in {2:2,6:10,8:2,10:4,11:1,12:1,14:2,16:2}.items():
        v[i]=(F(c)-F(1,10),F(c)+F(1,10))
    v[3]=(F(1),F(3));v[4]=(r,r+F(1,5));v[17]=(F(0),F(0))
    return v

def enabled(mark):
    return {t for t,(pre,post) in ARCS.items() if all(mark.get(p,0)>=k for p,k in pre.items())}
def steps(mark,t):
    pre,post=ARCS[t]
    mid=dict(mark)
    for p,k in pre.items(): mid[p]-=k
    nxt=dict(mid)
    for p,k in post.items(): nxt[p]=nxt.get(p,0)+k
    pers=enabled(mark)&enabled(mid)&enabled(nxt)-{t}
    # Explicit exclusion also makes semantics clear.
    pers.discard(t)
    return nxt,pers,enabled(nxt)-pers

def path_constraints(r,seq,margin=F(0),target=None):
    v=ranges(r); mark=dict(M0); active={t:0 for t in enabled(mark)}
    edges=[]; trace=[]
    def add(i,j,c):edges.append((i,j,F(c))) # x_i - x_j <= c
    for j,t in enumerate(seq,1):
        assert t in active and not mark.get(19,0)
        if 17 in active: assert t==17 and set(active)=={17}
        a,b=v[t];e=active[t]
        add(j-1,j,-margin if t!=17 else 0)
        add(j,e,b-margin if t!=17 else b)
        add(e,j,-a-margin if t!=17 else -a)
        for u,k in active.items():
            add(j,k,v[u][1]-(margin if u!=17 else 0))
        add(j,0,150)
        nxt,persist,new=steps(mark,t)
        trace.append((dict(active),persist,new))
        active={u:active[u] for u in persist}|{u:j for u in new}
        mark=nxt
    assert mark.get(19)==1 and seq[-1]==17 and all(mark.get(p,0)==1 for p in (16,17,18))
    assert sum(mark.get(p,0) for p in range(1,16))==0
    if target is not None:add(len(seq),0,target);add(0,len(seq),-target)
    return edges,trace

def dbm(n,edges):
    # d[i][j] upper bound x_i-x_j. Closure, no fixed numerical infinity.
    d=[[None]*n for _ in range(n)]
    for i in range(n):d[i][i]=F(0)
    for i,j,c in edges:
        if d[i][j] is None or c<d[i][j]:d[i][j]=c
    for k in range(n):
        for i in range(n):
            if d[i][k] is None:continue
            for j in range(n):
                if d[k][j] is None:continue
                x=d[i][k]+d[k][j]
                if d[i][j] is None or x<d[i][j]:d[i][j]=x
    if any(d[i][i]<0 for i in range(n)):return None
    return d

def fixed_interval(r,seq):
    es,_=path_constraints(r,seq)
    d=dbm(len(seq)+1,es)
    assert d is not None
    return (-d[0][-1],d[-1][0])

def word(seq):return tuple(LABEL[t] for t in seq if t in LABEL)

def witness_box(r,seq,target=F('86.25'),margin=F(1,10000)):
    """Construct actual sample box for positive density of the selected exact word.
    Every new timed enabling gets one independent uniform sample. A race-loser
    sample is explicitly chosen before being retained/discarded; no resampling
    while persistent. Final X is treated separately from pre-terminal box.
    """
    constraints,trace=path_constraints(r,seq,margin,target)
    d=dbm(len(seq)+1,constraints)
    assert d is not None,'strict target infeasible'
    times=[d[j][0] for j in range(len(seq)+1)]
    assert all(times[i]-times[j]<=c for i,j,c in constraints)
    support=ranges(r)
    life={}; chosen={}; ids={}
    for j,t in enumerate(seq,1):
        active,persist,new=trace[j-1]
        for u,k in active.items():
            if u==17:continue
            key=(u,k);life[key]=max(life.get(key,F(-1)),times[j]-times[k])
            if u==t:chosen[key]=times[j]-times[k]
    for key,age in life.items():
        if key not in chosen:
            lo,hi=support[key[0]]
            chosen[key]=(max(lo,age)+hi)/2
    # Symbolic firing times are sums of the winner samples and prior enabling times.
    affine=[Counter()]
    min_slack=None
    constraints_symbolic=[]
    final_key=None
    for j,t in enumerate(seq,1):
        active,_,_=trace[j-1]
        if t==17:
            assert j==len(seq) and set(active)=={17}
            affine.append(affine[active[17]].copy());continue
        key=(t,active[t])
        f=affine[active[t]].copy();f[key]+=1;affine.append(f)
        if j==len(seq)-1:
            assert t==16 and set(active)=={16}
            final_key=key
        else:
            # Each losing deadline strictly after actual winner.
            for u,k in active.items():
                if u==t:continue
                assert u!=17
                deadline=affine[k].copy();deadline[(u,k)]+=1
                diff=Counter(deadline);diff.subtract(f)
                slack=sum(c*chosen[s] for s,c in diff.items())
                assert slack>0
                constraints_symbolic.append((diff,slack))
        # All events stay ordered with an open neighborhood; t17 handled separately.
        diff=Counter(f);diff.subtract(affine[j-1])
        slack=sum(c*chosen[s] for s,c in diff.items())
        assert slack>0
        constraints_symbolic.append((diff,slack))
    assert final_key is not None
    assert all(sum(c*chosen[s] for s,c in f.items())==times[j] for j,f in enumerate(affine))
    radii=[]
    for k,x in chosen.items():
        a,b=support[k[0]]; assert a<x<b
        radii += [(x-a)/2,(b-x)/2]
    for diff,slack in constraints_symbolic:
        l1=sum(abs(c) for c in diff.values())
        if l1:radii.append(slack/(2*l1))
    radius=min(radii)
    # Choose radius so box perturbation of S cannot destroy the common band.
    S=affine[trace[-2][0][16]];s_l1=sum(abs(c) for c in S.values())
    assert final_key not in S and radius>0
    # Reserve final sample symmetric band around its selected value.
    finalradius=radius
    pre_radius=radius/(4*(1+s_l1))
    s_deviation=pre_radius*s_l1
    band_radius=finalradius-s_deviation
    assert band_radius>0
    # Every pre-sample has positive product-uniform mass. Final sample uniform
    # (not renormalized to the little band) gives density 1/(original width).
    mass=F(1)
    for key,x in chosen.items():
        if key==final_key:continue
        a,b=support[key[0]];mass*=2*pre_radius/(b-a)
    a,b=support[16];density=mass/(b-a)
    # Re-check all support, race and chronological inequalities with mixed radii.
    radi={k:(finalradius if k==final_key else pre_radius) for k in chosen}
    for k,x in chosen.items():
        a,b=support[k[0]];assert a<x-radi[k]<=x+radi[k]<b
    for diff,slack in constraints_symbolic:
        assert slack>sum(abs(c)*radi[s] for s,c in diff.items())
    # For r=36.4 fault time remains <=11 throughout the prebox, check explicitly.
    if 3 in seq:
        i=seq.index(3)+1
        assert times[i]+sum(abs(c)*radi[s] for s,c in affine[i].items())<=11
    assert target+band_radius<150
    return {'pre_sample_box_mass':mass,'joint_density_floor':density,
            'band':[target-band_radius,target+band_radius],
            'sample_centers':{f't{k[0]}@step{k[1]}':x for k,x in chosen.items()},
            'sample_radii':{f't{k[0]}@step{k[1]}':radi[k] for k in chosen},
            'final_sample':f't{final_key[0]}@step{final_key[1]}',
            'times':times,'constraints_checked':len(constraints_symbolic),'word':word(seq)}

def cell_model(r):
    return {"source_status":"DERIVED_THESIS_FIGURE_NOT_HISTORICAL_RAW",
        "r":str(r),"places":[f'p{i}' for i in range(1,22)],
        "initial_marking":{f'p{i}':M0.get(i,0) for i in range(1,22)},
        "transitions":[{"id":f't{t}',"pre":{f'p{p}':w for p,w in pre.items()},"post":{f'p{p}':w for p,w in post.items()},
            "interval_s":[str(x) for x in ranges(r)[t]],"label":LABEL.get(t,None),
            "law":{"kind":"immediate","weight":"1"} if t==17 else {"kind":"uniform","support_s":[str(x) for x in ranges(r)[t]]}}
            for t,(pre,post) in ARCS.items()],
        "semantics":{"single_server":True,"persistent":"enabled(M)&enabled(Mminus)&enabled(Mpost) excluding fired",
            "strong_time":True,"immediate_priority":True,"logical_ties":"all legal orders","probability_ties":"zero mass for independent continuous samples, preserve support"},
        "spec":{"Tf":["t3"],"Tc":["t17"],"completion":{"p19":1},"L":14,"H_s":"150","Hpsi_s":"11","Bc_s":"150","Bd_s":"0","HA_s":"161","Y":"observable_word_and_exact_first_completion_time"}}

def ledger_check(path):
    """Historical ledger adapter (not a new enumeration), 1 row per distinct path.
       TSV exact schema r,class,sequence,word,lo,hi. sequence and word space-separated.
       Recompute exact interval + word from independent model for each row and
       pair counts. Equality with totals does not prove completeness of ledger;
       require qualified COMPLETE proof separately.
    """
    by=defaultdict(lambda:defaultdict(list));seen=set()
    with open(path,newline='') as f:
        for row in csv.DictReader(f,delimiter='\t'):
            r=F(row['r']);assert r in R
            seq=tuple(int(t.removeprefix('t')) for t in row['sequence'].split())
            cls='F' if 3 in seq else 'N'; assert cls==row['class']
            w=word(seq);assert w==tuple(row['word'].split()) and len(w)<=14
            assert (r,seq) not in seen;seen.add((r,seq))
            lo,hi=F(row['lo']),F(row['hi']);assert (lo,hi)==fixed_interval(r,seq)
            by[r][cls].append((w,lo,hi))
    result={}
    for r in R:
        n=defaultdict(list);f=defaultdict(list)
        for w,lo,hi in by[r]['N']:n[w].append((lo,hi))
        for w,lo,hi in by[r]['F']:f[w].append((lo,hi))
        shared=set(n)&set(f);total=[0,0,0]
        for w in shared:
            for lo,hi in n[w]:
                for a,b in f[w]:
                    gap=min(hi,b)-max(lo,a)
                    total[0 if gap<0 else 1 if gap==0 else 2]+=1
        result[str(r)]={'N':len(by[r]['N']),'F':len(by[r]['F']),
                         'words_union':len(set(n)|set(f)),'words_shared':len(shared),'counts':total,
                         'matches_thesis':len(by[r]['N'])==4308 and len(by[r]['F'])==8616 and len(shared)==54 and len(set(n)|set(f))==108 and tuple(total)==EXPECTED[r]}
    return result

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--historical-ledger');args=parser.parse_args()
    assert sum(len(a)+len(b) for a,b in ARCS.values())==49
    assert sum(EXPECTED[r][i] for i in range(3) for r in R)==4*907146
    assert all(sum(EXPECTED[r])==907146 for r in R)
    assert word(NORMAL)==word(FAULT) and len(word(NORMAL))==14
    out={"fixed_path_checks":{}, "historical_counts":"thesis arithmetic only, raw ledger unavailable", "formal_candidate_execution":False}
    for r in R:
        n=fixed_interval(r,NORMAL);f=fixed_interval(r,FAULT)
        out['fixed_path_checks'][str(r)]={"normal":n,"fault":f,"gap":min(n[1],f[1])-max(n[0],f[0])}
    assert out['fixed_path_checks']['73/2']['normal']==(F('52.6'),F('86.3'))
    assert out['fixed_path_checks']['73/2']['fault']==(F('86.3'),F('122.1'))
    assert out['fixed_path_checks']['182/5']['gap']==F('0.1')
    assert out['fixed_path_checks']['183/5']['gap']==-F('0.1')
    q0,q1=F(1,4),F(3,4)
    A=witness_box(F('36.4'),NORMAL);B=witness_box(F('36.4'),FAULT)
    common=[max(A['band'][0],B['band'][0]),min(A['band'][1],B['band'][1])]
    assert common[1]>common[0]
    pe=(common[1]-common[0])*min(F(1,2)*A['joint_density_floor']/q0,F(1,2)*B['joint_density_floor']/q1)
    assert pe>0
    out['strict_positive_risk_certificate_36_4_derived_model']={'normal':A,'fault':B,'common_band':common,'Pe_lower_equal_prior':pe,'Pe_lower_equal_prior_without_exact_q':(common[1]-common[0])*F(1,2)*min(A['joint_density_floor'],B['joint_density_floor']),'scientific_scope':'strict mathematical positivity only, may be extremely weak magnitude; requires original model mapping confirmation before manuscript claim'}
    out['analytic_q']=[q0,q1]
    out['class_risk_anchors']={'word_and_time':{'36.5':'Pe=0,Gamma=1 IF full ledger singleton-only + support alignment verified','36.6':'Pe=0,Gamma=1 IF full ledger disjoint + support alignment verified'},'completion_only_15.9':{'equal_prior':['1/2','0'],'fault_prior_0.9':['1/10','1']}}
    if args.historical_ledger:out['historical_ledger']=ledger_check(args.historical_ledger)
    print(json.dumps(out,default=str,indent=2,ensure_ascii=False))
if __name__=='__main__':main()

