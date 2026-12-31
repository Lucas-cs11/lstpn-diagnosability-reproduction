"""Analytical Fraction reference for the ten budget-study model families."""
from fractions import Fraction as F
def r(v):return str(F(v))
def binrisk(rows,delta):
    # rows are two *conditional* masses, priors exactly one-half
    assert sum(x for x,y in rows)==sum(y for x,y in rows)==1
    pe=ga=F(0)
    for x,y in rows:
        a=x/2;b=y/2;m=a+b;v=min(a,b);pe+=v
        if m and v<=delta*m:ga+=m
    return pe,ga
def imul(a,b,c,d,l,u):
    # integral of (a*x+b)*(c*x+d)
    return a*c*(u**3-l**3)/3+(a*d+b*c)*(u**2-l**2)/2+b*d*(u-l)
def amulti():
    # convolution of U[1,2] and U[1/2,5/2], then independent U[1,2]
    root_pieces=[(F(3,2),F(5,2),F(1,2),F(-3,4)),(F(5,2),F(7,2),F(0),F(1,2)),(F(7,2),F(9,2),F(-1,2),F(9,4))]
    Q=[]
    for j in range(1,7):
        h=[F(1,2) if j==1 else F(0),F(0)]
        for l,u,a,b in root_pieces:
            cuts=sorted({l,u,*[x for x in (F(3),F(j-2),F(j-1),F(j),F(j+1)) if l<x<u]})
            for x,y in zip(cuts,cuts[1:]):
                def overlap(w):
                    return max(F(0),min(F(2),F(j+1)-w)-max(F(1),F(j)-w))
                c=(overlap(y)-overlap(x))/(y-x);d=overlap(x)-c*x
                k=int((x+y)/2<=3)
                h[k]+=imul(a,b,c,d,x,y)/2
        Q.append(tuple(h))
    q=tuple(sum(h[k] for h in Q) for k in (0,1))
    assert q==(F(3,4),F(1,4)), q
    p=binrisk([(x/q[0],y/q[1]) for x,y in Q],F(1,4))
    assert p==(F(23,288),F(1)),(Q,p)
    return q,p,Q
def exact_truth(name):
    # independent analytic values; no probability-solver imports
    q=(F(1,2),F(1,2)); vc=1; valid=True; pe=ga=None
    if name=='window-race-continuous':
        # winner x hazard density (2-t) on [1,3/2], H0 twice that late
        q=(F(5,8),F(3,8));pe=F(3,10);ga=F(1,5)
    elif name=='zero-probability-fault-window':
        q=(F(1),F(0));valid=False;vc=1
    elif name=='parallel-maxima-two-three-continuous':
        x=F(2,3);pe=x**3/2+(1-x*x)/2
        y=F(2,9);ga=(y*y+y**3)/2
    elif name=='parallel-maxima-two-three-half-unit-bins':
        # max of m iid U on [1,2], CDF (t-1)^m
        pe,ga=binrisk([(F(1,2)**2,F(1,2)**3),(1-F(1,2)**2,1-F(1,2)**3)],F(1,4))
    elif name=='parallel-maxima-two-four-continuous':
        # crossing x^2=1/2; antiderivatives in x^2
        pe=F(1,8)+F(1,4);ga=F(2,9)+F(11,32)
    elif name=='order-statistics-four-five-continuous':
        x=F(3,5);pe=10*(x**4/4-x**5/5)+6*(F(1,3)-F(1,4)-x**3/3+x**4/4)
        y=F(1,5);ga=6*(y**3/3-y**4/4)+10*(y**4/4-y**5/5)
    elif name in ('fault-frontier-satisfies-bound-half-unit-bins','fault-frontier-violates-bound-half-unit-bins'):
        q=(F(9,20),F(11,20));vc=int(name=='fault-frontier-satisfies-bound-half-unit-bins')
        pe,ga=binrisk([(F(1),F(9,11)),(F(0),F(2,11))],F(1,4))
    elif name=='serial-sum-integer-unit-bins':
        q,(pe,ga),_=amulti()
    elif name=='distinct-word-simultaneous-completion':
        pe,ga=binrisk([(F(1),F(0)),(F(0),F(1))],F(1,4))
    else: raise ValueError(name)
    return dict(q=[r(v) for v in q],a_p=int(valid),v_c=vc,pe=None if pe is None else r(pe),gamma=None if ga is None else r(ga))
def verdict(tr,s):
    if tr['a_p']!=1:return None
    return int(tr['v_c']==1 and F(tr['pe'])<=F(s['epsilon']) and F(tr['gamma'])>=F(s['gamma']))
