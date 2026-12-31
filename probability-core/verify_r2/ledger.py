"""path-probability mass independent conservation arithmetic.

Requires a separately verified exhaustive/disjoint MASS tree and independently
checked mass certificates. Does not establish tree coverage, integral validity,
continuous projection, risk, or verdict correctness.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from collections.abc import Mapping
from core.contracts import (Applicability, Class, Interval, ObservationUnit,
                            ObsDimension, TimePrecision, UnitKind, evidence_sha)
from core.r1.semantics import Tree
import re

class LedgerError(ValueError):
    pass

def _require(condition, message):
    if not condition:
        raise LedgerError(message)

@dataclass(frozen=True)
class CellAggregate:
    unit: ObservationUnit
    class_id: Class
    bounds: Interval
    source_region_ids: tuple
    proof_refs: tuple

@dataclass(frozen=True)
class ConditionalCell:
    unit: ObservationUnit
    bounds: Interval

@dataclass(frozen=True)
class Normalization:
    class_id: Class
    applicability: Applicability
    denominator: Interval
    cells: tuple
    # Cells are bounds on the conditional mass of already represented units;
    # the missing/frontier mass may land in represented OR unseen units.
    compatible_frontier: Interval

@dataclass(frozen=True)
class LedgerResult:
    q0: Interval
    q1: Interval
    root_mass: Interval             # raw certificate sum, can have upper > 1
    conserved_root: Interval        # total 1 under the separately proven cover
    frontier_mass: Interval
    unknown_class_mass: Interval
    cells: tuple
    normalization: tuple
    complete: bool
    status: str
    reason: str
    frontier_refs: tuple

@dataclass(frozen=True)
class _Row:
    region_id: str
    class_id: Class
    unit: ObservationUnit | None
    lower: F
    upper: F
    category: str
    proof_ref: str

def _row(value):
    names = ('region_id','class_id','unit','lower','upper','category','proof_ref')
    try:
        items = [value[k] if isinstance(value, Mapping) else getattr(value,k)
                 for k in names]
    except (AttributeError,KeyError,TypeError) as e:
        raise LedgerError('missing contribution field') from e
    r = _Row(*items)
    _require(type(r.region_id) is str and bool(r.region_id), 'missing region id')
    if type(r.class_id) is str:
        try:
            r = _Row(r.region_id, Class(r.class_id), r.unit, r.lower,
                     r.upper, r.category, r.proof_ref)
        except ValueError as e:
            raise LedgerError('invalid class') from e
    _require(type(r.class_id) is Class, 'invalid class')
    _require(r.unit is None or type(r.unit) is ObservationUnit, 'invalid unit')
    _require(type(r.lower) is F and type(r.upper) is F and 0<=r.lower<=r.upper<=1,
             'not an exact bounded mass interval')
    _require(type(r.category) is str and r.category in ('RESOLVED','FRONTIER','TIE_ZERO'),
             'invalid category')
    _require(type(r.proof_ref) is str and re.fullmatch('[0-9a-f]{64}',r.proof_ref),
             'invalid proof reference')
    return r

def _expected_units(tree, node, observed_count):
    """Independent finite unit inventory; mathematical guards are checked elsewhere."""
    o = tree.contract.observation
    p = tree.policy
    r = node.region
    _require(not p.termination_observable, 'termination observation map unresolved')
    _require(o.map_id in ('completion_time_continuous','external_word_first_completion_time',
                          'r1-word-only','r1-time-only','r1-word-time'),
             'observation map unresolved')
    _require(r.first_completion is None or node.record_complete,
             'incomplete record cannot be certified as finite projection')
    w = (tuple(s.observed_label for s in r.history if s.observed_label is not None)
         if ObsDimension.WORD in o.dimensions else None)
    if ObsDimension.TIME not in o.dimensions:
        return frozenset((ObservationUnit(UnitKind.WORD,word=w),))
    if not p.completion_time_available or r.first_completion is None:
        return frozenset((ObservationUnit(UnitKind.MISSING,word=w),))
    if o.precision is TimePrecision.EXACT:
        _require(not r.first_completion.terms, 'nonconstant time is not an atom')
        _require(0 <= r.first_completion.offset <= tree.contract.task.horizon,
                 'constant time outside task horizon')
        return frozenset((ObservationUnit(UnitKind.ATOM,word=w,value=r.first_completion.offset),))
    _require(o.precision is TimePrecision.QUANTIZED, 'unsupported precision')
    first = (0-o.origin)//o.width
    last = (tree.contract.task.horizon-o.origin)//o.width
    _require(o.origin+first*o.width>=0, 'negative bin lower bound unsupported')
    _require(last-first+1==observed_count, "missing or extra bin contributions")
    # The full grid includes zero-mass bins. Prechecked C2 establishes coverage.
    return frozenset(ObservationUnit(UnitKind.BIN,word=w,lo=o.origin+j*o.width,
                                    hi=o.origin+(j+1)*o.width)
                     for j in range(first,last+1))

def verify_ledger(tree, contributions, *, finite_projection: bool):
    """Independently recompute conservation, class mass and finite observation mass.

    Applying sum=1 is valid only after the caller independently establishes a
    normalized probability model and disjoint/exhaustive symbolic path and support/C2 partition. Every
    leaf must be represented, including zero-measure tie leaves and frontier.
    """
    _require(type(tree) is Tree and tree.mode=='MASS', 'MASS Tree required')
    _require(type(finite_projection) is bool, 'projection flag must be Boolean')
    _require(tree.status in ('PROPOSED_EXHAUSTION','PARTIAL'), 'tree status')
    ids = [n.region.id for n in tree.nodes]
    _require(len(ids)==len(set(ids)) and tree.root_id in ids, 'duplicate/missing tree node')
    _require(all(n.mode=='MASS' and n.phase in ('OPEN','CHOOSE_CUTOFF','CHECK_RECORD_END',
                  'TERMINAL','TIE_ZERO','FRONTIER') for n in tree.nodes),
             'unsupported node phase or mode')
    leaves = {n.region.id:n for n in tree.leaves}
    _require(bool(leaves), 'no terminal or frontier nodes')
    _require((tree.status=='PARTIAL') == any(n.phase=='FRONTIER' for n in leaves.values()),
             'tree status/frontier mismatch')
    rows = tuple(_row(r) for r in contributions)
    keys = [(r.region_id,r.unit) for r in rows]
    _require(len(set(keys))==len(rows), 'duplicate contribution key')
    buckets = {}
    for r in rows:
        _require(r.region_id in leaves, 'nonleaf contribution')
        buckets.setdefault(r.region_id, []).append(r)
        _require(r.class_id is leaves[r.region_id].region.event_class, 'wrong leaf class')
    _require(set(buckets)==set(leaves), 'missing leaf contribution')
    for rid,n in leaves.items():
        rr = buckets[rid]
        cats = {r.category for r in rr}
        units = {r.unit for r in rr}
        if n.phase=='TIE_ZERO':
            _require(cats=={'TIE_ZERO'} and len(rr)==1 and units=={None}
                     and rr[0].lower==rr[0].upper==0, 'tie must be an explicit zero row')
        elif n.phase=='FRONTIER':
            _require(cats=={'FRONTIER'} and len(rr)==1 and units=={None},
                     'frontier must remain a single unresolved row')
        else:
            _require(n.region.event_class is not Class.UNKNOWN and cats=={'RESOLVED'},
                     'terminal class/category invalid')
            if finite_projection:
                _require(units==_expected_units(tree,n,len(rr)), 'wrong or missing finite units')
            else:
                _require(len(rr)==1 and units=={None}, 'class-only terminal must have one row')
    L,U = sum((r.lower for r in rows),F(0)),sum((r.upper for r in rows),F(0))
    _require(L<=1<=U, 'root mass not enclosed by contribution sums')

    def group(indices):
        inds = set(indices)
        lower = sum((rows[j].lower for j in inds),F(0))
        upper = sum((rows[j].upper for j in inds),F(0))
        # Exact extrema over all feasible disjoint row masses subject to sum=1.
        return Interval(max(lower,F(1)-(U-upper)),
                        min(upper,F(1)-(L-lower)))

    classes = {c:{j for j,r in enumerate(rows) if r.class_id is c} for c in Class}
    unknown = classes[Class.UNKNOWN]
    fset = {j for j,r in enumerate(rows) if r.category=='FRONTIER'}
    # The unresolved class is one shared variable pool, never independently
    # added to both classes in a purported joint allocation.
    q0 = Interval(group(classes[Class.H0]).lo,group(classes[Class.H0]|unknown).hi)
    q1 = Interval(1-q0.hi,1-q0.lo)
    _require(q1==Interval(group(classes[Class.H1]).lo,
                          group(classes[Class.H1]|unknown).hi), 'class complement failed')
    frontier = group(fset)
    csets = {}
    if finite_projection:
        for j,r in enumerate(rows):
            if r.category=='RESOLVED':
                csets.setdefault((r.unit,r.class_id),set()).add(j)
    cells = tuple(CellAggregate(u,c,group(indices),
                                tuple(sorted({rows[j].region_id for j in indices})),
                                tuple(sorted({rows[j].proof_ref for j in indices})))
                  for (u,c),indices in sorted(csets.items(),key=lambda x:evidence_sha(x[0])))
    norm = []
    for c,q in ((Class.H0,q0),(Class.H1,q1)):
        cp = fset & (classes[c]|unknown)
        if q.hi==0:
            app,cc=Applicability.ZERO_CLASS,()
        elif q.lo==0:
            app,cc=Applicability.UNKNOWN,()
        else:
            app=Applicability.POSITIVE
            cc=tuple(ConditionalCell(cell.unit,
                          Interval(cell.bounds.lo/q.hi,
                                   min(F(1),group(csets[(cell.unit,c)]|cp).hi/q.lo)))
                     for cell in cells if cell.class_id is c)
        norm.append(Normalization(c,app,q,cc,group(cp)))
    complete = finite_projection and not fset
    status = ('COMPLETE_FINITE' if complete else 'PARTIAL_FINITE'
              if finite_projection else 'CLASS_ONLY')
    reason = ('finite projection with no explicit frontier' if complete
              else 'unexpanded mass remains' if finite_projection
              else 'class-mass enclosure only; observation envelope not claimed')
    refs = tuple(sorted({r.proof_ref for r in rows if r.category=='FRONTIER'}))
    return LedgerResult(q0,q1,Interval(L,U),Interval(F(1),F(1)),frontier,
                        group(unknown),cells,tuple(norm),complete,status,reason,refs)

def verify_ledger_result(tree, contributions, result, *, finite_projection: bool):
    """Recompute rather than trusting a supplied aggregate."""
    try:
        return type(result) is LedgerResult and result==verify_ledger(
            tree, contributions, finite_projection=finite_projection)
    except (LedgerError,ValueError,TypeError,AttributeError):
        return False
