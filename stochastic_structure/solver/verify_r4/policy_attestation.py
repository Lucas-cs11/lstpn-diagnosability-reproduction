"""Formal source-policy gate: no Boolean attestation and no guessed defaults.
Immutable support and path structural proof is checked again. An independent source resolver
supplies only the missing external semantics. The certified verification binding is separate from
the frozen legacy canonical model identity.
"""
from dataclasses import dataclass
from pathlib import Path
from hashlib import sha256
from core.contracts import (evidence_sha,bridge_legacy,DomainState,Marking)
from canonical_adapter import parse_raw
from core.r1.semantics import ReplayPolicy
from verify_r1.domain import recheck_domain_payload,resolve_pilot000_policy,stable_hash
from verify_core.domain_checker import CLOCK_CONTRACT
ROOT=Path(__file__).resolve().parents[1]
DEFAULT_ARCHIVE=ROOT/'r4_evidence/source_archives/historical-probability-models.tar.gz'
POLICY_OBLIGATIONS={'LEGAL_TERMINATION_POLICY_UNSPECIFIED','EXTERNAL_TERMINATION_OBSERVATION_UNSPECIFIED'}
@dataclass(frozen=True)
class PolicyAttestation:
    raw_sha:str
    request_sha:str
    semantic_sha:str
    policy_key:str
    formal_joint_key:str
    source_scope:str
    domain_ref:str
    resolution:object
    replay_policy:ReplayPolicy
    @property
    def proof_ref(self):return evidence_sha(self)

def ck(b,m):
    if not b:raise ValueError(m)
def _static(raw,contract,domain,policy_sources=None):
    ck(bridge_legacy(parse_raw(raw))==contract,'raw/core identity')
    if policy_sources is not None:
        res=resolve_pilot000_policy(raw,*policy_sources)
        d=recheck_domain_payload(contract,domain.payload,domain.proof,raw_bytes=raw,clock_contract=CLOCK_CONTRACT,policy_resolution=res,policy_sources=policy_sources)
        ck(d==domain and d.proof.state is DomainState.PROVEN,'pinned original PILOT domain')
        return d
    d=recheck_domain_payload(contract,domain.payload,domain.proof,raw_bytes=raw,clock_contract=CLOCK_CONTRACT)
    ck(d==domain and d.structural_ready and set(d.obligations)<=POLICY_OBLIGATIONS,'unproved structural/law/task/finite-depth domain')
    ck(d.payload['raw_binding']=='VERIFIED_EXACT_LEGACY_REPLAY','proof raw binding')
    return d

def make_attestation(raw,contract,policy,domain,*,historical_archive=None,policy_sources=None,source_postword=False,explicit_wrapper=None):
    """Generate source attestation from exact source, not a supplied claim.
    The returned transport is independently regenerated at verification."""
    d=_static(raw,contract,domain,policy_sources=policy_sources)
    if source_postword:
        ck(explicit_wrapper is None and policy_sources is None,'incompatible source policy routes')
        from verify_r4.bpost_policy import resolve_bpost_policy,verify_bpost_policy,DEFAULT_ARCHIVE as BPOST_ARCHIVE
        resolution=resolve_bpost_policy(raw)
        ck(verify_bpost_policy(raw,BPOST_ARCHIVE,resolution),'Bpost actual archive source policy not independently established')
        expected=ReplayPolicy((),True,False,True,(resolution.sha,),'SOURCE_EVIDENCE_PENDING_CHECK')
        ck(policy==expected,'Bpost policy mismatch')
        req=sha256(raw).hexdigest();scope='ARCHIVED_BPOST_Q1_SOURCE_POLICY_AND_COMPLETE_RECORDS'
    elif explicit_wrapper is not None:
        from verify_r4.explicit_policy import resolve_explicit,verify_explicit_domain
        eraw,expected,assessment=resolve_explicit(explicit_wrapper)
        ck(assessment.proof.state is DomainState.PROVEN and verify_explicit_domain(explicit_wrapper,assessment),'explicit policy/domain not independently proved')
        resolution=(assessment.proof,stable_hash(assessment.payload),assessment.source.policy_sha,assessment.source.declaration,assessment.source.joint_key)
        ck(eraw==raw and expected==policy,'explicit wrapper policy/raw binding')
        req=sha256(explicit_wrapper).hexdigest();scope='EXPLICIT_DECLARED_SOURCE_POLICY_AND_STATIC_DOMAIN'
        # Explicit source syntax requires actual application semantics; no postword or obs mark silently erased.
    elif policy_sources is not None:
        resolution=resolve_pilot000_policy(raw,*policy_sources)
        expected=ReplayPolicy((),True,False,True,(resolution.sha,),'SOURCE_EVIDENCE_PENDING_CHECK')
        ck(policy==expected,'PILOT source policy mismatch')
        req=sha256(raw).hexdigest();scope='PINNED_PILOT000_SOURCE_AND_STATIC_DOMAIN'
    else:
        arch=Path(historical_archive) if historical_archive else DEFAULT_ARCHIVE
        ck(arch.is_file(),'historical source archive is required')
        from verify_r4.original100_policy import resolve_original100_policy,verify_original100_policy
        resolution=resolve_original100_policy(raw,arch)
        ck(verify_original100_policy(raw,arch,resolution),'original100 policy independent verification')
        expected=ReplayPolicy((),True,False,True,(resolution.sha,),'SOURCE_EVIDENCE_PENDING_CHECK')
        ck(policy==expected,'frozen corrected pilot policy mismatch')
        req=sha256(raw).hexdigest();scope='FROZEN_CORRECTED_ORIGINAL100_SOURCE_POLICY'
    # The mathematical measure key includes source semantics, not priors or
    # the particular source ledger row. Provenance remains in proof_ref.
    pkey=evidence_sha(('r4-policy/v1',policy.legal_stop_markings,policy.completion_time_available,
                      policy.termination_observable,policy.include_record_end_zero,'ARCHIVED_POSTCOMPLETION_WORD_TIME_JOINT' if source_postword else contract.observation.map_id))
    if source_postword:
        mapped=resolution.payload['r3_source_joint_key']
    else:mapped=contract.joint_key
    jkey=evidence_sha(('r4-formal-joint/v1',mapped,pkey))
    return PolicyAttestation(contract.source_raw_sha,req,contract.semantic_sha,pkey,jkey,scope,
                             stable_hash(domain.payload),resolution,policy)

def verify_attestation(raw,contract,policy,domain,attestation,*,historical_archive=None,policy_sources=None,source_postword=False,explicit_wrapper=None):
    ck(type(attestation) is PolicyAttestation,'typed source attestation required')
    expected=make_attestation(raw,contract,policy,domain,historical_archive=historical_archive,policy_sources=policy_sources,
                              source_postword=source_postword,explicit_wrapper=explicit_wrapper)
    ck(attestation==expected,'source attestation differs from independent replay')
    return expected
