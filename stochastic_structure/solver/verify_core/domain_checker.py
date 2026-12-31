"""Independent cheap domain-certificate verifier (B1/B2/T1/T2), no model solver.

Checks explicit small finite certificates; never enumerates a general state
space or calls candidate. Structural graph deliberately ignores time and
priority, so it overapproximates actual timed histories. A cycle or excessive
marking in this overapproximation is not a certified actual violation.

Canonical adapter shape: model {places:list, initial:sparse integer map,
transitions:[{id,kind,pre,post,label,weight,distribution,role?}]}; timed
distribution {kind, support:[finite lo, finite hi or null], pieces?, rate?}.
Support validity of the probability law itself is a separate proof obligation.
"""
from __future__ import annotations
from dataclasses import dataclass
from fractions import Fraction as F
import hashlib,json
if __package__:
    from .math_primitives import rat,rat_str,PrimitiveError
else:
    from math_primitives import rat,rat_str,PrimitiveError

CHECKER_VERSION="p1-r0-domain-certificate/v1"
CLOCK_CONTRACT="fresh-independent-age-zero-sample-after-firing-or-new-enabling/v1"
TERMINATION_CONTRACT="stop-only-on-declared-terminal-marking-or-transition/v1"
MAX_CERT_NODES=2048
MAX_CERT_EDGES=32768
MAX_MODEL_ITEMS=2048

class ModelInputError(ValueError):pass
class CertificateError(ValueError):pass

def _text(x,name):
    if not isinstance(x,str) or not x:raise ModelInputError(f"{name}: nonempty identifier required")
    return x
def _natural(x,name,positive=False,exc=ModelInputError):
    if type(x) is not int or x<(1 if positive else 0):raise exc(f"{name}: exact {'positive' if positive else 'nonnegative'} integer required")
    return x

def _strict_keys(x,required,optional=(),exc=ModelInputError):
    if not isinstance(x,dict) or not all(isinstance(k,str) for k in x):raise exc("object with string keys required")
    if not set(required)<=set(x) or set(x)-set(required)-set(optional):
        raise exc("missing or unknown keys: "+str(sorted(set(required)-set(x)))+" / "+str(sorted(set(x)-set(required)-set(optional))))

def _json_exact(x):
    # Identity data only. Probability law structure is not re-certified here.
    if x is None or isinstance(x,str) or type(x) is int:return x
    if isinstance(x,F):return rat_str(x)
    if isinstance(x,(list,tuple)):return [_json_exact(v) for v in x]
    if isinstance(x,dict) and all(isinstance(k,str) for k in x):return {k:_json_exact(v) for k,v in x.items()}
    raise ModelInputError("noncanonical distribution identity data (float/bool not allowed)")

def _hash(o):
    return hashlib.sha256(json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

@dataclass(frozen=True)
class Transition:
    id:str
    kind:str
    pre:tuple[int,...]
    post:tuple[int,...]
    support_lo:F|None
    support_hi:F|None
    weight:F|None
    label:str|None
    distribution_json:str|None
    role:str|None

@dataclass(frozen=True)
class Model:
    places:tuple[str,...]
    initial:tuple[int,...]
    transitions:tuple[Transition,...]
    key:str

def mark_vector(m,places,*,arc=False,exc=ModelInputError):
    if not isinstance(m,dict):raise exc("marking/arc requires integer map")
    if not set(m)<=set(places):raise exc("marking/arc references unknown place")
    return tuple(_natural(m.get(p,0),p,positive=arc and p in m,exc=exc) for p in places)
def sparse_mark(v,places):
    return {p:n for p,n in zip(places,v) if n}

def parse_model(raw):
    if isinstance(raw,Model):raise ModelInputError("original canonical model mapping required; no untrusted Model shortcut")
    _strict_keys(raw,("places","initial","transitions"))
    p=raw["places"];trs=raw["transitions"]
    if not isinstance(p,(list,tuple)) or not isinstance(trs,(list,tuple)) or not p or len(p)>MAX_MODEL_ITEMS or len(trs)>MAX_MODEL_ITEMS:
        raise ModelInputError("model item count/schema outside explicit checker scope")
    places=tuple(sorted(_text(x,"place") for x in p))
    if len(set(places))!=len(places):raise ModelInputError("duplicate place ID")
    initial=mark_vector(raw["initial"],places)
    seen=set();ts=[];idrows=[]
    for row in trs:
        _strict_keys(row,("id","kind","pre","post","distribution","weight","label"),("role",))
        tid=_text(row["id"],"transition")
        if tid in seen:raise ModelInputError("duplicate transition ID")
        seen.add(tid)
        pre=mark_vector(row["pre"],places,arc=True);post=mark_vector(row["post"],places,arc=True)
        label=row["label"];role=row.get("role")
        if label is not None:label=_text(label,"label")
        if role is not None:role=_text(role,"role")
        kind=row["kind"];dist=row["distribution"]
        if kind=="immediate":
            if dist is not None:raise ModelInputError("immediate carries timed distribution")
            try:w=rat(row["weight"])
            except PrimitiveError as ex:raise ModelInputError(str(ex)) from ex
            if w<=0:raise ModelInputError("immediate weight must be positive")
            lo=hi=None;identity=None
        elif kind=="timed":
            if row["weight"] is not None:raise ModelInputError("timed transition has immediate weight")
            _strict_keys(dist,("kind","support"),("pieces","rate","coordinates"))
            dk=dist["kind"];su=dist["support"]
            if not isinstance(su,(tuple,list)) or len(su)!=2:raise ModelInputError("two endpoint support required")
            try:
                lo=rat(su[0]);hi=None if su[1] is None else rat(su[1])
                if lo<0 or (hi is not None and hi<=lo):raise ModelInputError("invalid continuous support")
                if dk in ("uniform","polynomial","piecewise_polynomial"):
                    if hi is None:raise ModelInputError("finite-support distribution requires finite upper endpoint")
                    if dk!="uniform":
                        if not isinstance(dist.get("pieces"),list) or not dist["pieces"]:raise ModelInputError("piecewise density data missing")
                        if dist.get("coordinates")!="absolute_delay":raise ModelInputError("polynomial requires explicit absolute_delay coordinates")
                    else:
                        if dist.get("pieces") or "coordinates" in dist:raise ModelInputError("uniform carries incompatible polynomial fields")
                    if "rate" in dist:raise ModelInputError("finite distribution carries exponential rate")
                elif dk=="exponential":
                    if lo!=0 or hi is not None or "rate" not in dist or rat(dist["rate"])<=0:
                        raise ModelInputError("unshifted exponential requires support [0,infinity) and positive rate")
                    if dist.get("pieces") or "coordinates" in dist:raise ModelInputError("exponential carries incompatible polynomial fields")
                else:raise ModelInputError("unknown distribution kind for this checker")
            except PrimitiveError as ex:raise ModelInputError(str(ex)) from ex
            d=dict(dist);d["support"]=[rat_str(lo),None if hi is None else rat_str(hi)]
            if d.get("rate") is not None:d["rate"]=rat_str(d["rate"])
            identity=_json_exact(d);w=None
        else:raise ModelInputError("canonical kind must be immediate or timed")
        ts.append(Transition(tid,kind,pre,post,lo,hi,w,label,None if identity is None else json.dumps(identity,sort_keys=True,separators=(',',':')),role))
        idrows.append((tid,kind,pre,post,identity,None if w is None else rat_str(w),label,role))
    ts=tuple(sorted(ts,key=lambda t:t.id))
    key=_hash((CHECKER_VERSION,places,initial,sorted(idrows,key=lambda x:x[0])))
    return Model(places,initial,ts,key)
def domain_model_key(model):
    return parse_model(model).key

def enabled(mark,t):
    return all(x>=w for x,w in zip(mark,t.pre))
def fire(mark,t):
    if not enabled(mark,t):raise CertificateError("claimed firing not enabled")
    return tuple(x-a+b for x,a,b in zip(mark,t.pre,t.post))

def _bind(model,cert):
    if cert.get("model_key")!=model.key:raise CertificateError("certificate not bound to exact checked model identity")

def _bounded_status(bounds,places,k_bound):
    missing=[p for p in places if p not in bounds]
    k=None if missing else max(bounds.values(),default=0)
    if k_bound is not None:_natural(k_bound,"requested k",positive=True,exc=CertificateError)
    status="PROVEN_BOUNDED" if not missing and (k_bound is None or k<=k_bound) else "DOMAIN_UNPROVEN"
    return dict(status=status,bounds=bounds,missing_places=missing,derived_k=k,requested_k=k_bound,
                mathematical_scope="structural marking bound; no probability law or finite-history claim")

def check_B1(raw,cert,k_bound=None):
    m=parse_model(raw)
    _strict_keys(cert,("model_key","weights_by_place"),exc=CertificateError);_bind(m,cert)
    wbp=cert["weights_by_place"]
    if not isinstance(wbp,dict) or not set(wbp)<=set(m.places):raise CertificateError("invalid target place weight map")
    bounds={};details={}
    for target,raw_weig in wbp.items():
        if not isinstance(raw_weig,dict) or set(raw_weig)!=set(m.places):
            raise CertificateError("weight vector must explicitly cover every place")
        try:y=tuple(rat(raw_weig[p]) for p in m.places)
        except PrimitiveError as ex:raise CertificateError(str(ex)) from ex
        j=m.places.index(target)
        if min(y)<0 or y[j]<=0:raise CertificateError("nonnegative vector with strictly positive target coordinate required")
        changes={}
        for tr in m.transitions:
            value=sum(w*(b-a) for w,a,b in zip(y,tr.pre,tr.post))
            if value>0:raise CertificateError(f"B1 fails: {target}/{tr.id} increases weighted marking by {value}")
            changes[tr.id]=rat_str(value)
        base=sum(w*x for w,x in zip(y,m.initial));u=base/y[j]
        bounds[target]=u.numerator//u.denominator
        details[target]={"initial_weight":rat_str(base),"target_weight":rat_str(y[j]),"nonincrease_by_transition":changes}
    out=_bounded_status(bounds,m.places,k_bound)
    out.update(rule="B1",model_key=m.key,checker_version=CHECKER_VERSION,details=details)
    return out

@dataclass(frozen=True)
class VerifiedGraph:
    model:Model
    graph_key:str
    root:str
    marks:tuple[tuple[str,tuple[int,...]],...]
    edges:tuple[tuple[str,str,str],...]
    bounds:tuple[tuple[str,int],...]
    def mdict(self):return dict(self.marks)

def _verify_graph(m,cert):
    _strict_keys(cert,("model_key","markings","edges"),exc=CertificateError);_bind(m,cert)
    nodes,edges=cert["markings"],cert["edges"]
    if not isinstance(nodes,list) or not isinstance(edges,list) or not nodes or len(nodes)>MAX_CERT_NODES or len(edges)>MAX_CERT_EDGES:
        raise CertificateError("graph certificate exceeds small-checker limits or lacks nodes")
    marks={};inv={}
    for row in nodes:
        _strict_keys(row,("id","marking"),exc=CertificateError)
        id=row["id"]
        if not isinstance(id,str) or not id or id in marks:raise CertificateError("empty or duplicate graph node ID")
        v=mark_vector(row["marking"],m.places,exc=CertificateError)
        if v in inv:raise CertificateError("duplicate graph marking under different node")
        marks[id]=v;inv[v]=id
    if m.initial not in inv:raise CertificateError("initial marking missing")
    root=inv[m.initial];claimed=set()
    for e in edges:
        _strict_keys(e,("src","transition","dst"),exc=CertificateError)
        triple=(e["src"],e["transition"],e["dst"])
        if not all(isinstance(x,str) for x in triple):raise CertificateError("graph edge identities must be strings")
        if triple in claimed:raise CertificateError("duplicate edge")
        claimed.add(triple)
    expected=set()
    # Actual structural enables and marking arithmetic; deliberately overapproximate timed priority.
    for id,v in marks.items():
        for tr in m.transitions:
            if enabled(v,tr):
                nxt=fire(v,tr)
                if nxt not in inv:raise CertificateError(f"graph not closed: missing actual structural successor at {id}/{tr.id}")
                expected.add((id,tr.id,inv[nxt]))
                if len(expected)>MAX_CERT_EDGES:raise CertificateError("actual edge count exceeds checker cap")
    if expected!=claimed:
        raise CertificateError(f"graph edges not exact structural cover: missing={len(expected-claimed)}, extra={len(claimed-expected)}")
    graph_key=_hash((CHECKER_VERSION,m.key,sorted(marks.items()),sorted(expected)))
    bounds=tuple((p,max(v[j] for v in marks.values())) for j,p in enumerate(m.places))
    return VerifiedGraph(m,graph_key,root,tuple(sorted(marks.items())),tuple(sorted(expected)),bounds)

def check_B2(raw,cert,k_bound=None):
    m=parse_model(raw);g=_verify_graph(m,cert);out=_bounded_status(dict(g.bounds),m.places,k_bound)
    out.update(rule="B2",model_key=m.key,graph_key=g.graph_key,checker_version=CHECKER_VERSION,
               root=g.root,node_count=len(g.marks),edge_count=len(g.edges),
               scope="structural exact edges on supplied finite closed set; ignores timing and priority")
    return out

def _rank_check(g,rc,selected_edges):
    if rc.get("graph_key")!=g.graph_key or rc.get("model_key")!=g.model.key:
        raise CertificateError("ranking not bound to model and exact verified graph")
    d=rc.get("ranks")
    if not isinstance(d,dict) or set(d)!={k for k,v in g.marks}:raise CertificateError("ranking missing/extra nodes")
    for id,k in d.items():_natural(k,f"rank[{id}]",exc=CertificateError)
    for src,t,dst in selected_edges:
        if d[src]<=d[dst]:raise CertificateError(f"nondecreasing rank on {src}/{t}/{dst}; domain not proved by this rank")
    outgoing={id:[] for id in d}
    for src,t,dst in selected_edges:outgoing[src].append(dst)
    longest={}
    for id in sorted(d,key=lambda v:(d[v],v)):
        longest[id]=max((1+longest[child] for child in outgoing[id]),default=0)
    return longest

def check_T1(raw,graph_cert,rank_cert):
    m=parse_model(raw);g=_verify_graph(m,graph_cert)
    _strict_keys(rank_cert,("model_key","graph_key","ranks"),exc=CertificateError)
    longest=_rank_check(g,rank_cert,g.edges)
    return dict(status="PROVEN_FINITE_DEPTH",rule="T1",model_key=m.key,graph_key=g.graph_key,
                checker_version=CHECKER_VERSION,root=g.root,depth_bound=longest[g.root],
                longest_all_nodes=max(longest.values()),longest_by_node=longest,
                scope="all structural edges ranked DAG; no claim of exact timed max")

def check_T2(raw,graph_cert,rank_cert,horizon,*,clock_contract=None):
    m=parse_model(raw);g=_verify_graph(m,graph_cert)
    _strict_keys(rank_cert,("model_key","graph_key","ranks","clock_contract","horizon"),exc=CertificateError)
    try:H=rat(horizon);Hc=rat(rank_cert["horizon"])
    except PrimitiveError as ex:raise CertificateError(str(ex)) from ex
    if H<0 or H!=Hc:raise CertificateError("physical horizon mismatch")
    if clock_contract!=CLOCK_CONTRACT or rank_cert["clock_contract"]!=clock_contract:
        return dict(status="DOMAIN_UNPROVEN",rule="T2",model_key=m.key,graph_key=g.graph_key,
                    checker_version=CHECKER_VERSION,reason="initial-age-zero/fired-clock-reset semantics not supplied")
    positive={t.id:t.support_lo for t in m.transitions if t.kind=="timed" and t.support_lo is not None and t.support_lo>0}
    zero=[e for e in g.edges if e[1] not in positive]
    longest=_rank_check(g,rank_cert,zero)
    L=max(longest.values())
    by={}
    for id,a in positive.items():
        x=H/a;by[id]=x.numerator//x.denominator+1
    N=sum(by.values())
    # Any actual prefix alternates N positive firings and at most N+1 runs
    # of zero/instantaneous lower-bound firings, each <= L by verified DAG.
    return dict(status="PROVEN_FINITE_DEPTH",rule="T2",model_key=m.key,graph_key=g.graph_key,
                checker_version=CHECKER_VERSION,depth_bound=N+(N+1)*L,positive_bound_by_transition=by,
                positive_firing_bound=N,zero_stretch_bound=L,horizon=rat_str(H),
                clock_contract=CLOCK_CONTRACT,
                scope="given certified support lower bounds and documented reset/initial-age-zero semantics; actual solver must implement them")

def _terminal_task(raw,m):
    """Task data is supplied separately from the proof certificate.
    Caller adapter must map every real terminal condition to this narrow contract.
    Unsupported external termination predicates require DOMAIN_UNPROVEN.
    """
    _strict_keys(raw,("terminal_markings","terminal_transitions","termination_contract"),exc=CertificateError)
    if raw["termination_contract"]!=TERMINATION_CONTRACT:
        raise CertificateError("terminal policy unsupported")
    marks,tr=raw["terminal_markings"],raw["terminal_transitions"]
    if not isinstance(marks,list) or not isinstance(tr,list):raise CertificateError("invalid terminal lists")
    ts={t.id for t in m.transitions}
    if any(not isinstance(x,str) or x not in ts for x in tr):raise CertificateError("unknown terminal transition")
    # Explicit canonicalization, never taken from certificate's claims.
    vv=[mark_vector(v,m.places,exc=CertificateError) for v in marks]
    if len(set(vv))!=len(vv) or len(set(tr))!=len(tr):raise CertificateError("duplicate terminal record")
    key=_hash((CHECKER_VERSION,m.key,TERMINATION_CONTRACT,sorted(vv),sorted(tr)))
    return key,set(vv),set(tr)

def terminal_task_key(raw,task):
    return _terminal_task(task,parse_model(raw))[0]

def check_closed_immediate_cycle(raw,task,cert):
    """Small actual violation witness; only for a deterministic closed immediate
    cycle reached by real all-immediate prefix, no declared terminal crossing.
    Task terminal conditions are supplied separately and identity-bound.
    Does not infer violation from an abstract graph cycle.
    """
    m=parse_model(raw)
    _strict_keys(cert,("model_key","task_key","prefix","cycle"),exc=CertificateError);_bind(m,cert)
    task_key,terminal_marks,termt=_terminal_task(task,m)
    if cert["task_key"]!=task_key:raise CertificateError("witness not bound to exact terminal task")
    prefix=cert["prefix"];cycle=cert["cycle"]
    if not all(isinstance(z,list) for z in (prefix,cycle)) or not cycle or len(prefix)+len(cycle)>MAX_CERT_EDGES:
        raise CertificateError("bad bounded witness list")
    ts={t.id:t for t in m.transitions}
    if any(not isinstance(z,str) or z not in ts for z in prefix+cycle):
        raise CertificateError("unknown transition in witness list")
    v=m.initial
    if v in terminal_marks:raise CertificateError("initial terminal")
    trace=[]
    def step(v,id,deterministic):
        t=ts[id];imm=[x.id for x in m.transitions if x.kind=="immediate" and enabled(v,x)]
        if t.kind!="immediate" or id not in imm or (deterministic and imm!=[id]):
            raise CertificateError("not actual enabled immediate/closed deterministic cycle")
        if id in termt:raise CertificateError("witness crosses terminal transition")
        w=fire(v,t)
        if w in terminal_marks:raise CertificateError("witness crosses terminal marking")
        trace.append({"before":sparse_mark(v,m.places),"transition":id,"after":sparse_mark(w,m.places)})
        return w
    for id in prefix:v=step(v,id,False)
    start=v
    for id in cycle:v=step(v,id,True)
    if v!=start:raise CertificateError("cycle does not return identical marking")
    return dict(status="PROVEN_VIOLATION",rule="IMMEDIATE_CYCLE",model_key=m.key,task_key=task_key,checker_version=CHECKER_VERSION,
                violation="UNBOUNDED_IMMEDIATE_CHAIN",trace=trace,termination_contract=TERMINATION_CONTRACT,
                scope="actual all-immediate deterministic closed cycle; zero elapsed time; no declared terminal crossing")

def review_certificate(checker,*args,**kwargs):
    """Convert invalid proof object to DOMAIN_UNPROVEN rather than model violation.
    ModelInputError is a different class and intentionally propagates.
    """
    try:return checker(*args,**kwargs)
    except CertificateError as ex:
        return dict(status="DOMAIN_UNPROVEN",reason=f"rejected certificate: {ex}",certificate_valid=False,checker_version=CHECKER_VERSION)
