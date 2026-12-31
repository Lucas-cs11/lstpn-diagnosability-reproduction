"""Narrow actual Bpost Q1 source-domain resolver and independent record gate.

No probability verdict. Does not modify or promote the fixed conditional observation projection and risk
transport. The caller must use a fresh source-referenced ReplayPolicy, complete
verified support/MASS trees and verified post-word C4 before formal promotion.
"""
from pathlib import Path
from hashlib import sha256
from fractions import Fraction as F
from collections import deque
import json,csv,io,tarfile
from core.contracts import bridge_legacy,evidence_sha,ObsDimension,TimePrecision,Termination,Affine,Constraint,Interval
from canonical_adapter import parse_raw
from verify_r1.domain import PolicyResolution
from verify_r1.tree_checker import verify_tree
from verify_r1.exact_feasibility import feasible
from verify_r3.projection_checker import verify_projection
from verify_r3.source_postword_checker import verify_source_projection
from r2_evidence.historical_policy_audit.resolve_archive_policy import resolve as resolve_r3_source
import r2_evidence.historical_policy_audit.audit_policy as historical_audit

RAW_SHA='1b0237da4a995ee1becb4857cc6281fca62a6d6920c5076a719748de0842e9da'
ARCHIVE_SHA='a69ad37c39e91fac65f43dae0a9fee09748067ef4ef72a3d578f680c8e9e7937'
SOURCE_SHA='87ae9f08309433261114a9c7e9f624f3aa61478f822b779a63f94be28c88ed47'
SOURCE_COMMIT='46f3424fd6e1ed100ece57c918e2435fb056cedb'
LEDGER_SHA='194e4ec03298e43058afe347683e0978ae572adebc713a8003c0427bb55d1117'
RESULT_SHA='718a1a8be2afb421795aad470774ab3637bb0a23d04e2d3ae1a1c9574b9623c3'
R3_SOURCE_MAP_REF='f2fc2a86963adcfda96e9aa5e6d7ec6b2c47d4e1b5645f638c73a9486b150fa8'
SCOPE='ARCHIVED_BPOST_Q1_SOURCE_POLICY_AND_COMPLETE_RECORDS'
DEFAULT_ARCHIVE=Path(historical_audit.__file__).resolve().parent/'source_archives/archived-postcompletion-observation-source-evidence.tar.gz'
sha=lambda b:sha256(b).hexdigest()

def require(v,m):
    if not v:raise ValueError(m)
def mark(d):return tuple(sorted((k,v) for k,v in d.items() if v))
def _structural(r):
    initial=mark(r['model']['initial']);cm={mark(x) for x in r['task']['completion_markings']};tc=set(r['task']['completion_transitions'])
    todo=deque([initial]);seen={initial};edges=[];outs=[];K=r['domain']['k_bound']
    while todo:
        a=todo.popleft();d=dict(a)
        for t in r['model']['transitions']:
            if not all(d.get(k,0)>=v for k,v in t['pre'].items()):continue
            q=d.copy()
            for k,v in t['pre'].items():q[k]-=v
            for k,v in t['post'].items():q[k]=q.get(k,0)+v
            require(max(q.values(),default=0)<=K,'structural bound')
            b=mark(q);e=(a,t['id'],b,t['label'],t['kind']);edges.append(e)
            if a in cm:outs.append(e)
            else:require((t['id'] in tc)==(b in cm),'completion boundary mismatch')
            if b not in seen:
                require(len(seen)<1024,'structural budget');seen.add(b);todo.append(b)
    indeg=dict.fromkeys(seen,0);out={x:[] for x in seen}
    for a,t,b,_,_ in edges:indeg[b]+=1;out[a].append(b)
    queue=deque(x for x,v in indeg.items() if v==0);ranked=0
    while queue:
        a=queue.popleft();ranked+=1
        for b in out[a]:
            indeg[b]-=1
            if not indeg[b]:queue.append(b)
    require(ranked==len(seen) and initial not in cm and cm<=seen,'bounded structural completion')
    require(bool(outs),'source Bpost requires outgoing completion edges; no deadlock assumption')
    return {'node_count':len(seen),'edge_count':len(edges),'completion_outgoing':[[dict(a),t,dict(b),label,kind] for a,t,b,label,kind in outs],
            'completion_markings':[dict(x) for x in sorted(cm)],'acyclic':True}

def resolve_bpost_policy(raw,archive_path=DEFAULT_ARCHIVE):
    require(type(raw) is bytes and sha(raw)==RAW_SHA,'unknown exact Bpost request')
    blob=Path(archive_path).read_bytes();require(sha(blob)==ARCHIVE_SHA,'closure archive mismatch')
    needed={'SHA256SUMS','execution_ledger.csv','source_versions.json','versions/identities.txt','versions/46f3424.tar.gz',
            'worker.py','inputs/R_Bpost_Q1/request.json','run_closure_results/R_Bpost_Q1/subject/result.json','run_closure_results/R_Bpost_Q1/subject/receipt.json'}
    members={}
    with tarfile.open(fileobj=io.BytesIO(blob),mode='r:gz') as t:
        for m in t:
            if m.isfile():
                # Closure archive has a single wrapping root or direct members.
                n=m.name.removeprefix('./')
                if n not in needed:
                    n=n.split('/',1)[1] if '/' in n else n
                if n in needed:
                    require(n not in members,'duplicate closure member');members[n]=t.extractfile(m).read()
    require(members.keys()==needed,'missing closure members')
    manifest={}
    for ln in members['SHA256SUMS'].decode().splitlines():
        h,p=ln.split(maxsplit=1);p=p.strip().lstrip('*').removeprefix('./')
        require(p not in manifest,'duplicate manifest');manifest[p]=h
    for k,v in members.items():
        if k!='SHA256SUMS':require(sha(v)==manifest[k],'closure member hash mismatch '+k)
    require(members['inputs/R_Bpost_Q1/request.json']==raw,'archived raw mismatch')
    require(sha(members['execution_ledger.csv'])==LEDGER_SHA,'closure ledger mismatch')
    source=members['versions/46f3424.tar.gz'];require(sha(source)==SOURCE_SHA,'final source snapshot mismatch')
    require(json.loads(members['source_versions.json'])['run_closure_results']==SOURCE_COMMIT,'run group source mismatch')
    require(any(ln.startswith(SOURCE_COMMIT+' ') for ln in members['versions/identities.txt'].decode().splitlines()),'source commit record missing')
    worker=members['worker.py'];require(b'versions/candidate' in worker and b'result=solve_subject(**args)' in worker and b'request SHA-256 mismatch' in worker,'worker role routing mismatch')
    rules={}
    with tarfile.open(fileobj=io.BytesIO(source),mode='r:gz') as t:
        for k in ('continuous_v2.py','subject_entry.py'):
            rules[k]=t.extractfile('implementations/probability/'+k).read()
    rr=rules['continuous_v2.py'];entry=rules['subject_entry.py']
    needles=[b"nm_raw = task.get('normal_termination_markings', [])",b"record_leaf(s, 'first_completion', 'z_c')",b"record_leaf(s, 'normal_termination', 'z_e'",b"record_leaf(s, 'deadlock', 'z_d')",b"interval [tau_c, min{tau_c+B_d, horizon}].",b"'word_rule': 'visible labels of the post-completion events, in order'",b"key = 'completion_time:unavailable'",b"if word_mass is not None:"]
    for token in needles:require(token in rr,'archived policy rule missing '+repr(token))
    require(b'Q1(t)=t' in entry and b'B_d' in entry,'Q1 identity source rule missing')
    rows=list(csv.DictReader(io.StringIO(members['execution_ledger.csv'].decode())))
    rows=[v for v in rows if v['pilot_id']=='R_Bpost_Q1' and v['role']=='subject' and v['version']==SOURCE_COMMIT and v['request_sha256']==RAW_SHA]
    require(len(rows)==1,'exact closure subject row missing')
    row=rows[0]; rec=members[row['receipt_path']];result_bytes=members[row['result_path']];receipt=json.loads(rec);result=json.loads(result_bytes)
    require(row['exit']=='0' and row['status']=='OK' and receipt['exit']==0 and receipt['status']=='OK' and receipt['role']=='subject' and receipt['pilot_id']=='R_Bpost_Q1' and receipt['request_sha256']==RAW_SHA and str(receipt['pid'])==row['pid'] and receipt['result_sha256']==row['result_sha256']==sha(result_bytes)==RESULT_SHA,'exact receipt/ledger/source mismatch')
    w=json.loads(raw);rq=w['request'];c=bridge_legacy(parse_raw(raw))
    require(w['observation_kind']=='Q1' and w['b_d']=='1' and rq['domain']['B_d']=='1' and rq['domain']['wire']=='e4-continuous/v2','unexpected exact source wire')
    require(set(rq['task'])=={'fault_transitions','completion_transitions','completion_markings','observation'} and rq['task']['observation']=={'kind':'completion_time_continuous'},'source task schema drift')
    require(c.observation.dimensions==(ObsDimension.TIME,) and c.observation.precision is TimePrecision.EXACT,'frozen legacy canonical type drift')
    graph=_structural(rq); joint=result['evidence']['engine']['joint_window']
    require(joint['B_d']=='1' and joint['status']=='EXACT' and all(F(v)==0 for v in joint['unresolved_mass'].values()) and bool(joint['leaves']),'actual window observation incomplete')
    require(all(x['status']=='EXACT' and F(x['unresolved_mass'])==0 and bool(x['words']) for x in joint['leaves']),'actual post-word density incomplete')
    out=result['evidence'];require(out['b_d']=='1' and out['observation_kind']=='Q1' and F(out['engine']['leaf_mass'])==1 and F(out['engine']['frontier_mass'])==0,'actual completed probability record missing')
    # Reopen historical adapter source to preserve observation projection and risk source-map key rather than
    # silently replacing it with the legacy time-only canonical joint key.
    old=resolve_r3_source(raw)
    require(old.get('projection')=='POSTCOMPLETION_WORD_TIME_JOINT' and old['raw_sha256']==RAW_SHA and old['evidence_sha256']==R3_SOURCE_MAP_REF,'R3 source policy identity differs')
    jkey=evidence_sha(('r2-source-projection/postcompletion-word-time/v1',c.joint_key,R3_SOURCE_MAP_REF))
    payload={'version':'r4-bpost-q1-source-only/v1','policy_id':'Bpost-Q1-actual-closure-source/v1','archive_sha256':ARCHIVE_SHA,'source_snapshot_sha256':SOURCE_SHA,
             'source_commit':SOURCE_COMMIT,'source_rule_sha256':{k:sha(v) for k,v in rules.items()},'worker_sha256':sha(worker),'ledger_sha256':LEDGER_SHA,
             'receipt_sha256':sha(rec),'result_sha256':RESULT_SHA,'attempt_id':row['attempt_id'],'raw_sha256':RAW_SHA,'input_sha256':c.semantic_sha,'legacy_joint_key':c.joint_key,
             'r3_source_policy_ref':R3_SOURCE_MAP_REF,'r3_source_joint_key':jkey,
             'structural_graph':graph,'semantics':{'legal_stop_markings':[],'external_termination':'unavailable','completion_time_available':True,'termination_observable':False,'closed_record_endpoint':True,
             'observation':'joint exact first-completion time and visible post-completion word','window':'closed [tau_c,min(tau_c+B_d,H_A)]','classification':'frozen at first completion'},
             'scope':SCOPE,'note':'Snapshot/ledger/receipt source association; no independent per-attempt immutable source-tree digest. Domain requires fresh complete support/MASS observation records and checked C4 map.'}
    return PolicyResolution(c.semantic_sha,RAW_SHA,payload['policy_id'],(),'unavailable','Q1_POSTCOMPLETION_WORD_TIME_JOINT',json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False))

def verify_bpost_policy(raw,archive_path,resolution):
    try:return type(resolution) is PolicyResolution and resolution==resolve_bpost_policy(raw,archive_path)
    except Exception:return False

def _minus(a,b):
    x=dict(a.terms)
    for k,v in b.terms:x[k]=x.get(k,F(0))-v
    return Affine(a.offset-b.offset,tuple(sorted((k,v) for k,v in x.items() if v)))

def _provable_le(a,b,r):
    # Prove over entire closed support, not a concrete replay witness.
    cut=Constraint('independent_bpost_window_negation',_minus(b,a),'<')
    return feasible(r.support_constraints+(cut,),tuple(x.id for x in r.samples)).status=='INFEASIBLE'

def verify_bpost_policy_trees(raw,archive_path,resolution,support,mass):
    try:
        if not verify_bpost_policy(raw,archive_path,resolution):return False
        c=bridge_legacy(parse_raw(raw))
        if support.contract!=c or mass.contract!=c or support.mode!='SUPPORT' or mass.mode!='MASS' or support.policy!=mass.policy:return False
        p=support.policy
        if (p.legal_stop_markings,p.completion_time_available,p.termination_observable,p.include_record_end_zero,p.scope,p.provenance_refs)!=((),True,False,True,'SOURCE_EVIDENCE_PENDING_CHECK',(resolution.sha,)):return False
        labels={t.id:t.label for t in c.model.transitions};completions=set(c.task.completion_markings)
        for tree in (support,mass):
            v=verify_tree(tree,semantic_sha=c.semantic_sha,expected_policy=p)
            if v.status!='PASS' or v.reasons or v.partition_passes!=len(tree.expansions):return False
            if not any(n.phase=='TERMINAL' for n in tree.leaves):return False
            for n in tree.leaves:
                if n.phase=='TIE_ZERO' and tree.mode=='MASS':continue
                r=n.region
                if n.phase!='TERMINAL' or r.termination is not Termination.COMPLETE or r.first_completion is None or not n.record_complete:return False
                indices=[i for i,s in enumerate(r.history) if s.before not in completions and s.after in completions]
                if not indices:return False
                i=indices[0];tc=r.history[i]
                if tc.transition_id not in c.task.completion_transitions or tc.firing_time!=r.first_completion:return False
                start=r.first_completion;end=Affine(start.offset+c.task.B_d,start.terms);horizon=Affine(c.task.horizon)
                if not _provable_le(end,horizon,r):return False
                for s in r.history[i+1:]:
                    if s.observed_label!=labels[s.transition_id] or not _provable_le(start,s.firing_time,r) or not _provable_le(s.firing_time,end,r) or not _provable_le(s.firing_time,horizon,r):return False
        return True
    except Exception:return False

def verify_bpost_formal_gate(raw,archive_path,resolution,support,mass,r2,projection,*,expected_splits):
    """Source-specific policy+record+C4 conjunctive gate. Not a verdict."""
    try:
        if not verify_bpost_policy_trees(raw,archive_path,resolution,support,mass):return False
        if projection.source_scope!='SOURCE_POLICY_BOUND_CONTINUOUS_POSTWORD' or projection.source_map is None or not projection.source_map.complete:return False
        if projection.joint_key!=resolution.payload['r3_source_joint_key'] or projection.source_map.source_policy_ref!=resolution.payload['r3_source_policy_ref']:return False
        if not verify_source_projection(mass,raw,projection.source_map):return False
        if projection.unresolved!=Interval(F(0),F(0)):return False
        if any(x.method=='UNRESOLVED' for x in projection.paths):return False
        return verify_projection(mass,r2,raw,projection,expected_splits=expected_splits,source_postword=True)
    except Exception:return False
