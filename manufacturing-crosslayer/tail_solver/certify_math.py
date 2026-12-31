"""Separate candidate C0-C6 mathematical gate. C7 must be created from actual
supervised process receipt. Never claims frozen R4's original output.
"""
from pathlib import Path
from fractions import Fraction as F
from hashlib import sha256
import json,sys,re
from canonical_model import load_model
from project import project,serial
from independent_mass import verify_caps
from witness import witness
from structural import inspect_graph
from core.contracts import Stage,ProofNode,ProofGraph,evidence_sha,Applicability,Tri,Verdict,Interval,ExecutionStatus
from core.decide import evaluate_math
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'independent'))
from independent_c0c3 import Net,Unknown

def freeze(x):
    if type(x) in (list,tuple):return tuple(freeze(v) for v in x)
    if type(x) is dict:return {k:freeze(v) for k,v in x.items()}
    return x

def digest(p):return sha256(p.read_bytes()).hexdigest()
def read_receipt(d,tag):
    p=d/(tag+'.receipt.json');r=json.loads(p.read_bytes())
    if not r['complete'] or r['exit']!=0 or r['timed']:raise ValueError('actual support process incomplete')
    if F(r['cpu_s'])>F(r['cpu_cap']) or F(r['wall_s'])>F(r['wall_cap']):raise ValueError('actual support resource limit')
    for key,name in [('request_sha','request.json'),('header_sha','model.hpp'),('exe_sha','enum' if tag=='subject' else 'ref'),('stdout_sha',tag+'.stdout'),('stderr_sha',tag+'.stderr'),('result_sha',tag+'.csv')]:
        if r[key]!=digest(d/name):raise ValueError('support receipt mismatch '+key)
    log=(d/(tag+'.stdout')).read_text().split()
    stats={a.split('=')[0]:int(a.split('=')[1]) for a in log}
    if not stats['complete'] or stats['records']<=0:raise ValueError('support coverage summary')
    return r,stats

def evaluate(d):
    raw=(d/'request.json').read_bytes();c,m=load_model(raw)
    # Both subject and reference input must be this exact independently
    # reconstructed header, not a caller-provided generated substitute.
    from canonical_model import header
    if header(m)!=(d/'model.hpp').read_text():raise ValueError('header mismatch')
    r,a=read_receipt(d,'subject');s,b=read_receipt(d,'reference')
    if a!=b or r['result_sha']!=s['result_sha']:raise ValueError('independent full support replay mismatch')
    c,leaves,cap,pe,gamma=project(raw,d/'subject.csv',d/'reference.csv')
    if len(leaves)!=a['records']:raise ValueError('incomplete leaf list')
    structural=inspect_graph(raw)
    boxes={};attempts=[0,0]
    # Generic witness producer; no manually chosen model ID or case-specific sequence.
    net=Net(raw)
    for leaf in leaves:
        cl=leaf.class_id
        if 'H'+str(cl) in boxes or attempts[cl]>=32:continue
        attempts[cl]+=1
        try:
            box=witness(raw,leaf.path,cl);net.verify_box(**box)
        except (ValueError,AssertionError):continue
        boxes['H'+str(cl)]=box
        # dictionary keys are class strings; distinct integer lookup below
        if len(boxes)==2:break
    q=net.qualify(boxes,cap=c.budget.max_nodes)
    if any(q['graph'][k]!=v for k,v in structural.items()):raise ValueError('independent structural graph differs')
    if a['expanded']+q['graph']['markings']>c.budget.max_nodes or a['splits']>c.budget.max_splits:
        raise ValueError('aggregate structural+support budget')
    if q['graph']['depth']>c.budget.max_depth:raise ValueError('structural depth')
    checked=verify_caps(leaves,cap)
    # Recompute the single frozen R0 mathematical evaluator. No separate
    # threshold comparison in this candidate.
    p=c.decision;decision=evaluate_math(Applicability.POSITIVE,Tri.YES,p.pi0,p.pi1,p.epsilon,p.gamma,Interval(*pe),Interval(*gamma))
    # Separate C0-C6 certificate graph. Raw payloads, independent reference
    # results, full support tables and positive boxes all remain available.
    # A complete graph alone never grants formal validity.
    out=dict(request_sha=sha256(raw).hexdigest(),semantic_sha=c.semantic_sha,joint_key=c.joint_key,
        source_scope='EXPLICIT_DECLARED_SOURCE_POLICY_AND_STATIC_DOMAIN',c0c3=q,subject_structural=structural,positive_boxes=boxes,
        support=a,support_sha=r['result_sha'],subject_support_receipt=r,reference_support_receipt=s,
        conditional_caps=serial(cap),independent_caps=serial(checked),pe=list(map(str,pe)),gamma=list(map(str,gamma)),
        decision=dict(a_p=decision.a_p.value,v_c=decision.v_c.value,v_p=decision.v_p.value,reason=decision.reason),
        candidate_status=ExecutionStatus.CERTIFIED.value if decision.v_p is not Verdict.UNKNOWN else ExecutionStatus.RESOURCE_LIMIT.value,
        scope='NEW_TAIL_C0_C6_CANDIDATE_PENDING_OPERATING_SYSTEM_C7_AND_FULL_QUALIFICATION')
    payload=[
      (Stage.INPUT,'tail-explicit-canonical/v1',(out['request_sha'],c, q['C0'])),
      (Stage.FIRING,'tail-structural-support/v1',(q['graph'],a,r['result_sha'])),
      (Stage.PARTITION,'tail-independent-support-completeness/v1',(a,b,r['result_sha'],s['result_sha'])),
      (Stage.MASS,'tail-positive-class-affine-boxes/v1',(q['boxes'],q['q0'],q['q1'],boxes)),
      (Stage.PROJECTION,'tail-common-observation-envelope/v1',(r['result_sha'],serial(cap))),
      (Stage.RISK,'tail-independent-conditional-mass-bound/v1',(serial(checked),pe,gamma,p)),
      (Stage.DECISION,'r4-single-frozen-R0-decision/v1',(decision,p,pe,gamma,q['q0'],q['q1']))]
    nodes=[]
    for st,rule,data in payload:
        nodes.append(ProofNode(c.semantic_sha,st,rule,(nodes[-1].id,) if nodes else (),evidence_sha(freeze(data))))
    g=ProofGraph(c.semantic_sha,tuple(nodes))
    out['proof_graph']=[dict(id=n.id,stage=n.stage.value,rule=n.rule_id,parents=list(n.parents),payload_sha=n.payload_sha256) for n in g.nodes]
    return out

def verify(d,out):
    try:return evaluate(d)==out
    except (ValueError,AssertionError,KeyError,TypeError):return False

if __name__=='__main__':
    d=Path(sys.argv[1]).resolve();out=evaluate(d)
    (d/'mathematical-candidate.json').write_text(json.dumps(out,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    print(d.name,out['decision'],out['pe'],out['gamma'],out['conditional_caps']['upper'])
