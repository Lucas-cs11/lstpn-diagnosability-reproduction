"""Exact rational feasibility and independently checkable contradiction proofs.

Input: fixed canonical mathematical contract Constraint (Affine relation 0; relation <=, <, ==).  This
module never treats a resource limit as a feasibility answer.  Every definitive
return is verified against original rows: witnesses by direct substitution;
contradictions by a nonnegative rational combination of the original rows.
This is purely linear geometry, not a path generator or probability solver.
"""
from __future__ import annotations
from dataclasses import dataclass
from fractions import Fraction as F
from typing import Iterable
from core.contracts import Affine, Constraint

FEASIBLE = "FEASIBLE"
INFEASIBLE = "INFEASIBLE"
UNKNOWN = "UNKNOWN"

@dataclass(frozen=True)
class FeasibilityResult:
    status: str
    witness: dict[str, F]
    certificate: tuple[tuple[int, int, F], ...]
    reason: str = ""
    work: int = 0

class _Limit(Exception):
    pass

def _inputs(constraints, variables):
    rows = tuple(constraints)
    if any(type(c) is not Constraint for c in rows):
        raise TypeError("frozen R0 Constraint required")
    vv = tuple(variables)
    if any(type(v) is not str or not v or v.strip() != v for v in vv):
        raise ValueError("invalid variable identifier")
    if len(vv) != len(set(vv)):
        raise ValueError("duplicate explicit variable")
    known = set(vv)
    for c in rows:
        known.update(c.affine.variables)
    return rows, tuple(sorted(known))

def verify_witness(constraints, witness, variables=()):
    """Exact direct substitution, requiring exactly all variable assignments."""
    try:
        rows, vv = _inputs(constraints, variables)
        if type(witness) is not dict or set(witness) != set(vv):
            return False
        if any(type(val) is not F for val in witness.values()):
            return False
        for c in rows:
            val = c.affine.offset + sum((weight * witness[v] for v, weight in c.affine.terms), F(0))
            if c.relation == "<=" and not val <= 0:
                return False
            if c.relation == "<" and not val < 0:
                return False
            if c.relation == "==" and val != 0:
                return False
        return True
    except (TypeError, ValueError, KeyError):
        return False

def verify_infeasibility(constraints, certificate):
    """Check a contradiction independently, without invoking elimination.

    A certificate consists of unique (zero-based source index, side, weight)
    triples with strictly positive exact rational weights. inequality rows allow
    side=1; equality rows allow either side. At least one positive strict source
    makes the sum strict. The sum must eliminate every variable and contradict
    zero (constant >0 for weak; constant >=0 for strict). A certificate proves
    infeasibility even if the producer's variable list/row order is different
    provided source row indices are interpreted against these exact constraints.
    """
    try:
        rows, _ = _inputs(constraints, ())
        if type(certificate) is not tuple or not certificate:
            return False
        seen = set()
        constant = F(0)
        coeff = {}
        strict = False
        for entry in certificate:
            if type(entry) is not tuple or len(entry) != 3:
                return False
            i, side, multiplier = entry
            if (type(i) is not int or not 0 <= i < len(rows) or
                type(side) is not int or side not in (-1, 1) or
                type(multiplier) is not F or multiplier <= 0):
                return False
            if (i, side) in seen:
                return False
            seen.add((i, side))
            c = rows[i]
            if side == -1 and c.relation != "==":
                return False
            m = side * multiplier
            constant += m * c.affine.offset
            for v, a in c.affine.terms:
                coeff[v] = coeff.get(v, F(0)) + m * a
            strict |= c.relation == "<"
        return (all(a == 0 for a in coeff.values()) and
                (constant >= 0 if strict else constant > 0))
    except (TypeError, ValueError, KeyError):
        return False

def verify_result(constraints, result, variables=()):
    """UNKNOWN has no affirmative certificate and consequently returns False."""
    if type(result) is not FeasibilityResult:
        return False
    if result.status == FEASIBLE and not result.certificate:
        return verify_witness(constraints, result.witness, variables)
    if result.status == INFEASIBLE and result.witness == {}:
        return verify_infeasibility(constraints, result.certificate)
    return False

def complement(constraint: Constraint) -> tuple[Constraint, ...]:
    """Exact complement as a disjoint union of one (inequality) or two rows (equality)."""
    if type(constraint) is not Constraint:
        raise TypeError("frozen R0 Constraint required")
    a = constraint.affine
    neg = Affine(-a.offset, tuple((v, -c) for v,c in a.terms))
    if constraint.relation == "==":
        return Constraint(constraint.name+":lt",a,"<"), Constraint(constraint.name+":gt",neg,"<")
    return (Constraint(constraint.name+":not",neg,"<" if constraint.relation=="<=" else "<="),)

@dataclass
class _Row:
    coeff: dict[str, F]
    offset: F
    strict: bool
    combo: dict[tuple[int,int], F]

class _Budget:
    def __init__(self, max_rows: int, max_work: int, max_bits: int):
        if any(type(x) is not int or x < 1 for x in (max_rows,max_work,max_bits)):
            raise ValueError("positive integer budgets required")
        self.row_limit=max_rows
        self.work_limit=max_work
        self.bits=max_bits
        self.work=0
    def tick(self, n=1):
        self.work += n
        if self.work > self.work_limit:
            raise _Limit("MAX_WORK")
    def rational(self, x):
        if max(abs(x.numerator).bit_length(),x.denominator.bit_length()) > self.bits:
            raise _Limit("MAX_BITS")
        return x
    def row(self, r):
        self.tick(1+len(r.coeff)+len(r.combo))
        self.rational(r.offset)
        for a in r.coeff.values(): self.rational(a)
        for a in r.combo.values(): self.rational(a)
        return r

def _constant_bad(r: _Row):
    return not r.coeff and (r.offset >= 0 if r.strict else r.offset > 0)

def _certificate(r):
    return tuple((i,side,w) for (i,side),w in sorted(r.combo.items()) if w)

def _scaled(row, k, b):
    assert k>0
    return b.row(_Row({v:a*k for v,a in row.coeff.items()},row.offset*k,row.strict,
                {key: w*k for key,w in row.combo.items()}))

def _canonical(row, b):
    if row.coeff:
        # Normalize positive magnitude; legal sign orientation is unchanged.
        scale = abs(row.coeff[min(row.coeff)])
        if scale != 1:
            return _scaled(row, 1/scale, b)
    return row

def _insert(table, raw, b):
    """Keep strongest constraint for each positively normalized normal."""
    b.tick()
    row = _canonical(raw,b)
    if not row.coeff:
        if _constant_bad(row):
            return row
        return None
    key = tuple(sorted(row.coeff.items()))
    previous=table.get(key)
    if previous is None or row.offset>previous.offset or (row.offset==previous.offset and row.strict and not previous.strict):
        if previous is None and len(table)>=b.row_limit:
            raise _Limit("MAX_ROWS")
        table[key]=row
    return None

def _pair(p, n, v, b):
    # p.coeff[v]>0; n.coeff[v]<0. Nonnegative combo eliminates v.
    a,beta=-n.coeff[v],p.coeff[v]
    coeff={}
    combo={}
    for row,k in ((p,a),(n,beta)):
        for x,val in row.coeff.items():
            if x!=v:
                coeff[x]=coeff.get(x,F(0))+k*val
        for key,w in row.combo.items():
            combo[key]=combo.get(key,F(0))+k*w
    return b.row(_Row({x:val for x,val in coeff.items() if val},
                      a*p.offset+beta*n.offset,p.strict or n.strict,combo))

def _recover(frames, vv, b):
    witness={}
    for v, rows in reversed(frames):
        lo=hi=None
        lo_strict=hi_strict=False
        for row in rows:
            b.tick(1+len(row.coeff))
            a=row.coeff.get(v,F(0))
            if not a: continue
            rest=row.offset
            for x,coef in row.coeff.items():
                if x!=v:
                    rest=b.rational(rest+b.rational(coef*witness[x]))
            bound=b.rational(-rest/a)
            if a>0:
                if hi is None or bound<hi:
                    hi,hi_strict=bound,row.strict
                elif bound==hi:
                    hi_strict |= row.strict
            else:
                if lo is None or bound>lo:
                    lo,lo_strict=bound,row.strict
                elif bound==lo:
                    lo_strict |= row.strict
        if lo is not None and hi is not None:
            if lo>hi or (lo==hi and (lo_strict or hi_strict)):
                raise ArithmeticError("elimination/back-substitution inconsistency")
            val=(lo+hi)/2
        elif lo is not None:
            val=lo+1
        elif hi is not None:
            val=hi-1
        else:
            val=F(0)
        witness[v]=b.rational(val)
    # Explicit unconstrained dimensions may have no surviving rows.
    for v in vv:
        if v not in witness:
            witness[v]=F(0)
    return dict(sorted(witness.items()))

def feasible(constraints: Iterable[Constraint], variables: Iterable[str]=(), max_rows: int=50000,
             *, max_work: int=200000, max_bits: int=4096) -> FeasibilityResult:
    """Exact Fourier–Motzkin elimination with strictness and proof provenance.

    The row budget caps active distinct normals, and work/bit budgets cap
    elimination and reconstruction. Any exceeded limit yields UNKNOWN.
    Every FEASIBLE/INFEASIBLE result passes an independent direct checker.
    The returned witness keys are the union of explicit and referenced variables.
    """
    original,vv=_inputs(constraints,variables)
    b=_Budget(max_rows,max_work,max_bits)
    def unsat(row):
        cert=_certificate(row)
        if not verify_infeasibility(original,cert):
            return FeasibilityResult(UNKNOWN,{},(),"INTERNAL_CERTIFICATE_REJECTED",b.work)
        return FeasibilityResult(INFEASIBLE,{},cert,"CHECKED_LINEAR_CONTRADICTION",b.work)
    try:
        b.tick(len(vv)+len(original))
        rows_by={}
        for i,c in enumerate(original):
            for side in ((1,-1) if c.relation=="==" else (1,)):
                r=b.row(_Row({v:side*a for v,a in c.affine.terms},
                        side*c.affine.offset,c.relation=="<",{(i,side):F(1)}))
                bad=_insert(rows_by,r,b)
                if bad is not None: return unsat(bad)
        rows=tuple(rows_by.values())
        remaining=set(vv)
        frames=[]
        while remaining:
            # Minimize the number of generated pairs; stable tie breaks.
            b.tick(len(remaining))
            counts={v:[0,0] for v in remaining}
            for r in rows:
                b.tick(1+len(r.coeff))
                for v,a in r.coeff.items():
                    counts[v][a<0]+=1
            v=min(remaining,key=lambda x:(counts[x][0]*counts[x][1],
                                          counts[x][0]+counts[x][1],x))
            remaining.remove(v)
            frames.append((v,rows))
            pos,neg,zero=[],[],[]
            for r in rows:
                a=r.coeff.get(v,F(0))
                (pos if a>0 else neg if a<0 else zero).append(r)
            table={}
            for r in zero:
                bad=_insert(table,r,b)
                if bad is not None:return unsat(bad)
            # Do not manufacture bounds for unconstrained/unbounded dimensions.
            for p in pos:
                for n in neg:
                    bad=_insert(table,_pair(p,n,v,b),b)
                    if bad is not None:return unsat(bad)
            rows=tuple(table.values())
        w=_recover(frames,vv,b)
        if not verify_witness(original,w,vv):
            return FeasibilityResult(UNKNOWN,{},(),"INTERNAL_WITNESS_REJECTED",b.work)
        return FeasibilityResult(FEASIBLE,w,(),"CHECKED_EXACT_WITNESS",b.work)
    except _Limit as exc:
        return FeasibilityResult(UNKNOWN,{},(),str(exc),b.work)
    except ArithmeticError as exc:
        return FeasibilityResult(UNKNOWN,{},(),"INTERNAL_ARITHMETIC:"+str(exc),b.work)
