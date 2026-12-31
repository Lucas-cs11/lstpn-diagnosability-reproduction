from fractions import Fraction as F
from collections import defaultdict
from pathlib import Path
import itertools,math,csv,json,base64

def subsets(widths):
    for flags in itertools.product((0,1), repeat=len(widths)):
        yield (-1)**sum(flags), sum((w*f for w,f in zip(widths,flags)),F(0))
def cdf(t,L,W):
    n=len(W)
    return sum((sgn*max(F(0),t-L-shift)**n for sgn,shift in subsets(W)),F(0))/(math.factorial(n)*math.prod(W))
def affine_pdf(mid,L,W):
    n=len(W); den=math.factorial(n-1)*math.prod(W)
    if n==1:return (F(0),sum((F(sgn) for sgn,sh in subsets(W) if mid>L+sh),F(0))/den)
    assert n==2
    active=[(sgn,L+sh) for sgn,sh in subsets(W) if mid>L+sh]
    return (sum((F(sgn) for sgn,_ in active),F(0))/den, -sum((sgn*x for sgn,x in active),F(0))/den)
def integ(a,b,lo,hi): return a*(hi*hi-lo*lo)/2+b*(hi-lo)
def paths(template):
    r=template['request']; model=r['model']; task=r['task']; domain=r['domain']
    assert F(domain['H_psi'])==0 and F(domain['B_d'])==F(template['b_d']) and F(domain['horizon'])==F(domain['B_c'])+F(domain['B_d'])
    pre=defaultdict(list)
    for t in model['transitions']:
        assert len(t['pre'])==len(t['post'])==1 and set(t['pre'].values())==set(t['post'].values())=={1}
        pre[next(iter(t['pre']))].append(t)
    assert model['initial']=={'start':1}
    roots=pre['start']; faults=set(task['fault_transitions']); fi={t['id'] for t in roots}; assert faults<=fi
    assert all(t['kind']=='immediate' and t['label'] is None and F(t['weight'])>0 for t in roots)
    totals=sum(F(t['weight']) for t in roots)
    leaves=[];used=set();q=[F(0),F(0)]
    for t in roots:
        cls=int(t['id'] in faults); mass=F(t['weight'])/totals; q[cls]+=mass; ids={t['id']};word=[];lo=F(0);widths=[];post=next(iter(t['post']));completion=False
        while pre[post] and (not completion or F(domain['B_d'])>0):
            assert len(pre[post])==1
            tr=pre[post][0]; assert tr['id'] not in ids; ids.add(tr['id'])
            if tr['kind']=='uniform':
                assert not completion and tr['label'] is None
                a,b=map(F,tr['delay']); assert 0<=a<b;lo+=a;widths.append(b-a)
            else:
                assert tr['kind']=='immediate' and F(tr['weight'])>0
                if tr['label'] is not None:word.append(tr['label'])
            if tr['id'] in task['completion_transitions']:
                assert not completion and tr['post'] in task['completion_markings'];completion=True
            post=next(iter(tr['post']))
        assert completion and len(widths)<=2 and lo+sum(widths)<=F(domain['B_c'])
        used|=ids;leaves.append((cls,mass,tuple(word),lo,tuple(widths)))
    assert used=={t['id'] for t in model['transitions']}
    assert q==[F(1,2)]*2
    return leaves,q
def evaluate(t,template):
    leaves,q=paths(template); pi=tuple(F(template['request']['spec']['pi'+str(i)]) for i in range(2));assert pi==(F(1,2),)*2
    eps=F(template['request']['spec']['epsilon']);floor=F(template['request']['spec']['gamma']);delta=F(t['delta'])
    feat=t['feature'];w=None if t['width']=='exact' else F(t['width']);o=F(0) if w is None else F(t['origin'])
    atoms=defaultdict(lambda:[F(0),F(0)]); continuous=defaultdict(list)
    for i,raw,word,lo,W in leaves:
        key=word if feat in ('word','joint') else (); m=pi[i]*raw/q[i]
        if feat=='word': atoms[key,None][i]+=m;continue
        if w is not None:
            if not W:atoms[key,(lo-o)//w][i]+=m
            else:
                for j in range((lo-o)//w, (lo+sum(W)-o)//w+1):
                    a=o+j*w;b=a+w
                    mm=m*(cdf(b,lo,W)-cdf(a,lo,W))
                    assert mm>=0
                    if mm:atoms[key,j][i]+=mm
        elif not W:atoms[key,lo][i]+=m
        else:continuous[key].append((i,m,lo,W))
    risk=coverage=F(0); total=[F(0)]*2
    def add_cell(v):
        nonlocal risk,coverage
        risk+=min(v); coverage+=(sum(v) if sum(v) and min(v)<=delta*sum(v) else 0)
        for i in range(2): total[i]+=v[i]
    for v in atoms.values():add_cell(v)
    for parts in continuous.values():
        ends=sorted({lo+sh for _,_,lo,W in parts for _,sh in subsets(W)})
        for a,b in zip(ends,ends[1:]):
            mid=(a+b)/2;A=[F(0)]*2;B=[F(0)]*2
            for i,m,lo,W in parts:
                s,t0=affine_pdf(mid,lo,W);A[i]+=m*s;B[i]+=m*t0
            # Every density, comparison and threshold crossing are affine on this segment.
            cuts={a,b}
            for x,y in ((A[0]-A[1],B[0]-B[1]),((1-delta)*A[0]-delta*A[1],(1-delta)*B[0]-delta*B[1]),((1-delta)*A[1]-delta*A[0],(1-delta)*B[1]-delta*B[0])):
                if x and a<-y/x<b: cuts.add(-y/x)
            cuts=sorted(cuts)
            for l,h in zip(cuts,cuts[1:]):
                v=[A[i]*(l+h)/2+B[i] for i in (0,1)];assert min(v)>=0
                mass=[integ(A[i],B[i],l,h) for i in (0,1)]
                risk+=mass[0 if v[0]<=v[1] else 1]
                if sum(v) and min(v)<=delta*sum(v):coverage+=sum(mass)
                for i in (0,1):total[i]+=mass[i]
    assert total==list(pi) and 0<=risk<=F(1,2) and 0<=coverage<=1
    return q,risk,coverage,int(risk<=eps and coverage>=floor)

def main():
    root=Path(__file__).resolve().parent
    with (root/'analytic_configurations.csv').open() as stream: rows=list(csv.DictReader(stream))
    for row in rows:
        req=json.loads((root/'requests'/(row['configuration_id']+'.json')).read_bytes())
        raw=json.loads(base64.b64decode(req['legacy_raw_b64'],validate=True))
        t=dict(feature=row['observation_feature'],width=row['bin_width'] or 'exact',origin=row['bin_origin'] or '-',delta=row['posterior_error_threshold'])
        q,risk,coverage,v=evaluate(t,raw)
        assert list(map(str,[*q,risk,coverage,v]))==[row[k] for k in ('reference_q0','reference_q1','reference_error','reference_coverage','reference_verdict')],row['configuration_id']
    print(f"Analytic observation configurations: {len(rows)}")
if __name__=='__main__':main()
