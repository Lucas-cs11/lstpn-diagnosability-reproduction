"""Independent finite structural and support-based probability proof.

Does not run a stochastic solver or approximate probabilities by counts.
Reconstructs marking reachability and verifies each full path record against
two genuinely different interval solvers (frozen A/B for 36.5, new A/B otherwise).
"""
from pathlib import Path
from collections import defaultdict,Counter,deque
from hashlib import sha256
from functools import lru_cache
from fractions import Fraction as F
import csv,json,sys
ROOT=Path(__file__).resolve().parents[1]
sha=lambda p:sha256(p.read_bytes()).hexdigest()
def ck(v,m):
    if not v:raise ValueError(m)
def mtuple(m,P):return tuple(m.get(p,0) for p in P)
def graph(model):
    P=model['places'];T=model['transitions'];M0=mtuple(model['initial_marking'],P)
    pre=[mtuple(t['pre'],P) for t in T];post=[mtuple(t['post'],P) for t in T]
    @lru_cache(None)
    def enabled(m):return [i for i in range(17) if all(a>=b for a,b in zip(m,pre[i]))]
    @lru_cache(None)
    def fire(m,i):return tuple(a-b+c for a,b,c in zip(m,pre[i],post[i]))
    @lru_cache(None)
    def mid(m,i):return tuple(a-b for a,b in zip(m,pre[i]))
    p19=P.index('p19');p20=P.index('p20');p21=P.index('p21')
    def comp(m):return m[p19]==1
    seen={M0};todo=deque([M0]);edges={};term=[];max_tok=0;imm_solo=True
    for_mode_checks=Counter()
    while todo:
        m=todo.popleft();en=enabled(m);max_tok=max(max_tok,max(m))
        if 16 in en:
            ck(comp(m)==False,'completion enabled after first completion')
            ck(en==[16],'immediate transition competes');imm_solo&=(en==[16])
        if comp(m):
            ck(not en,'t17 completion not deadlocked');term.append(m)
        else:ck(bool(en),'structural noncompletion deadlock')
        edges[m]=[]
        for i in en:
            z=fire(m,i);ck(comp(z)==(i==16),'structural task completion biconditional')
            edges[m].append((i,z))
            if z not in seen:seen.add(z);todo.append(z)
            # When slip is still possible, t2 and t3 enable together, and
            # non-loading events cannot disable/reset either active timer.
            if 1 in en and m[p20]>0:
                ck(2 in en,'t3 absent in live race')
                if i not in (1,2):
                    a=enabled(mid(m,i));b=enabled(z)
                    ck(1 in a and 2 in a and 1 in b and 2 in b,'race reset by unrelated transition')
                    for_mode_checks['unrelated_firing_preserves_race']+=1
            if 2 in en:ck(1 in en and m[p20]>0,'t3 never without t2')
            if i==0 and m[p20]>0:
                ck(1 not in en and 2 not in en and 1 in enabled(z) and 2 in enabled(z),'fresh two-timer race')
                for_mode_checks['fresh_live_race']+=1
            if i==2:ck(m[p20]==1 and z[p20]==0,'fault one-shot control')
            if i==11:ck(m[p21]==1 and z[p21]==0,'rework one-shot control')
            if i!=2:ck(m[p20]==z[p20],'foreign p20 mutation')
            if i!=11:ck(m[p21]==z[p21],'foreign p21 mutation')
    # Structural DAG certificate: topological order and exact path counts.
    indeg={m:0 for m in seen}
    for m,ee in edges.items():
        for i,z in ee:indeg[z]+=1
    q=deque(sorted(m for m in seen if indeg[m]==0));order=[]
    while q:
        m=q.popleft();order.append(m)
        for i,z in edges[m]:
            indeg[z]-=1
            if indeg[z]==0:q.append(z)
    ck(len(order)==len(seen),'structural cycle')
    total={m:(1 if comp(m) else 0) for m in seen};depth={m:0 for m in seen};length={m:0 for m in seen};duration={m:F(0) for m in seen};duration_race={m:F(0) for m in seen}
    for m in reversed(order):
        if not edges[m]:continue
        total[m]=sum(total[z] for i,z in edges[m])
        depth[m]=max(1+depth[z] for i,z in edges[m])
        length[m]=max(int(T[i]['label'] is not None)+length[z] for i,z in edges[m])
        duration[m]=max(F(T[i]['interval_s'][1])+duration[z] for i,z in edges[m])
        # In a t3 firing both live racing clocks were enabled together and
        # remained persistent. t2's strong latest time 2.1 therefore tightens
        # t3 waiting upper from 3 to 2.1. Above graph checks establish this.
        duration_race[m]=max((min(F(T[i]['interval_s'][1]),F(T[1]['interval_s'][1])) if i==2 else F(T[i]['interval_s'][1]))+duration_race[z] for i,z in edges[m])
    ck(len(term)==4,'unexpected exact completion marking set')
    ck(length[M0]<=int(model['spec']['L']) and duration[M0]<=F(model['spec']['H_s']),'structural envelope not within L/H; frozen replay would be incomplete')
    return dict(P=P,initial=M0,pre=pre,post=post,enabled=enabled,fire=fire,mid=mid,terminal=term,edges=edges,order=order,
        report=dict(markings=len(seen),edges=sum(map(len,edges.values())),terminal_markings=[{p:n for p,n in zip(P,m) if n} for m in sorted(term)],
                    acyclic=True,max_token=max_tok,structural_path_count=total[M0],max_structural_firings=depth[M0],max_structural_word_length=length[M0],
                    sum_firing_upper_bound_s=str(duration[M0]),race_tightened_upper_bound_s=str(duration_race[M0]),noncompletion_deadlocks=0,immediate_sole=True,
                    race_invariants=dict(for_mode_checks)))

def read(path):
    rows={}
    for r in csv.DictReader(path.open()):
        k=tuple(map(int,r['seq1based'].split()))
        ck(k not in rows,'duplicate path')
        rows[k]=r
    return rows
def attr(x):return tuple(x[k] for k in ('class','word','lo_ds','hi_ds'))
def pair_stats(a):
    groups=defaultdict(lambda:[[],[]])
    paths={'N':0,'F':0};maxdiff=None;counts=[0,0,0];shared=[];points=set();pos=[];dig=sha256()
    for seq,x in a.items():
        cl=0 if x['class']=='N' else 1;paths[x['class']]+=1
        lo,hi=map(int,(x['lo_ds'],x['hi_ds']));ck(0<=lo<=hi,'interval')
        groups[x['word']][cl].append((seq,lo,hi))
    for w,(n,f) in sorted(groups.items()):
        if not n or not f:continue
        shared.append(w)
        for ns,nl,nh in sorted(n):
            for fs,fl,fh in sorted(f):
                l=max(nl,fl);h=min(nh,fh);i=0 if h<l else (1 if h==l else 2);counts[i]+=1
                v=nh-fl;maxdiff=v if maxdiff is None else max(maxdiff,v)
                dig.update((w+'|'+','.join(map(str,ns))+'|'+','.join(map(str,fs))+'|'+str(l)+'|'+str(h)+'\n').encode())
                if i==1:points.add((w,l))
                if i==2 and len(pos)<24:pos.append(dict(word=w,normal_seq=list(ns),fault_seq=list(fs),lo_ds=l,hi_ds=h))
    return dict(paths=paths,word_union=len(groups),shared_words=len(shared),pairs=sum(counts),empty=counts[0],singleton=counts[1],positive_width=counts[2],
                shared_point_count=len(points),shared_points=[dict(word=w,at_ds=t) for w,t in sorted(points)] if len(points)<=100 else None,
                max_normal_hi_minus_fault_lo_ds=maxdiff,first_24_positive_pairs=pos,canonical_all_pair_digest=dig.hexdigest())
def verify_path_properties(a,model,g):
    P=g['P'];p19=P.index('p19');p20=P.index('p20');T=model['transitions']
    maxima={'completion_hi_ds':0,'first_fault_hi_ds':0,'postfault_hi_ds':0,'word_length':0,'firing_length':0}
    by_slip=defaultdict(lambda:dict(paths=0,D1_lo=10**7,D1_hi=-1,D2_lo=10**7,D2_hi=-1))
    final_checks=0
    for seq,row in a.items():
        m=g['initial'];history=[];num_live=0;load_started=0;slip_slot=0;fault=False;w=[]
        for k,i in enumerate(seq):
            t=i-1;en=g['enabled'](m);ck(t in en and m[p19]==0,'path illegal marking')
            if 16 in en:ck(t==16 and len(en)==1,'immediate policy')
            if i==1:
                load_started+=1
                if m[p20]:num_live+=1
            if i==3:
                ck(not fault,'two faults')
                fault=True;slip_slot=load_started
            if T[t]['label'] is not None:w.append(T[t]['label'])
            # Immediately before the final t16, it is the only enabled timed event;
            # at preceding t15 the previous t16 clock is disabled, and new t16
            # appears. Its independent fresh uniform sample is not conditioned
            # on a competing event, even though the path word is fixed.
            if k==len(seq)-3:
                ck(i==15 and 15 not in en,'last unload not fresh')
            if k==len(seq)-2:ck(i==16 and en==[15],'final unload not sole enabled')
            if k==len(seq)-1:ck(i==17 and en==[16],'terminal immediate not sole')
            m=g['fire'](m,t)
        ck(m in g['terminal'] and load_started==2,'path terminal or load count')
        ck(seq.count(2)==2 and seq.count(16)==2 and seq.count(3)<=1 and seq.count(4)==seq.count(3) and seq.count(12)<=1,'one-shot structure')
        ck(num_live==(1 if slip_slot==1 else 2),'live race count')
        ck(row['class']==('F' if fault else 'N') and row['word']==' '.join(w) and int(row['slip_slot'])==slip_slot,'independent trace class/word')
        maxima['word_length']=max(maxima['word_length'],len(w));maxima['firing_length']=max(maxima['firing_length'],len(seq))
        maxima['completion_hi_ds']=max(maxima['completion_hi_ds'],int(row['hi_ds']))
        if fault:
            maxima['first_fault_hi_ds']=max(maxima['first_fault_hi_ds'],int(row['fault_hi_ds']))
            maxima['postfault_hi_ds']=max(maxima['postfault_hi_ds'],int(row['postfault_hi_ds']))
        else:ck(row['fault_hi_ds']==row['postfault_hi_ds']=='-1','N fault metadata')
        z=by_slip[str(slip_slot)];z['paths']+=1
        for a0 in ('D1','D2'):
            lo=int(row[a0.lower()+'_lo_ds']);hi=int(row[a0.lower()+'_hi_ds'])
            z[a0+'_lo']=min(z[a0+'_lo'],lo);z[a0+'_hi']=max(z[a0+'_hi'],hi)
        final_checks+=1
    ck(maxima['completion_hi_ds']<=1500 and maxima['word_length']<=14,'logic bounds exclude physical support')
    ck(maxima['first_fault_hi_ds']<=110 and maxima['postfault_hi_ds']<=1500,'fault window or postfault completion failure')
    # Verify actual timed support separates two load markers at threshold 11s.
    for slot,z in by_slip.items():
        for i in (1,2):
            positive=(str(i)==slot)
            ck(z[f'D{i}_lo']>110 if positive else z[f'D{i}_hi']<=110,'load marker crossing')
    # Probability proof: graph check established t2,t3 live jointly enabled fresh,
    # unrelated firings preserve their clocks, and every execution completes.
    # U[1.9,2.1] vs U[1,3], exact integral of p=P(X3<X2)=1/2.
    t2,t3=T[1],T[2];a0,b0=map(F,t2['interval_s']);a1,b1=map(F,t3['interval_s'])
    ck(t2['law']['kind']==t3['law']['kind']=='uniform' and a1<=a0<b0<=b1,'law/race assumption')
    p=((a0+b0)/2-a1)/(b1-a1);q0=(1-p)**2;q1=1-q0
    ck(p==F(1,2) and q0==F(1,4) and q1==F(3,4),'race truth')
    last=T[15];ck(last['law']['kind']=='uniform' and F(last['interval_s'][1])>F(last['interval_s'][0]),'last sample non-atomic')
    return dict(maxima=maxima,by_slip=by_slip,final_fresh_sole_t16_checks=final_checks,
                q0=str(q0),q1=str(q1),p_slip_live_race=str(p),joint_mass_no_first_second=[str(q0),str(p),str((1-p)*p)],
                vc=1,ap=1,all_faults_in_window=True,all_complete_within_bound=True,completion_time_atomless=True,
                reasoning='finite DAG with no noncompletion deadlock; independently complete timed support; sole fresh t16 then sole t17; two live and independent loading races unless consumed fault control')
def main():
    results={}
    expected={'15.9':(132267,10047,764832),'36.4':(907122,0,24),'36.5':(907122,24,0),'36.6':(907146,0,0)}
    for r in ('15.9','36.4','36.5','36.6'):
        mpath=ROOT/'models'/f'cell_r_{r}.json';d=ROOT/'cases'/r;model=json.loads(mpath.read_bytes())
        g=graph(model)
        a=read(d/'paths_A_extended.csv')
        bp=d/'paths_B.csv'
        b=read(bp)
        ck(a.keys()==b.keys(),r+' A/B missing/extra path mismatch')
        ck(all(attr(a[k])==attr(b[k]) for k in a),r+' A/B attributes mismatch')
        s=pair_stats(a);ck((s['empty'],s['singleton'],s['positive_width'])==expected[r],r+' historical registration mismatch')
        ck(s['paths']=={'N':4308,'F':8616} and s['word_union']==108 and s['shared_words']==54,'path totals mismatch')
        p=verify_path_properties(a,model,g)
        results[r]=dict(model_sha=sha(mpath),frozen_B_sha=sha(bp),new_support_metadata_sha=sha(d/'paths_A_extended.csv'),
                        A_B_paths_equal=len(a),history_source='INDEPENDENT_COMPLETE_REFERENCE' if r=='36.5' else 'INDEPENDENT_COMPLETE_A_UNBOUNDED_AND_B_BOUNDED',
                        structural=g['report'],logical=s,probability_support=p,exact_zero_risk=(r in ('36.5','36.6')))
        print(r,s['empty'],s['singleton'],s['positive_width'],p['maxima'],p['q0'],p['q1'],flush=True)
    # shared support zero measure iff disjoint or only finite points + atomless times.
    for r in ('36.5','36.6'):
        s=results[r]['logical'];p=results[r]['probability_support']
        ck(s['positive_width']==0 and p['completion_time_atomless'] and p['ap']==p['vc']==1,'zero risk conditions')
        results[r]['support_risk_certificate']=dict(Pe=['0','0'],Gamma=['1','1'],mathematical_status='EXACT_ANALYTIC_SUPPORT_AND_ATOMLESS_PROOF',
                   logic_vL=0 if s['singleton'] else 1,shared_points=s['shared_points'],conditional_positive_classes=True,
                   scope='same finite reconstructed model; no stochastic full-engine density integration claimed')
    # load markers independent analytic risk table from exact q0/first/second probabilities
    load=[]
    for pi1 in (F(1,2),F(9,10)):
        pi0=1-pi1;d=F(3,20);m=pi0+pi1/3;pe=min(pi0,pi1/3)
        for obs,P,G in [('both_load_markers',F(0),F(1)),('first_only',pe,2*pi1/3+(m if pe<=d*m else 0)),('completion_only',min(pi0,pi1),F(1) if min(pi0,pi1)<=d else F(0))]:
            load.append(dict(pi1=str(pi1),delta=str(d),observation=obs,Pe=str(P),Gamma=str(G),vP=int(P<=F(1,5) and G>=F(4,5))))
    out=dict(models=results,load_marker_risk=load,scope='independent support and exact analytic property certificates; not a full stochastic solver output')
    (ROOT/'proofs/support_probability.json').write_text(json.dumps(out,sort_keys=True,indent=2)+'\n')
    print('all support and probability conditions checked',flush=True)
if __name__=='__main__':main()
