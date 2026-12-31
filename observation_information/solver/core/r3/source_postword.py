"""Propose observation map for an exact archived post-completion word policy."""
from core.contracts import evidence_sha,bridge_legacy,Termination,Class,TimePrecision
from canonical_adapter import parse_raw
from verify_r1.tree_checker import verify_tree
from r2_evidence.historical_policy_audit.resolve_archive_policy import resolve
from core.r3.source_postword_types import SourceProjection,SourceProjectionRow

def project_postword(tree,raw):
    c=bridge_legacy(parse_raw(raw))
    if tree.mode!='MASS' or tree.contract!=c or c.observation.precision is not TimePrecision.EXACT:
        raise ValueError('exact Q1 MASS tree with raw input binding required')
    tv=verify_tree(tree,semantic_sha=c.semantic_sha,expected_policy=tree.policy)
    if tv.status=='FAIL' or tv.reasons or tv.partition_passes!=len(tree.expansions):
        raise ValueError('unverified R1 history partition')
    rule=resolve(raw)
    if (rule.get('projection'),rule.get('status'))!=('POSTCOMPLETION_WORD_TIME_JOINT','SOURCE_POLICY_RECONSTRUCTED_PENDING_R1_R2_RECHECK'):
        raise ValueError('exact archived post-word observation policy required')
    p=tree.policy;resolved=rule['policy']
    if (p.legal_stop_markings,p.completion_time_available,p.termination_observable,p.include_record_end_zero)!=(tuple(resolved['legal_stop_markings']),resolved['completion_time_available'],resolved['termination_observable'],resolved['include_record_end_zero']):
        raise ValueError('R1 policy disagrees with exact archive rule')
    ref=rule['evidence_sha256'];joint=evidence_sha(('r2-source-projection/postcompletion-word-time/v1',c.joint_key,ref))
    rows=[];complete=tv.status=='PASS'
    for n in tree.leaves:
        r=n.region;kind='UNRESOLVED';fc=None;word=None;cid=None;steps=()
        if n.phase=='TIE_ZERO':kind='TIE_ZERO'
        elif n.phase=='FRONTIER':complete=False
        elif n.phase=='TERMINAL':
            if r.first_completion is None:
                if r.termination is Termination.COMPLETE:raise ValueError('terminal missing first-completion')
                kind='MISSING_TIME'
            elif r.termination is Termination.COMPLETE:
                if n.record_complete:
                    i=next(j for j,s in enumerate(r.history) if s.transition_id in c.task.completion_transitions)
                    cid=r.history[i].id;fc=r.first_completion
                    word=tuple(s.observed_label for s in r.history[i+1:] if s.observed_label is not None)
                    steps=tuple(s.id for s in r.history[i+1:]);kind='AFFINE_TIME_WORD'
                else:complete=False
            else:raise ValueError('invalid terminal completion state')
        else:raise ValueError('unknown R1 leaf')
        rows.append(SourceProjectionRow(r.id,evidence_sha(r),r.event_class,kind,fc,word,cid,steps))
    return SourceProjection(c.source_raw_sha,c.semantic_sha,c.joint_key,ref,joint,tree.run_key,evidence_sha(tree),tuple(rows),complete)
