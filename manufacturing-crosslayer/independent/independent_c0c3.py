"""Independent sufficient C0--C3 reference for finite acyclic canonical explicit sources.
No calls to R1 symbolic trees, R2 integration, R3 projections or formal solve.
Incomplete proof => UNKNOWN, never a definitive negative verdict.
"""
from collections import Counter, deque
from functools import lru_cache
from fractions import Fraction as F
from pathlib import Path
from hashlib import sha256
import json,sys
ROOT=Path(__file__).resolve().parent.parent
import os
R4=Path(os.environ.get('LSTPN_CORE_ROOT',str(ROOT.parent/'probability-core'))).resolve()
sys.path.insert(0,str(R4))
from verify_r4.explicit_policy import parse_explicit,certify_explicit,verify_explicit_domain
class Unknown(ValueError):pass
def ck(b,msg):
    if not b:raise Unknown(msg)

class Net:
    def __init__(self,raw):
        self.raw=raw;self.source=parse_explicit(raw);self.c=self.source.contract
        c=self.c;self.T={x.id:x for x in c.model.transitions};self.P=tuple(c.model.places)
        self.M=lambda d:tuple(d.get(p,0) for p in self.P)
        self.initial=self.M(dict(c.model.initial.counts))
        self.completion={self.M(dict(m.counts)) for m in c.task.completion_markings}
        self.stop={self.M(dict(m.counts)) for m in self.source.declaration.legal_stop_markings}
        self.pre={t:self.M(dict(x.pre.counts)) for t,x in self.T.items()}
        self.post={t:self.M(dict(x.post.counts)) for t,x in self.T.items()}
        self.fault=set(c.task.fault_transitions);self.done=set(c.task.completion_transitions)
        ck(c.task.B_d==0,'only first-completion Bd=0 sufficient rule')
        ck(self.source.declaration.completion_time_available and self.source.declaration.include_record_end_zero,'completion record policy')
        ck(not self.source.declaration.termination_observable,'unsupported terminal markers in frozen C4')
        ck(not self.stop,'legal-stop policy not qualified by this sufficient rule')
        ck(all(x.kind.value=='immediate' or (x.law.kind.value=='uniform' and x.law.hi is not None and x.law.hi>x.law.lo) for x in self.T.values()),'finite independent nondegenerate uniform laws required')
    def en(self,m):return tuple(t for t in self.T if all(a>=b for a,b in zip(m,self.pre[t])))
    def imm(self,e):return tuple(t for t in e if self.T[t].kind.value=='immediate')
    def update(self,m,t):
        ck(t in self.en(m),'transition disabled')
        mid=tuple(a-b for a,b in zip(m,self.pre[t]));z=tuple(a+b for a,b in zip(mid,self.post[t]))
        return mid,z
    def graph(self,cap=20000):
        c=self.c;seen={self.initial};q=deque([self.initial]);E={};terminal=set()
        while q:
            m=q.popleft();ck(max(m)<=c.task.k_bound,'declared k bound violated')
            if m in self.completion:
                terminal.add(m);E[m]=[];continue # first completion, even with outgoing structural arcs
            e=self.en(m);ck(e,'noncompletion deadlock in overapprox; unknown')
            e=self.imm(e) or e # immediate priority
            E[m]=[]
            for t in e:
                _,z=self.update(m,t);ck((z in self.completion)==(t in self.done),'completion trigger equivalence')
                E[m].append((t,z))
                if z not in seen:
                    ck(len(seen)<cap,'graph cap')
                    seen.add(z);q.append(z)
        ck(terminal,'no reachable completion')
        # Kahn order handles arbitrarily deep finite DAG, no recursion limit.
        deg={m:0 for m in seen}
        for ee in E.values():
            for _,z in ee:deg[z]+=1
        q=deque(sorted(m for m in seen if deg[m]==0));order=[]
        while q:
            m=q.popleft();order.append(m)
            for _,z in E[m]:
                deg[z]-=1
                if deg[z]==0:q.append(z)
        ck(len(order)==len(seen),'structural cycle; finite DAG rule unknown')
        dp={}
        for m in reversed(order):
            if m in terminal:dp[m]=(1,0,0,F(0));continue
            rows=[]
            for t,z in E[m]:
                n,d,w,b=dp[z];x=self.T[t];hi=F(0) if x.kind.value=='immediate' else x.law.hi
                rows.append((n,d+1,w+int(x.label is not None),b+hi))
            dp[m]=(sum(x[0] for x in rows),max(x[1] for x in rows),max(x[2] for x in rows),max(x[3] for x in rows))
        n,d,w,b=dp[self.initial]
        ck(b<=c.task.B_c and b<c.task.horizon,'global sufficient completion bound insufficient')
        # Conjunction of exact source digest and independently generated graph.
        return E,dict(markings=len(seen),edges=sum(map(len,E.values())),term=len(terminal),paths=n,depth=d,words=w,upper=str(b),
                      universal_completion=True,vc=1,argument='finite priority-aware DAG, all leaves first completion, every timed firing waits at most its law hi, global upper <= Bc and < HA; tau_f>=0')
    def verify_box(self,seq,centers,radii,cls):
        """Exact affine sample-box proof. No subject transitions or verifier reused.
        keys must be actual t<id>@step<enable event index>, step 0 initially.
        Centers/radii use rationals. Enabling times are affine in earlier fired samples.
        """
        c=self.c;cen={k:F(v) for k,v in centers.items()};rad={k:F(v) for k,v in radii.items()}
        ck(set(cen)==set(rad) and all(v>0 for v in rad.values()),'complete positive box required')
        used=set();mass=F(1);m=self.initial;now=Counter();active={};fault=None;word=[];constraints=0
        def plus(a,b):x=Counter(a);x.update(b);return x
        def sub(a,b):x=Counter(a);x.subtract(b);return x
        def bounds(a):
            x=sum(cen[k]*v for k,v in a.items())
            y=sum(rad[k]*abs(v) for k,v in a.items())
            return x-y,x+y
        def alloc(t,step,t0):
            nonlocal mass
            k=t+'@step'+str(step)
            ck(k in cen and k not in used,'sample identity missing/reused')
            used.add(k);x=self.T[t].law
            ck(x.lo<=cen[k]-rad[k]<=cen[k]+rad[k]<=x.hi,'sample outside law')
            mass*=2*rad[k]/(x.hi-x.lo)
            return plus(t0,Counter({k:1}))
        for t in self.en(m):
            if self.T[t].kind.value=='timed':active[t]=alloc(t,0,now)
        for j,t in enumerate(seq,1):
            ck(m not in self.completion,'postcompletion firing')
            e=self.en(m);imm=self.imm(e)
            ck(t in e,'illegal path')
            if imm:
                ck(t in imm,'immediate priority violated')
                mass*=self.T[t].weight/sum(self.T[x].weight for x in imm);fire=now.copy()
            else:
                ck(t in active and set(active)==set(e),'active identity')
                fire=active[t]
                ck(bounds(sub(fire,now))[0]>=0,'negative time progression')
                for loser,deadline in active.items():
                    if loser!=t:
                        ck(bounds(sub(deadline,fire))[0]>0,'box race not strictly separated');constraints+=1
            ck(bounds(fire)[1]<=c.task.horizon,'box beyond horizon')
            mid,z=self.update(m,t);persist=(set(e)&set(self.en(mid))&set(self.en(z)))-{t}
            if t in self.fault and fault is None:fault=fire.copy()
            if self.T[t].label is not None:word.append(self.T[t].label)
            ck((z in self.completion)==(t in self.done),'completion trigger equivalence')
            active={u:(active[u] if u in persist else alloc(u,j,fire)) for u in self.en(z) if self.T[u].kind.value=='timed'}
            m=z;now=fire
        ck(m in self.completion and set(used)==set(cen),'incomplete path or extra samples')
        if fault is None:actual='H0'
        elif bounds(fault)[1]<=c.task.H_psi:actual='H1'
        elif bounds(fault)[0]>c.task.H_psi:actual='H0'
        else:raise Unknown('fault box crosses Hpsi')
        ck(actual==cls and mass>0,'class or mass')
        ck(mass<=1,'box mass exceeds one')
        return dict(class_id=actual,mass_lower=str(mass),samples=len(used),strict_races=constraints,completion_interval=list(map(str,bounds(now))),fault_interval=None if fault is None else list(map(str,bounds(fault))),word=word)
    def qualify(self,boxes,cap=20000):
        # C0 original explicit policy/domain verifier. Not a formal R4 result.
        a=certify_explicit(self.raw);ck(verify_explicit_domain(self.raw,a),'explicit domain')
        E,g=self.graph(cap)
        b={k:self.verify_box(**v) for k,v in boxes.items()}
        ck(set(b)=={'H0','H1'} and all(k==v['class_id'] for k,v in b.items()),'need both disjoint class witnesses')
        q={k:F(v['mass_lower']) for k,v in b.items()}
        ck(q['H0']+q['H1']<=1,'disjoint class lower masses exceed one')
        return dict(raw_sha=sha256(self.raw).hexdigest(),semantic_sha=self.c.semantic_sha,C0='CHECKED_EXPLICIT',C1_C2='SUFFICIENT_STRUCTURAL_BOUND_ANALYTIC_RULE',C3='POSITIVE_CLASS_MASS_BOXES',graph=g,boxes=b,
                   q0=[str(q['H0']),str(1-q['H1'])],q1=[str(q['H1']),str(1-q['H0'])],aP=1,vc=1,
                   scope='INDEPENDENT_C0C3_REFERENCE_NOT_FROZEN_R4_FORMAL')
