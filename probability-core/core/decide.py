"""Single mathematical decision rule. canonical mathematical contract never issues a formal certificate.

The pure evaluator tests the theorem on structurally valid mathematical inputs;
its result is explicitly MATH_ONLY. The future verified pipeline must pass
independently certified facts to this same function; a boolean 'verified' flag
is not sufficient. There is deliberately no path to formal CERTIFIED in canonical mathematical contract.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from .contracts import (require,choice,Applicability,Tri,Verdict,ExecutionStatus,Interval,ContractError,digest)
@dataclass(frozen=True)
class MathOutcome:
    a_p:Applicability;v_c:Tri;v_p:Verdict;reason:str
    status:ExecutionStatus=ExecutionStatus.MATH_ONLY
    def __post_init__(self):
        choice(self.a_p,Applicability);choice(self.v_c,Tri);choice(self.v_p,Verdict);require(self.status is ExecutionStatus.MATH_ONLY,'R0 pure outcome cannot be formal')

@dataclass(frozen=True)
class EntryOutcome:
    status:ExecutionStatus;reason:str;input_sha256:str|None=None
    a_p:None=None;v_c:None=None;v_p:None=None
    def __post_init__(self):
        choice(self.status,ExecutionStatus);require(self.status not in (ExecutionStatus.CERTIFIED,ExecutionStatus.MATH_ONLY),'formal decisions cannot emerge from R0 entry');require(self.a_p is None and self.v_c is None and self.v_p is None,'R0 no verdict')
        if self.input_sha256 is not None:digest(self.input_sha256)
    @property
    def is_formal_decision(self):return False

def evaluate_math(a_p:Applicability,vc:Tri,prior0:F,prior1:F,epsilon:F,gamma_target:F,pe:Interval|None=None,gamma:Interval|None=None)->MathOutcome:
    choice(a_p,Applicability);choice(vc,Tri)
    require(all(type(v) is F for v in (prior0,prior1,epsilon,gamma_target)),'mathematical input must be exact Fraction')
    require(prior0>0 and prior1>0 and prior0+prior1==1,'invalid prior');require(0<=epsilon<=1 and 0<=gamma_target<=1,'invalid threshold')
    if a_p is not Applicability.POSITIVE:
        require(pe is None and gamma is None,'conditional risks undefined if class not proved positive')
        return MathOutcome(a_p,vc,Verdict.UNDEFINED,'conditional distribution not proved defined')
    # Any supplied evidence, including under vc=0, must be internally consistent.
    if pe is not None:choice(pe,Interval);pe.bounded(F(0),min(prior0,prior1))
    if gamma is not None:choice(gamma,Interval);gamma.bounded(F(0),F(1))
    if vc is Tri.NO:return MathOutcome(a_p,vc,Verdict.NO,'bounded completion disproved')
    if pe is not None and pe.lo>epsilon:return MathOutcome(a_p,vc,Verdict.NO,'strict lower risk bound exceeds threshold')
    if gamma is not None and gamma.hi<gamma_target:return MathOutcome(a_p,vc,Verdict.NO,'strict upper coverage bound below threshold')
    if vc is Tri.YES and pe is not None and gamma is not None and pe.hi<=epsilon and gamma.lo>=gamma_target:return MathOutcome(a_p,vc,Verdict.YES,'all three conditions proved')
    return MathOutcome(a_p,vc,Verdict.UNKNOWN,'valid mathematical inputs insufficient for definite decision')
