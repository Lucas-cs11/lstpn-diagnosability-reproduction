"""Additional independent gate for using corrected-pilot policy in source-qualified decision.

The archived quantized backend may refuse noncompletion rather than project an
ordinary missing-value bin. Therefore no source-map equivalence is claimed for a
new reconstruction containing any feasible noncompletion, incomplete post-window
or unexpanded region. Support, not just positive mass, must prove completion.
"""
from core.contracts import Termination,bridge_legacy
from canonical_adapter import parse_raw
from verify_r1.tree_checker import verify_tree
from verify_r4.original100_policy import verify_original100_policy

def verify_completed_policy_trees(raw, archive_path, resolution, support, mass):
    try:
        if not verify_original100_policy(raw,archive_path,resolution):return False
        c=bridge_legacy(parse_raw(raw))
        if support.contract!=c or mass.contract!=c or support.mode!='SUPPORT' or mass.mode!='MASS':return False
        if support.policy!=mass.policy:return False
        p=support.policy
        if (p.legal_stop_markings,p.completion_time_available,p.termination_observable,p.include_record_end_zero)!=((),True,False,True):return False
        if p.scope!='SOURCE_EVIDENCE_PENDING_CHECK' or p.provenance_refs!=(resolution.sha,):return False
        for tree in (support,mass):
            v=verify_tree(tree,semantic_sha=c.semantic_sha,expected_policy=p)
            if v.status!='PASS' or v.reasons or v.partition_passes!=len(tree.expansions):return False
            for n in tree.leaves:
                if n.phase=='TIE_ZERO' and tree.mode=='MASS':continue
                if n.phase!='TERMINAL' or n.region.termination is not Termination.COMPLETE or n.region.first_completion is None or not n.record_complete:return False
                # Structural completion deadlock is separately proved by the
                # archive policy resolver. Explicitly forbid any post-firing.
                last=n.region.history[-1]
                if last.transition_id not in c.task.completion_transitions or last.after not in c.task.completion_markings:return False
                if any(s.after in c.task.completion_markings for s in n.region.history[:-1]):return False
        return True
    except Exception:return False
