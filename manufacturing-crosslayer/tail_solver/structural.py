"""Subject structural sufficiency proof; independent reference computes
a priority-aware graph using Kahn ordering. This implementation uses DFS
with cycle detection and memoized structural path/length bounds."""
from functools import lru_cache
from fractions import Fraction as F
from canonical_model import load_model

def inspect_graph(raw):
    c,m=load_model(raw);T=m['T'];term=set(m['completion'])
    active=set();done={};arcs=0;ends=set()
    def visit(mark):
        nonlocal arcs
        if mark in done:return done[mark]
        if mark in active:raise ValueError('structural cycle')
        if len(active)+len(done)>=c.budget.max_nodes:raise ValueError('structural node limit')
        if any(v<0 or v>m['k'] for v in mark):raise ValueError('marking bound')
        if mark in term:
            ends.add(mark);result=(1,0,0,F(0));done[mark]=result;return result
        active.add(mark)
        e=[t for t in T if all(a>=b for a,b in zip(mark,t['pre']))]
        if not e:raise ValueError('noncompletion deadlock')
        im=[t for t in e if t['imm']]
        rows=[]
        for t in im or e:
            arcs+=1
            nxt=tuple(a-b+z for a,b,z in zip(mark,t['pre'],t['post']))
            if (nxt in term)!=(t['id'] in c.task.completion_transitions):raise ValueError('completion trigger')
            n,d,w,b=visit(nxt)
            rows.append((n,d+1,w+int(t['label'] is not None),b+t['hi']))
        result=(sum(a[0] for a in rows),max(a[1] for a in rows),max(a[2] for a in rows),max(a[3] for a in rows))
        active.remove(mark);done[mark]=result;return result
    n,d,w,b=visit(m['initial'])
    if b>c.task.B_c or b>=c.task.horizon or d>c.budget.max_depth:raise ValueError('physical or computational domain insufficient')
    return dict(markings=len(done),edges=arcs,term=len(ends),paths=n,depth=d,words=w,upper=str(b),universal_completion=True,vc=1)
