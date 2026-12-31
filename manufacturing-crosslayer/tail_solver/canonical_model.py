"""Canonical source adapter for the independent uniform-tail branch.
Read-only access to the frozen R4 parser. No source-model-specific IDs.
"""
from fractions import Fraction as F
from pathlib import Path
from math import lcm,prod
import sys,json
import os
R4=Path(os.environ.get('LSTPN_CORE_ROOT',str(Path(__file__).resolve().parents[2]/'probability-core'))).resolve()
sys.path.insert(0,str(R4))
from verify_r4.explicit_policy import parse_explicit,certify_explicit,verify_explicit_domain
from core.contracts import ObsDimension,TimePrecision,TransitionKind,DistributionKind

def load_model(raw):
    src=parse_explicit(raw); c=src.contract
    domain=certify_explicit(raw)
    if not verify_explicit_domain(raw,domain):raise ValueError('unqualified explicit domain')
    if c.task.B_d!=0 or src.declaration.legal_stop_markings or src.declaration.termination_observable or not src.declaration.completion_time_available or not src.declaration.include_record_end_zero:
        raise ValueError('first completion exact-time policy only')
    obs=c.observation
    if set(obs.dimensions)!={ObsDimension.WORD,ObsDimension.TIME} or obs.precision is not TimePrecision.EXACT:
        raise ValueError('word and exact first-completion time required')
    if obs.map_id not in ('external_word_first_completion_time','r1-word-time','completion_time_continuous'):
        raise ValueError('unverified observation map')
    T=c.model.transitions; P=c.model.places
    def mark(m):d=dict(m.counts);return tuple(d.get(p,0) for p in P)
    if not T or c.budget.max_depth>64:raise ValueError('supported depth capped at 64')
    if len(P)>64 or len(T)>64:raise ValueError('model size cap')
    transitions=[];numbers=[c.task.H_psi,c.task.horizon,c.task.B_c]
    for t in T:
        imm=t.kind is TransitionKind.IMMEDIATE
        if not imm and (t.law.kind is not DistributionKind.UNIFORM or t.law.hi is None):
            raise ValueError('finite uniform timed law only')
        lo,hi=(F(0),F(0)) if imm else (t.law.lo,t.law.hi)
        numbers.extend((lo,hi))
        transitions.append(dict(id=t.id,pre=mark(t.pre),post=mark(t.post),lo=lo,hi=hi,imm=imm,fault=t.id in c.task.fault_transitions,label=t.label))
    s=lcm(*(v.denominator for v in numbers))
    # Both algorithms use checked integer DBMs. Pessimistic bound ensures
    # arithmetic sums in a matrix path cannot overflow or meet INF.
    if s>10**9 or max(numbers)*s*(c.budget.max_depth+1)**2>10**14:raise ValueError('exact integer scaling cap')
    return c,dict(scale=s,initial=mark(c.model.initial),completion=tuple(mark(x) for x in c.task.completion_markings),T=transitions,
        Hpsi=int(c.task.H_psi*s),H=int(c.task.horizon*s),B=int(c.task.B_c*s),depth=c.budget.max_depth,k=c.task.k_bound,
        nodes=c.budget.max_nodes,splits=c.budget.max_splits)

def header(m):
    P=len(m['initial']);T=len(m['T']);D=m['depth']+1
    def arr(xs):return '{'+','.join(str(x) for x in xs)+'}'
    rows=[]
    for x in m['T']:
        rows.append('{'+','.join([arr(x['pre']),arr(x['post']),str(int(x['lo']*m['scale'])),str(int(x['hi']*m['scale'])),'true' if x['imm'] else 'false','true' if x['fault'] else 'false'])+'}')
    return f'''#pragma once
#include <array>
#include <cstdint>
constexpr int NP={P},NT={T},MD={D},NC={len(m["completion"])};
using M=std::array<int,NP>;
using I=int64_t;
struct Tr {{M pre,post; I lo,hi; bool imm,fault;}};
constexpr std::array<Tr,NT> ts={{{{'''+','.join(rows)+f'''}}}};
constexpr M initial={arr(m["initial"])};
constexpr std::array<M,NC> completions={{{{'''+','.join(arr(x) for x in m['completion'])+f'''}}}};
constexpr I scale={m["scale"]},Hpsi={m["Hpsi"]},H={m["H"]},B={m["B"]};
constexpr int kbound={m["k"]};
constexpr uint64_t maxnodes={m["nodes"]},maxsplits={m["splits"]};
'''
