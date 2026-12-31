"""Reconcile recovered archived wire rules with separately scoped symbolic path and support/path-probability mass tree.
No formal promotion of role-bound historical source into per-run proof."""
from dataclasses import dataclass
from core.contracts import ObsDimension
from r2_evidence.historical_policy_audit.resolve_archive_policy import resolve
from r2_evidence.historical_policy_audit.audit_policy import ANCHORS
import hashlib

@dataclass(frozen=True)
class PolicyCorroboration:
    status:str
    source_evidence_ref:str|None
    source_projection:str|None
    declared_scenario_matches_source_rule:bool|None
    caveat:str

def corroborate(tree,raw):
    h=hashlib.sha256(raw).hexdigest()
    if h not in {a[1] for a in ANCHORS.values()}:
        return PolicyCorroboration('NOT_REVIEWED_BY_NEW_POLICY_AUDIT',None,None,None,'PILOT-000 independently source-resolved or no exact raw reviewed in this supplementary audit')
    row=resolve(raw)
    st=row['status'];reason=row.get('reason','')
    if st=='POLICY_UNRESOLVED':
        return PolicyCorroboration(st,None,None,None,reason)
    expected=row['policy'];p=tree.policy;o=tree.contract.observation;proj=row['projection']
    a=(p.legal_stop_markings,p.completion_time_available,p.termination_observable,p.include_record_end_zero)==((),expected['completion_time_available'],expected['termination_observable'],expected['include_record_end_zero'])
    b=(proj=='COMPLETION_TIME_ONLY' and o.dimensions==(ObsDimension.TIME,)) or (proj=='PREFIX_WORD_TIME_JOINT' and o.dimensions==(ObsDimension.WORD,ObsDimension.TIME))
    return PolicyCorroboration(st,row['evidence_sha256'],proj,a and b,reason)
