from fractions import Fraction as F
from math import comb, factorial
from collections import deque, defaultdict, Counter
from pathlib import Path
import csv,json,base64
ONE=F(1); ZERO=F(0)

def resource_isomorphic(w):
    r=w['request'];ts=r['model']['transitions']
    def branch(prefix,root):
        part=[]
        for t in ts:
            if t['id']==root:
                name='root'
            elif t['id'].startswith(prefix):
                name=t['id'][1:]
            else:continue
            arc=lambda ar:{(k[1:] if k.startswith(prefix) and k not in ('s','end') else k):v for k,v in ar.items()}
            part.append((name,t['kind'],arc(t['pre']),arc(t['post']),t['weight'],t['delay'],t['label']))
        return sorted(part)
    return branch('n','normal')==branch('f','failure')
def const(v): return [F(v)]
def p_add(a,b):
    return [(a[i] if i<len(a) else ZERO)+(b[i] if i<len(b) else ZERO) for i in range(max(len(a),len(b)))]
def p_scale(a,c): return [x*c for x in a]
def p_pow_shift(offset,n): # (t + offset)^n
    return [F(comb(n,j))*offset**(n-j) for j in range(n+1)]
def p_int(p,a,b):return sum((v*(b**(j+1)-a**(j+1))/(j+1) for j,v in enumerate(p)),ZERO)
def ihop(n,shift=0):
    # Density of sum of n indep U[1,2], optionally one +1 translation.
    a=F(n+shift); fac=F(factorial(n-1)); p=[ZERO]; out=[]
    for k in range(n):
        p=p_add(p,p_scale(p_pow_shift(-a-k,n-1),F((-1)**k*comb(n,k),1)/fac))
        out.append((a+k,a+k+1,p[:]))
    return out
def law_mixture(parts):
    cuts=sorted({v for w,pp in parts for a,b,p in pp for v in (a,b)})
    out=[]
    for a,b in zip(cuts,cuts[1:]):
        p=[ZERO]
        for w,pp in parts:
            for l,u,c in pp:
                if l<=a<b<=u:p=p_add(p,p_scale(c,w))
        out.append((a,b,p))
    return out
def laws(family,n,variant,w):
    if family=='S': return ihop(n),ihop(n,int(variant!='SAME'))
    if family in ('C','X'):
        ret=[]
        for L in (1,1 if variant=='SAME' else 2):
            p=p_pow_shift(-ONE,n-1) if family=='C' else p_scale(p_pow_shift(-F(L+1),n-1),F((-1)**(n-1)))
            ret.append([(ONE,F(L+1),p_scale(p,F(n,L**n)))])
        return ret
    if family=='R':
        out=[]
        for retry in (F(1,4),F(1,4) if variant=='SAME' else F(1,2)):
            out.append(law_mixture([(retry**(j-1)*(ONE-retry) if j<n+1 else retry**n,ihop(j)) for j in range(1,n+2)]))
        return out
    if family=='D':
        # Normal max(U[2,4],U[1,3]) : product CDF on [2,3], uniform service on [3,4].
        normal=[(F(2),F(3),[F(-3,4),F(1,2)]),(F(3),F(4),[F(1,2)])]
        t=next(t for t in w['request']['model']['transitions'] if t['id']=='t4')
        fault=[(F(item['interval'][0]),F(item['interval'][1]),list(map(F,item['coeffs']))) for item in t['density']['pieces']]
        return normal,fault
    raise ValueError(family)
def interval_power(p,a,b):
    # Rigorous interval Horner after shifting coordinate: p(a+x), 0<=x<=b-a.
    h=b-a
    c=[sum((p[i]*comb(i,j)*a**(i-j) for i in range(j,len(p))),ZERO) for j in range(len(p))]
    lo=hi=ZERO
    for v in reversed(c):
        lo,hi=v+min(ZERO,lo*h,hi*h),v+max(ZERO,lo*h,hi*h)
    return lo,hi
def total(ps,a,b):return sum((p_int(c,max(a,l),min(b,u)) for l,u,c in ps if max(a,l)<min(b,u)),ZERO)
def cdf(ps,t):return sum((p_int(c,l,min(u,t)) for l,u,c in ps if t>l),ZERO)
def p_at(ps,a,b):
    return next((p for l,u,p in ps if l<=a<b<=u),[ZERO])
def risk_cont(ps0,ps1,depth=11,delta=F(1,4)):
    cuts=sorted({v for ps in (ps0,ps1) for a,b,p in ps for v in (a,b)})
    result=[ZERO]*4; counters=Counter()
    def walk(a,b,p,q,lvl):
        # p,q already prior-weighted; no assumption of independent residual clocks.
        d=interval_power(p_add(p,p_scale(q,-1)),a,b)
        mix=p_add(p,q); mass=p_int(mix,a,b)
        left=interval_power(p_add(p,p_scale(mix,-delta)),a,b)
        right=interval_power(p_add(q,p_scale(mix,-delta)),a,b)
        pr=p_int(p,a,b);qr=p_int(q,a,b)
        risk_sign=d[1]<=0 or d[0]>=0
        known_reliable=left[1]<=0 or right[1]<=0
        known_unreliable=left[0]>0 and right[0]>0
        if lvl<depth and (not risk_sign or not(known_reliable or known_unreliable)) and mass>0:
            mid=(a+b)/2;counters['split']+=1
            walk(a,mid,p,q,lvl+1);walk(mid,b,p,q,lvl+1);return
        if risk_sign: rlo=rhi=pr if d[1]<=0 else qr
        else:
            rlo=max(ZERO,min(interval_power(p,a,b)[0],interval_power(q,a,b)[0]))*(b-a)
            rhi=min(pr,qr)
        assert ZERO<=rlo<=rhi
        glo=mass if known_reliable else ZERO
        ghi=ZERO if known_unreliable else mass
        assert ZERO<=glo<=ghi
        for i,x in enumerate((rlo,rhi,glo,ghi)):result[i]+=x
        counters['leaf']+=1
        if rlo!=rhi or glo!=ghi:counters['unresolved_leaf']+=1
    for a,b in zip(cuts,cuts[1:]):
        p=p_scale(p_at(ps0,a,b),F(1,2));q=p_scale(p_at(ps1,a,b),F(1,2));walk(a,b,p,q,0)
    return result,dict(counters)
def risk_discrete(p0,p1,step,delta=F(1,4)):
    lo=0; hi=max(b for ps in (p0,p1) for a,b,p in ps)
    n=int(hi/step)+1;pe=ga=ZERO;cells=[]
    for j in range(n):
        a=j*step;b=a+step;w0=total(p0,a,b)/2;w1=total(p1,a,b)/2
        m=w0+w1;v=min(w0,w1)
        if not m:continue
        pe+=v;ga+=(m if v<=delta*m else ZERO)
        cells.append([str(a),str(2*w0),str(2*w1)])
    assert sum((F(x[1]) for x in cells),ZERO)==sum((F(x[2]) for x in cells),ZERO)==ONE
    return [pe,pe,ga,ga],dict(cells=cells)
def structural(w,allow_cycle=False):
    r=w['request'];ts=r['model']['transitions'];ids=[t['id'] for t in ts];assert len(ids)==len(set(ids))
    allp={i for t in ts for maps in ('pre','post') for i in t[maps]}|set(r['model']['initial'])
    def key(m):return tuple(sorted((p,n) for p,n in m.items() if n))
    def enabled(m,t):return all(m.get(p,0)>=n for p,n in t['pre'].items())
    initial=key(r['model']['initial']); cms=set(map(key,r['task']['completion_markings']));cs=set(r['task']['completion_transitions']);fault=set(r['task']['fault_transitions'])
    assert initial not in cms
    assert all(t['label'] is None for t in ts if t['id'] in fault)
    todo=deque([initial]);seen={initial};edges=defaultdict(list); used=set();peak=Counter(); positive_timed=True
    for t in ts:
        if t['kind']=='uniform': positive_timed &= 0<F(t['delay'][0])<F(t['delay'][1])
        elif t['kind']=='piecewise_polynomial':positive_timed &= 0<F(t['density']['support'][0])<F(t['density']['support'][1])
        else:assert t['kind']=='immediate' and F(t['weight'])>0 and t['delay'] is None
    assert positive_timed
    while todo:
        kk=todo.popleft();m=dict(kk)
        peak['max_tokens_in_place']=max(peak['max_tokens_in_place'],max(m.values(),default=0))
        if kk in cms: continue
        active=[t for t in ts if enabled(m,t)]
        imm=[t for t in active if t['kind']=='immediate'];timed=[t for t in active if t['kind']!='immediate']
        assert active,('unexpected noncompletion deadlock',kk)
        peak['max_enabled_timed']=max(peak['max_enabled_timed'],len(timed)); peak['max_enabled_immediate']=max(peak['max_enabled_immediate'],len(imm))
        # count structural timed pairs; shared-token conflicts only when combined input not available.
        clash=nonclash=0
        for a,b in itertools.combinations(timed,2):
            if any(m.get(p,0)<a['pre'].get(p,0)+b['pre'].get(p,0) for p in a['pre'].keys()|b['pre'].keys()):clash+=1
            else:nonclash+=1
        peak['max_conflict_pairs']=max(peak['max_conflict_pairs'],clash);peak['max_nonconflict_pairs']=max(peak['max_nonconflict_pairs'],nonclash)
        ic=sum(any(m.get(p,0)<a['pre'].get(p,0)+b['pre'].get(p,0) for p in a['pre'].keys()|b['pre'].keys()) for a,b in itertools.combinations(imm,2))
        peak['max_immediate_conflict_pairs']=max(peak['max_immediate_conflict_pairs'],ic)
        peak['max_nonroot_immediate_conflict_pairs']=max(peak['max_nonroot_immediate_conflict_pairs'],ic if kk!=initial else 0)
        for t in imm or timed:
            mid=dict(m)
            for p,n in t['pre'].items():mid[p]-=n
            nxt=dict(mid)
            for p,n in t['post'].items():nxt[p]=nxt.get(p,0)+n
            nk=key(nxt); assert ((t['id'] in cs)==(nk in cms)),(t['id'],kk,nk)
            # Newly enabled samples, considering persistence at intermediate marking.
            before={x['id'] for x in timed}
            new=[x for x in ts if x['kind']!='immediate' and enabled(nxt,x) and (x['id']==t['id'] or x['id'] not in before or not enabled(mid,x))]
            edges[kk].append((nk,t['id'],int(t['kind']!='immediate'),len(new)))
            used.add(t['id'])
            if nk not in seen:seen.add(nk);todo.append(nk)
    assert peak['max_tokens_in_place']<=r['domain']['k_bound']
    assert used==set(ids),('dead declared transition',set(ids)-used)
    assert cms<=seen
    order={};stack=set()
    def rec(k):
        if k in stack:raise RuntimeError('cyclic graph')
        if k in order:return order[k]
        if k in cms:return (1,0,0)
        stack.add(k); xs=[(rec(nk),timed,ns) for nk,tid,timed,ns in edges[k]];stack.remove(k)
        z=(sum(v[0] for v,_,_ in xs),max(v[1]+t for v,t,_ in xs),max(v[2]+ns for v,_,ns in xs));order[k]=z;return z
    try:
        N,length,samples=rec(initial); samples+=sum(t['kind']!='immediate' and enabled(dict(initial),t) for t in ts)
        dag=True
    except RuntimeError:
        if not allow_cycle:raise
        dag=False;N=length=samples=None
    return dict(P=len(allp),T=len(ts),A=sum(len(t['pre'])+len(t['post']) for t in ts),reachable_markings=len(seen),structural_edges=sum(map(len,edges.values())),active_transitions=len(used),declared_timed=sum(t['kind']!='immediate' for t in ts),declared_immediate=sum(t['kind']=='immediate' for t in ts),acyclic=dag,structural_complete_histories=N,max_timed_firings=length,max_independent_samples=samples,**peak)
def truth(fam,n,var,w,kind):
    if fam=='M':
        assert resource_isomorphic(w)
        # class-conditional laws exactly equal by state/clock isomorphism for every observation;
        # no individual time-bin masses claimed for intermediate pool capacity.
        return dict(q=['1/2','1/2'],a_P=1,v_c=1,Pe=['1/2','1/2'],Gamma=['0','0'],truth_kind='EXACT',v_P=0,details=dict(formula='normal/fault branch isomorphism with all delay and choice laws equal; all observations identical in law',joint_bins='NOT_INDEPENDENTLY_COMPUTED'))
    p0,p1=laws(fam,n,var,w)
    assert sum((p_int(p,a,b) for a,b,p in p0),ZERO)==ONE
    assert sum((p_int(p,a,b) for a,b,p in p1),ZERO)==ONE
    if kind=='Q1': bounds,details=risk_cont(p0,p1)
    else: bounds,details=risk_discrete(p0,p1,F(1,2) if kind=='Q2' else ONE)
    # Exact analytic controls cross-check the general interval algorithm before adopting truth.
    exact=None; formula=None
    if fam in ('S','C','X','R') and var=='SAME':
        exact=(F(1,2),ZERO);formula='identical class-conditional laws, equal prior'
    elif fam=='C' and var=='WIDE' or fam=='X' and n==1 and var=='WIDE':
        exact=(F(1,2**(n+1)),ONE if n>=2 else F(1,4));formula='aligned supports and constant likelihood ratio on common interval'
    elif fam=='S' and n==1 and var=='SHIFT1':
        exact=(ZERO,ONE);formula='disjoint interiors; aligned half-open bins; singleton has zero mass'
    pl,pu,gl,gu=bounds; assert 0<=pl<=pu<=F(1,2) and 0<=gl<=gu<=1
    if exact is not None:
        pe,ga=exact; assert pl<=pe<=pu and gl<=ga<=gu,(fam,n,var,kind,bounds,exact)
        details['interval_crosscheck']=[str(z) for z in bounds];details['formula']=formula
        pl=pu=pe;gl=gu=ga
    verdict=0 if pl>F(1,4) or gu<F(3,4) else 1 if pu<=F(1,4) and gl>=F(3,4) else None
    return dict(q=['1/2','1/2'],a_P=1,v_c=1,Pe=list(map(str,(pl,pu))),Gamma=list(map(str,(gl,gu))),truth_kind='EXACT' if pl==pu and gl==gu else 'STRICT_ANALYTIC_ENCLOSURE',v_P=verdict,details=details)

def main():
    root=Path(__file__).resolve().parent
    family={"serial_length":"S","parallel_clocks":"C","shared_token_competition":"X","finite_rework_unrolling":"R","resource_acquisition_release":"M","piecewise_density":"D"}
    feature={"continuous":"Q1","half_second_bins":"Q2","one_second_bins":"Q3"}
    with (root/'formal_results.csv').open() as f: rows=list(csv.DictReader(f))
    for r in rows:
        req=json.loads((root/'requests'/(r['configuration_id']+'.json')).read_bytes())
        raw=json.loads(base64.b64decode(req['legacy_raw_b64'],validate=True))
        t=truth(family[r['mechanism']],int(r['level']),r['variant'].upper(),raw,feature[r['observation']])
        assert [*t['q'],*t['Pe'],*t['Gamma'],str(t['v_P'])]==[r[k] for k in ('reference_q0','reference_q1','reference_error_lower','reference_error_upper','reference_coverage_lower','reference_coverage_upper','reference_verdict')],r['configuration_id']
    print(f"Analytic structural configurations: {len(rows)}")
if __name__=='__main__':main()
