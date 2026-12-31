"""support and path bounded domain proof generator and exact independent canonical checker integration.

Structural reachability is an overapproximation of timed semantics; failures
of structural bounds or task-edge biconditional are never promoted to a real
timed violation. Unknown legacy termination/observation policies remain open,
except one exact archived specific legacy input policy reconstructed from pinned bytes.
No probability solver, no risk calculation.
"""
from collections import deque
from dataclasses import dataclass
from fractions import Fraction as F
from pathlib import Path
import csv, hashlib, io, json, tarfile
from core.contracts import (CanonicalContract, DomainProof, DomainState,
                            TransitionKind, DistributionKind, evidence_sha, encode)
from verify_core import domain_checker as dc
from verify_core.math_primitives import (bernstein_coefficients, polynomial_eval,
                                        polynomial_integral, PrimitiveError)
from canonical_adapter import parse_raw
from core.contracts import bridge_legacy

VERSION="p1-r1-domain-generator/v1"
MAX_NODES=dc.MAX_CERT_NODES
MAX_EDGES=dc.MAX_CERT_EDGES
MAX_BERNSTEIN_CELLS=256
PILOT_SHA="14b836c65b1b1443378061c64646e144e96d3a4182fb3e12049a7239fda0b577"
SOURCE_SHA="f6811167b40b9161d73aa927f49fa5af8f83f3120645ee5807873252960a01ba"
LEDGER_SHA="341ba97fbc90c086801eaed918f43ce0065d965619e78a067a21596428339dae"
SOURCE_COMMIT="7571304c67250097d8ce25c33e5276901bd2470e"
CONTINUOUS_SHA="bdaf43d623ac34c36943ccf6692e6c2eeb2348186f8c78ac1dc6250d604283a7"
ENTRY_SHA="d9cef223b353d38b4edff0ab9834faf26790ad9d9f570650737c47db08a04f68"

def digest_bytes(b):
    return hashlib.sha256(b).hexdigest()

def stable_hash(o):
    return digest_bytes(json.dumps(o,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode())

def _r(x): return str(x)

def model_mapping(contract):
    """Exact bridge of canonical typed model to independent canonical certificate wire."""
    if type(contract) is not CanonicalContract: raise TypeError("CanonicalContract required")
    m=contract.model; trs=[]
    for t in m.transitions:
        row=dict(id=t.id,kind=t.kind.value,pre=dict(t.pre.counts),post=dict(t.post.counts),
                 label=t.label,weight=None if t.weight is None else _r(t.weight),distribution=None)
        if t.role is not None: row["role"]=t.role
        if t.law is not None:
            d=t.law
            law=dict(kind=d.kind.value,support=[_r(d.lo),None if d.hi is None else _r(d.hi)])
            if d.kind is DistributionKind.EXPONENTIAL: law["rate"]=_r(d.rate)
            if d.kind is DistributionKind.POLYNOMIAL:
                law["coordinates"]="absolute_delay"
                law["pieces"]=[dict(interval=[_r(q.support.lo),_r(q.support.hi)],
                                   coeffs=[_r(k) for k in q.coefficients]) for q in d.pieces]
            row["distribution"]=law
        trs.append(row)
    return dict(places=list(m.places),initial=dict(m.initial.counts),transitions=trs)

@dataclass(frozen=True)
class PolicyResolution:
    contract_sha: str
    source_raw_sha: str
    policy_id: str
    legal_stop_markings: tuple
    external_termination: str
    observation_map: str
    payload_json: str
    @property
    def payload(self):return json.loads(self.payload_json)
    @property
    def sha(self):return digest_bytes(self.payload_json.encode())

def resolve_pilot000_policy(raw: bytes, source_archive: Path, execution_ledger: Path):
    """Reconstruct only the archived specific legacy input historical policy. Explicitly
    binds provenance; does not assert external instrumentation in a real plant.
    This function checks archived original bytes, not old verdict values."""
    if type(raw) is not bytes or digest_bytes(raw)!=PILOT_SHA:
        raise ValueError("only exact historical PILOT-000 bytes accepted")
    arch=Path(source_archive).read_bytes();ledger=Path(execution_ledger).read_bytes()
    if digest_bytes(arch)!=SOURCE_SHA or digest_bytes(ledger)!=LEDGER_SHA:
        raise ValueError("historical policy source/ledger digest mismatch")
    wrap=json.loads(raw);rq=wrap["request"]
    if (set(rq["task"])!={"fault_transitions","completion_transitions","completion_markings","observation"}
        or rq["task"]["observation"]!={"kind":"completion_time_continuous"}
        or rq["domain"]["wire"]!="e4-continuous/v2" or wrap["observation_kind"]!="Q1"):
        raise ValueError("unexpected historical policy source shape")
    rows=list(csv.DictReader(io.StringIO(ledger.decode())))
    rows=[r for r in rows if r["pilot_id"]=="PILOT-000" and r["role"]=="candidate" and r["request_sha256"]==PILOT_SHA]
    if len(rows)!=1 or rows[0]["source_identity"]!=SOURCE_COMMIT or rows[0]["exit"]!="0" or rows[0]["status"]!="OK":
        raise ValueError("historical execution source identity not matched")
    checked={}
    with tarfile.open(fileobj=io.BytesIO(arch),mode="r:gz") as t:
        for member,expected in [("continuous_v2.py",CONTINUOUS_SHA),("subject_entry.py",ENTRY_SHA)]:
            name="implementations/probability/"+member
            content=t.extractfile(name).read()
            if digest_bytes(content)!=expected:raise ValueError(f"source member hash mismatch {member}")
            checked[member]=content.decode().splitlines()
    # Bind exact relevant source lines to the archived source bytes.
    snippets={
      "termination_schema":dict(file="continuous_v2.py",sha256=CONTINUOUS_SHA,lines=[1881,1885],text="\n".join(checked["continuous_v2.py"][1880:1885])),
      "termination_policy":dict(file="continuous_v2.py",sha256=CONTINUOUS_SHA,lines=[2004,2011],text="\n".join(checked["continuous_v2.py"][2003:2011])),
      "terminal_rules":dict(file="continuous_v2.py",sha256=CONTINUOUS_SHA,lines=[2164,2175],text="\n".join(checked["continuous_v2.py"][2163:2175])),
      "external_observation":dict(file="continuous_v2.py",sha256=CONTINUOUS_SHA,lines=[2819,2824],text="\n".join(checked["continuous_v2.py"][2818:2824])),
      "postcompletion_word":dict(file="continuous_v2.py",sha256=CONTINUOUS_SHA,lines=[2794,2797],text="\n".join(checked["continuous_v2.py"][2793:2797])),
      "Q1_and_Bd":dict(file="subject_entry.py",sha256=ENTRY_SHA,lines=[26,42],text="\n".join(checked["subject_entry.py"][25:42])),
    }
    contract=bridge_legacy(parse_raw(raw))
    payload=dict(version=VERSION,policy_id="PILOT-000/archived-completion-time-only/v1",
         input_sha256=contract.semantic_sha,raw_sha256=PILOT_SHA,
         archive_sha256=SOURCE_SHA,ledger_sha256=LEDGER_SHA,
         source_commit=SOURCE_COMMIT,execution_ledger_row={k:rows[0][k] for k in ("pilot_id","role","request_sha256","source_identity","exit","status","attempt_id")},
         semantics={"legal_stop_markings":[],"external_termination":"unavailable",
                    "first_completion_time":"available on first completion, unavailable on noncompletion",
                    "observation_map":"Q1 identity; post-completion word marks are unobservable here only if structural completion is deadlock",
                    "postcompletion_window":"[tau_c,min(tau_c+B_d,H_A)] closed, cannot alter first-fault classification"},
         evidence=snippets,scope="archived simulated wire semantics only; not an instrument audit; full policy requires independent proof that no postcompletion events exist")
    js=json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=False)
    return PolicyResolution(contract.semantic_sha,contract.source_raw_sha,payload["policy_id"],(),
                            "unavailable","first_completion_time_identity",js)

def generate_graph(contract, max_nodes=MAX_NODES, max_edges=MAX_EDGES):
    """Independent BFS on all structural successors through completion states.
    Returns closed certificate or explicit resource/structural open reason."""
    if type(max_nodes) is not int or type(max_edges) is not int or not 1<=max_nodes<=MAX_NODES or not 1<=max_edges<=MAX_EDGES:
        raise ValueError("graph cap outside explicit checker scope")
    m=contract.model; places=m.places; k=contract.task.k_bound
    def vec(mk):
        d=dict(mk.counts);return tuple(d.get(p,0) for p in places)
    def sparse(v):return {p:n for p,n in zip(places,v) if n}
    raw=model_mapping(contract); model_key=dc.domain_model_key(raw)
    start=vec(m.initial)
    if max(start)>k:return None,dict(reason="initial marking exceeds declared k",initial=sparse(start))
    ids={start:"m0"};queue=deque([start]); edges=[];rows=[dict(id="m0",marking=sparse(start))]
    trs=[(t.id,vec(t.pre),vec(t.post)) for t in m.transitions]
    while queue:
        v=queue.popleft()
        for tid,pre,post in trs:
            if not all(x>=a for x,a in zip(v,pre)):continue
            w=tuple(x-a+b for x,a,b in zip(v,pre,post))
            if max(w)>k:return None,dict(reason="structural successor exceeds declared k; not timed violation",src=ids[v],transition=tid,marking=sparse(w),nodes=len(rows),edges=len(edges))
            if w not in ids:
                if len(rows)>=max_nodes:return None,dict(reason="structural node cap",nodes=len(rows),edges=len(edges))
                ids[w]=f"m{len(rows)}";rows.append(dict(id=ids[w],marking=sparse(w)));queue.append(w)
            if len(edges)>=max_edges:return None,dict(reason="structural edge cap",nodes=len(rows),edges=len(edges))
            edges.append(dict(src=ids[v],transition=tid,dst=ids[w]))
    return dict(model_key=model_key,markings=rows,edges=edges),None

def rank_graph(graph, selected=None):
    """Topological decreasing rank on all (or selected) structural edges."""
    nodes=[r["id"] for r in graph["markings"]]
    indeg=dict.fromkeys(nodes,0);out={n:[] for n in nodes}
    for e in graph["edges"]:
        if selected is not None and e["transition"] not in selected:continue
        a,b=e["src"],e["dst"];indeg[b]+=1;out[a].append(b)
    q=deque(n for n in nodes if indeg[n]==0);order=[]
    while q:
        n=q.popleft();order.append(n)
        for b in out[n]:
            indeg[b]-=1
            if indeg[b]==0:q.append(b)
    if len(order)!=len(nodes):return None
    rank={}
    for n in reversed(order):
        rank[n]=max((1+rank[w] for w in out[n]),default=0)
    return rank

def check_task(contract, graph):
    """Completion biconditional over every structural edge from outside Mc,
    including states reached only after completion. Graph already checked."""
    marks={r['id']:tuple(sorted(r['marking'].items())) for r in graph['markings']}
    cm={m.counts for m in contract.task.completion_markings}
    tc=set(contract.task.completion_transitions)
    violations=[];checked=0
    for e in graph['edges']:
        if marks[e['src']] in cm:continue
        checked+=1
        if (e['transition'] in tc)!=(marks[e['dst']] in cm):
            violations.append(dict(edge=e,src=marks[e['src']],dst=marks[e['dst']]))
    comp_nodes=[r['id'] for r in graph['markings'] if marks[r['id']] in cm]
    deadlock=not any(e["src"] in comp_nodes for e in graph["edges"])
    return dict(status="PROVEN" if not violations else "DOMAIN_UNPROVEN",checked_noncompletion_edges=checked,
                violations=violations,completion_nodes=comp_nodes,
                completion_markings_all_structurally_deadlocked=deadlock,
                scope="structural sufficient proof; failed candidate edges not a timed witness")

def check_law(law):
    """Exact law-only qualification; finite polynomial Bernstein certificates."""
    if law.kind is DistributionKind.UNIFORM:
        return dict(status="PROVEN",kind=law.kind.value,lo=_r(law.lo),hi=_r(law.hi),
                    normalization="constant 1/(hi-lo); positive width; exact integral 1")
    if law.kind is DistributionKind.EXPONENTIAL:
        return dict(status="PROVEN",kind=law.kind.value,rate=_r(law.rate),support=["0",None],
                    normalization="positive rate; exact standard law; infinite support not clipped")
    records=[]; total=F(0); ledger_count=0;status="PROVEN";reason=None
    for d in law.pieces:
        lo,hi=d.support.lo,d.support.hi;p=d.coefficients
        try:mass=polynomial_integral(p,lo,hi)
        except PrimitiveError as exc:
            return dict(status="DOMAIN_UNPROVEN",kind=law.kind.value,reason=str(exc))
        total+=mass;pending=[(lo,hi)];cells=[];unresolved=[]
        while pending:
            a,b=pending.pop()
            if ledger_count>=MAX_BERNSTEIN_CELLS:
                unresolved.extend([(str(a),str(b))]+[(str(x),str(y)) for x,y in pending]);break
            ledger_count+=1
            try:betas=bernstein_coefficients(p,a,b)
            except PrimitiveError as exc:
                reason=str(exc);unresolved.append((_r(a),_r(b)));break
            if min(betas)>=0:
                cells.append(dict(interval=[_r(a),_r(b)],bernstein=[_r(v) for v in betas]));continue
            mid=(a+b)/2
            if any(polynomial_eval(p,x)<0 for x in (a,mid,b)):
                x=next(x for x in (a,mid,b) if polynomial_eval(p,x)<0)
                return dict(status="DOMAIN_UNPROVEN",kind=law.kind.value,reason="negative polynomial density witness",
                            witness=dict(point=_r(x),value=_r(polynomial_eval(p,x))),piece=[_r(lo),_r(hi)])
            # Breadth-first refinement makes progress rather than following an
            # irrational-root branch forever; hard cap also bounds depth.
            pending.insert(0,(a,mid));pending.insert(0,(mid,b))
        if unresolved:status="DOMAIN_UNPROVEN"
        records.append(dict(interval=[_r(lo),_r(hi)],coefficients=[_r(x) for x in p],mass=_r(mass),
                            nonnegative_cells=sorted(cells,key=lambda z:F(z['interval'][0])),unresolved=unresolved))
    if total!=1:status="DOMAIN_UNPROVEN";reason="exact mass differs from 1"
    return dict(status=status,kind=law.kind.value,exact_mass=_r(total),pieces=records,
                reason=reason if reason else (None if status=="PROVEN" else "nonnegativity not proved within certificate cap"),
                support_argument="each positive-width piece is a nonzero nonnegative polynomial; finitely many isolated roots do not change closed support")

@dataclass(frozen=True)
class DomainAssessment:
    proof: DomainProof
    payload: dict
    structural_ready: bool
    obligations: tuple

def certify_domain(contract, *, raw_bytes=None, max_nodes=MAX_NODES, max_edges=MAX_EDGES,
                   clock_contract=None, policy_resolution=None, policy_sources=None):
    """Independent certificate generator for canonical canonical contract.
    policy_sources is (source_archive, execution_ledger) and REQUIRED to replay
    a historical resolution; passing a typed assertion alone cannot prove it."""
    if type(contract) is not CanonicalContract:raise TypeError("CanonicalContract required")
    methods=[];obligations=[];payload=dict(version=VERSION,raw_sha256=contract.source_raw_sha,
                  core_semantic_sha256=contract.semantic_sha,joint_key=contract.joint_key,
                  model_sha256=evidence_sha(contract.model),task_sha256=evidence_sha(contract.task),
                  observation_sha256=evidence_sha(contract.observation),
                  raw_binding="NOT_REPLAYED_TYPED_ONLY",bounds_caps=dict(max_nodes=max_nodes,max_edges=max_edges))
    raw_ok=False
    if raw_bytes is not None:
        raw_ok=(type(raw_bytes) is bytes and digest_bytes(raw_bytes)==contract.source_raw_sha
                and bridge_legacy(parse_raw(raw_bytes))==contract)
        if not raw_ok:raise ValueError("raw bytes do not reconstruct exact supplied typed contract")
        payload["raw_binding"]="VERIFIED_EXACT_LEGACY_REPLAY";methods.append("RAW_BINDING")
    raw=model_mapping(contract)
    laws={t.id:({"status":"PROVEN","weight":_r(t.weight),"kind":"immediate"} if t.kind is TransitionKind.IMMEDIATE
            else check_law(t.law)) for t in contract.model.transitions}
    payload["laws"]=laws
    law_ok=all(v["status"]=="PROVEN" for v in laws.values())
    if law_ok:methods.append("STATIC_LAW")
    else:obligations.append("LAW_PROOF_UNRESOLVED")
    graph,err=generate_graph(contract,max_nodes,max_edges);payload["graph"]=graph
    place_bounds=();depth=None;task_ok=False
    if graph is None:
        payload["graph_failure"]=err;obligations.extend(["STRUCTURAL_GRAPH_UNPROVEN","FINITE_DEPTH_UNPROVEN","TASK_EDGE_UNPROVEN"])
    else:
        b2=dc.check_B2(raw,graph,k_bound=contract.task.k_bound);payload["B2"]=b2
        if b2["status"]=="PROVEN_BOUNDED":
            place_bounds=tuple(sorted(b2["bounds"].items()));methods.append("B2")
        else:obligations.append("K_BOUND_UNPROVEN")
        # Optional independent B1 all-ones invariant; failure is only lack of this method.
        one={p:"1" for p in contract.model.places}
        b1cert=dict(model_key=graph["model_key"],weights_by_place={p:dict(one) for p in contract.model.places})
        b1=dc.review_certificate(dc.check_B1,raw,b1cert,k_bound=contract.task.k_bound)
        payload["B1"]={"certificate":b1cert,"verification":b1}
        if b1["status"]=="PROVEN_BOUNDED":methods.append("B1")
        ranks=rank_graph(graph)
        if ranks is not None:
            cert=dict(model_key=graph["model_key"],graph_key=b2["graph_key"],ranks=ranks)
            t1=dc.check_T1(raw,graph,cert)
            payload["T1"]={"certificate":cert,"verification":t1}
            depth=t1["depth_bound"];methods.append("T1")
        # T2 is separately attempted even when T1 is stronger, for evidence.
        zero={t.id for t in contract.model.transitions if t.kind is TransitionKind.IMMEDIATE or t.law.lo==0}
        ranks=rank_graph(graph,zero)
        if ranks is not None:
            cert=dict(model_key=graph["model_key"],graph_key=b2["graph_key"],ranks=ranks,
                      clock_contract=dc.CLOCK_CONTRACT,horizon=_r(contract.task.horizon))
            t2=dc.check_T2(raw,graph,cert,contract.task.horizon,clock_contract=clock_contract)
            payload["T2"]={"certificate":cert,"verification":t2}
            if t2["status"]=="PROVEN_FINITE_DEPTH":
                depth=t2["depth_bound"] if depth is None else min(depth,t2["depth_bound"]);methods.append("T2")
        else:payload["T2"]={"status":"DOMAIN_UNPROVEN","reason":"zero lower bound structural subgraph cyclic; not proof of actual violation"}
        if depth is None:obligations.append("FINITE_DEPTH_UNPROVEN")
        task=check_task(contract,graph);payload["task_edges"]=task
        task_ok=task["status"]=="PROVEN"
        if task_ok:methods.append("TASK_COMPLETION_BICONDITIONAL")
        else:obligations.append("TASK_EDGE_UNPROVEN")
    static_ready=law_ok and graph is not None and bool(place_bounds) and depth is not None and task_ok
    policy_ok=False
    if policy_resolution is not None:
        # Reconstruct from original bytes; do not trust caller's PolicyResolution contents.
        if not raw_ok or policy_sources is None or len(policy_sources)!=2:
            payload["policy"]={"status":"DOMAIN_UNPROVEN","reason":"policy source replay required"}
        else:
            verified=resolve_pilot000_policy(raw_bytes,*policy_sources)
            if policy_resolution!=verified:raise ValueError("policy resolution differs from independent source replay")
            if graph is not None and task_ok and payload["task_edges"]["completion_markings_all_structurally_deadlocked"]:
                policy_ok=True;payload["policy"]={"status":"PROVEN","sha256":verified.sha,"resolution":verified.payload,
                          "postcompletion_event_exclusion_graph_key":payload["B2"]["graph_key"]};methods.append("ARCHIVED_POLICY_PROOF")
            else:payload["policy"]={"status":"DOMAIN_UNPROVEN","reason":"post-completion observation word irrelevance unproven"}
    else:
        payload["policy"]={"status":"DOMAIN_UNPROVEN","reason":"termination and external observation policy not verified"}
    if not policy_ok:
        obligations.extend(contract.pending_semantic_obligations)
        if not contract.pending_semantic_obligations:obligations.append("EXPLICIT_POLICY_EVIDENCE_NOT_VERIFIED")
    if not raw_ok:obligations.append("RAW_SOURCE_BINDING_UNVERIFIED")
    # Structural proof is conditional on the new support and path semantics actually
    # implementing fresh independent age-zero samples as checked in C1.
    if clock_contract!=dc.CLOCK_CONTRACT:
        obligations.append("R1_CLOCK_AND_INDEPENDENCE_CONTRACT_UNCONFIRMED")
    payload["methods"]=methods;payload["obligations"]=list(dict.fromkeys(obligations))
    payload["status"]="PROVEN" if static_ready and not obligations else "DOMAIN_UNPROVEN"
    payload["checker_sha256"]=digest_bytes(Path(dc.__file__).read_bytes())
    payload["generator_sha256"]=digest_bytes(Path(__file__).read_bytes())
    payload["scope"]="R0/R1 structural domain and explicit archived policy; no probability measures or risk"
    ref=stable_hash(payload)
    proof=DomainProof(contract.semantic_sha,DomainState.PROVEN if payload["status"]=="PROVEN" else DomainState.UNPROVEN,
                      tuple(methods),(ref,),place_bounds,depth,";".join(payload["obligations"]))
    return DomainAssessment(proof,payload,static_ready,tuple(payload["obligations"]))

def recheck_domain_payload(contract, declared_payload, declared_proof, *, raw_bytes=None,
                           clock_contract=None, policy_resolution=None, policy_sources=None):
    """Replay domain proof from source bytes and compare exact evidence incl. all
    payload hashes; makes a candidate's asserted DomainProof insufficient."""
    if type(declared_payload) is not dict or type(declared_proof) is not DomainProof:
        raise ValueError("typed DomainProof plus evidence payload required")
    caps=declared_payload.get("bounds_caps")
    if type(caps) is not dict or set(caps)!={"max_nodes","max_edges"}:
        raise ValueError("invalid certificate cap record")
    actual=certify_domain(contract,raw_bytes=raw_bytes,max_nodes=caps["max_nodes"],
                          max_edges=caps["max_edges"],clock_contract=clock_contract,
                          policy_resolution=policy_resolution,policy_sources=policy_sources)
    if stable_hash(declared_payload)!=stable_hash(actual.payload) or declared_proof!=actual.proof:
        raise ValueError("domain evidence differs from independent regeneration")
    return actual
