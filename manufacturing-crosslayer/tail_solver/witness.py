"""Generic positive-measure witness producer for a selected closed-support path.
Not a verifier: the independent canonical C0-C3 checker must verify every box.
"""
from fractions import Fraction as F
from collections import Counter
from canonical_model import load_model

def witness(raw,leafpath,cls):
    c,m=load_model(raw);T=m['T'];N=len(leafpath)
    if cls not in (0,1):raise ValueError('class')
    ids={x['id']:i for i,x in enumerate(T)}
    path=[ids[t] for t in leafpath]
    def enabled(mark):return tuple(i for i,t in enumerate(T) if all(a>=b for a,b in zip(mark,t['pre'])))
    def move(mark,i):
        z=tuple(a-b for a,b in zip(mark,T[i]['pre']))
        return z,tuple(a+b for a,b in zip(z,T[i]['post']))
    for shrink in range(6):
        margin=F(1,m['scale']*(2**(shrink+2))*(N+1))
        edges=[];mark=m['initial'];active={t:0 for t in enabled(mark) if not T[t]['imm']}
        trace=[];first=None;lifes={};fired={}
        def add(i,j,b):edges.append((i,j,b))
        for j,t in enumerate(path,1):
            ens=enabled(mark)
            assert t in ens and mark not in m['completion']
            imms=[u for u in ens if T[u]['imm']]
            assert not imms or t in imms
            add(j-1,j,F(0))
            if T[t]['imm']:
                add(j,j-1,F(0))
            else:
                add(j-1,j,-margin) # genuinely positive time between timed firings
                a=active[t]
                add(a,j,-T[t]['lo']-margin)
                add(j,a,T[t]['hi']-margin)
            for u,a in active.items():
                add(j,a,T[u]['hi']-margin)
                lifes.setdefault((u,a),[]).append(j)
            if T[t]['fault'] and first is None:first=j
            if not T[t]['imm']:fired[(t,active[t])]=j
            mid,z=move(mark,t)
            persist=set(ens)&set(enabled(mid))&set(enabled(z))-{t}
            newact={u:active[u] if u in persist else j for u in enabled(z) if not T[u]['imm']}
            trace.append((t,dict(active),dict(newact),bool(imms),ens));active=newact;mark=z
        if mark not in m['completion']:raise ValueError('not first complete')
        for u,a in active.items():lifes.setdefault((u,a),[]).append(N)
        if first is not None:
            if cls==1:add(first,0,c.task.H_psi)
            else:add(0,first,-c.task.H_psi-margin)
        elif cls==1:continue
        # Separate simple exact closure (small witness paths only).
        n=N+1;d=[[None]*n for _ in range(n)]
        for i in range(n):d[i][i]=F(0)
        for i,j,v in edges:
            if d[i][j] is None or v<d[i][j]:d[i][j]=v
        for k in range(n):
            for i in range(n):
                if d[i][k] is None:continue
                for j in range(n):
                    if d[k][j] is None:continue
                    v=d[i][k]+d[k][j]
                    if d[i][j] is None or v<d[i][j]:d[i][j]=v
        if any(d[i][i]<0 for i in range(n)):continue
        times=[d[j][0] for j in range(n)]
        if any(x is None for x in times):continue
        if not all(times[i]-times[j]<=v for i,j,v in edges):raise ArithmeticError('STN witness incorrect')
        centers={}
        for (u,a),steps in lifes.items():
            t=T[u]
            if (u,a) in fired:v=times[fired[u,a]]-times[a]
            else:v=(max(t['lo'],max(times[j]-times[a] for j in steps))+t['hi'])/2
            centers[u,a]=v
        # Every firing time affine in independent original samples.
        affine=[Counter()];guard=[]
        def sub(x,y):
            z=Counter(x);z.subtract(y);return z
        def val(x):return sum((centers[k]*v for k,v in x.items()),F(0))
        for j,(t,bef,aft,isimm,ens) in enumerate(trace,1):
            if isimm:f=affine[-1].copy()
            else:
                key=(t,bef[t]);f=affine[bef[t]].copy();f[key]+=1
                for u,k in bef.items():
                    if u==t:continue
                    dead=affine[k].copy();dead[(u,k)]+=1
                    guard.append((sub(dead,f),True))
            if not isimm:guard.append((sub(f,affine[-1]),False))
            affine.append(f)
        if first is not None:
            # class decision: Hpsi - tau_f >= 0 or tau_f - Hpsi >0.
            ff=affine[first]
            g=Counter({k:-v for k,v in ff.items()}) if cls==1 else ff
            offset=c.task.H_psi if cls==1 else -c.task.H_psi
        else:g=Counter();offset=F(1)
        radii=[margin/4]
        for (u,a),z in centers.items():
            radii.extend(((z-T[u]['lo'])/2,(T[u]['hi']-z)/2))
        for g0,strict in guard:
            v=val(g0);norm=sum(abs(x) for x in g0.values())
            if v<0 or strict and v<=0:radii.append(F(0))
            elif norm:radii.append(v/(2*norm))
        norm=sum(abs(v) for v in g.values());v=offset+val(g)
        if v<0 or (cls==0 and first is not None and v<=0):radii.append(F(0))
        elif norm:radii.append(v/(2*norm))
        rho=min(radii)
        if rho<=0:continue
        def keystr(k):return T[k[0]]['id']+'@step'+str(k[1])
        return dict(seq=list(leafpath),centers={keystr(k):str(v) for k,v in centers.items()},radii={keystr(k):str(rho) for k in centers},cls='H'+str(cls))
    raise ValueError('positive-measure open box not found under witness budget')
