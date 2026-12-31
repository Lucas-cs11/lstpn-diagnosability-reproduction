"""Independent exact C2 set partition and Cartesian child-extension checks.

Continuous guards are parent-coordinate conjunctions.  Their actual domains
are parent AND guard; only a checked product extension may introduce new
samples.  A category represents a DISTINCT, externally enumerated discrete
choice (e.g. alternative immediate transitions).  In each category, guards
must cover its entire parent domain independently; different categories are
not compared for continuous overlap. Supply expected_categories from C1.
No probability integration, no vP verdict, and no model fixture dependencies.
"""
from __future__ import annotations
from dataclasses import dataclass
from fractions import Fraction as F
from typing import Optional
from core.contracts import Affine, Constraint, evidence_sha, token
try:
    from .exact_feasibility import (feasible, complement, verify_result,
                                    FEASIBLE, INFEASIBLE, UNKNOWN)
except ImportError:
    from exact_feasibility import (feasible, complement, verify_result,
                                   FEASIBLE, INFEASIBLE, UNKNOWN)


@dataclass(frozen=True)
class BranchSpec:
    id: str
    guard: tuple[Constraint, ...] = ()
    category: str = "continuous"
    new_variables: tuple[str, ...] = ()
    extension: tuple[Constraint, ...] = ()
    child_constraints: Optional[tuple[Constraint, ...]] = None


@dataclass(frozen=True)
class ProofCheck:
    """Each feasibility claim retains its literal rows and proof, not only a hash."""
    operation: str
    location: tuple[str, ...]
    rows: tuple[Constraint, ...]
    variables: tuple[str, ...]
    status: str
    witness: tuple[tuple[str, F], ...]
    certificate: tuple[tuple[int, int, F], ...]
    reason: str
    work: int

    @property
    def sha256(self):
        return evidence_sha(self)


@dataclass(frozen=True)
class PartitionResult:
    status: str
    reason: str
    witness: tuple[tuple[str, F], ...] = ()
    branches: tuple[str, ...] = ()
    checks: int = 0
    proof: tuple[ProofCheck, ...] = ()
    work: int = 0

    @property
    def sha256(self):
        return evidence_sha(self)


class _Stop(Exception):
    def __init__(self, status, reason, witness=(), branches=()):
        self.status, self.reason, self.witness, self.branches = status, reason, witness, branches


def _valid_rows(rows, allowed, name):
    if not isinstance(rows, (tuple, list)):
        raise ValueError(f"{name}: expected ordered constraints")
    rows = tuple(rows)
    if any(type(r) is not Constraint for r in rows):
        raise TypeError(f"{name}: frozen R0 Constraint required")
    actual = set().union(*(r.affine.variables for r in rows)) if rows else set()
    if not actual <= set(allowed):
        raise ValueError(f"{name}: unknown variables {sorted(actual - set(allowed))}")
    return rows


def _valid_vars(variables):
    vv = tuple(variables)
    for v in vv:
        token(v)
    if len(vv) != len(set(vv)):
        raise ValueError("duplicate variable")
    return vv


def _derive_vars(rows):
    rows = tuple(rows)
    if any(type(r) is not Constraint for r in rows):
        raise TypeError("frozen R0 Constraint required")
    return tuple(sorted(set().union(*(r.affine.variables for r in rows)) if rows else set()))


def _same_guard_rows(rows):
    # Names and repeated constraints are not semantic distinctions.
    return frozenset((r.affine, r.relation) for r in rows)


def _simplify_conjunction(rows, given=()):
    # Exact literal duplicate removal; relation and affine normal preserved.
    seen = set(_same_guard_rows(given))
    out = []
    for row in rows:
        key = (row.affine, row.relation)
        if key not in seen:
            out.append(row)
            seen.add(key)
    return tuple(out)


def complement_conjunction(guard):
    """Disjoint complement decomposition, with equality split into two open sides.

    not (g1 ∧...∧ gn) = v_i (g1 ∧...∧g_{i-1} ∧not gi).
    Empty conjunction is TRUE, and thus has an empty complement.
    """
    prefix = []
    for row in guard:
        for neg in complement(row):
            yield tuple(prefix) + (neg,)
        prefix.append(row)


class _Auditor:
    def __init__(self, max_checks, max_rows, max_work, max_bits, max_total_work):
        for n in (max_checks, max_rows, max_work, max_bits, max_total_work):
            if type(n) is not int or n < 1:
                raise ValueError("positive integer proof budgets required")
        self.max_checks, self.max_rows, self.max_work, self.max_bits = (
            max_checks, max_rows, max_work, max_bits)
        self.max_total_work = max_total_work
        self.records = []
        self.work = 0

    def ask(self, rows, vv, operation, location=()):
        rows = tuple(rows)
        vv = tuple(vv)
        if len(self.records) >= self.max_checks or self.work >= self.max_total_work:
            raise _Stop("UNKNOWN", "C2_CHECK_BUDGET", branches=tuple(location))
        effective = min(self.max_work, self.max_total_work - self.work)
        ans = feasible(rows, vv, max_rows=self.max_rows, max_work=effective,
                       max_bits=self.max_bits)
        rec = ProofCheck(operation, tuple(location), rows, vv, ans.status,
                         tuple(sorted(ans.witness.items())), ans.certificate,
                         ans.reason, ans.work)
        self.records.append(rec)
        self.work += ans.work
        if ans.status not in (FEASIBLE, INFEASIBLE):
            raise _Stop("UNKNOWN", f"C2_FEASIBILITY_UNPROVEN:{ans.reason}",
                        branches=tuple(location))
        if not verify_result(rows, ans, vv):
            raise _Stop("UNKNOWN", "C2_FEASIBILITY_CERTIFICATE_REJECTED",
                        branches=tuple(location))
        return rec

    @staticmethod
    def fail(reason, rec=None, branches=()):
        raise _Stop("FAIL", reason, () if rec is None else rec.witness,
                    tuple(branches) if branches else (() if rec is None else rec.location))

    def outcome(self, stop):
        return PartitionResult(stop.status, stop.reason, stop.witness, stop.branches,
                               len(self.records), tuple(self.records), self.work)


def _product(audit, parent, guard, variables, new_variables, extension,
             child_constraints, branch_id):
    # Cartesian product of the PARENT-coordinate parent∩guard and local new laws.
    vv = tuple(variables) + tuple(new_variables)
    if set(variables) & set(new_variables):
        audit.fail("C2_EXTENSION_VARIABLE_REUSE", branches=(branch_id,))
    if len(vv) != len(set(vv)):
        audit.fail("C2_EXTENSION_DUPLICATE_VARIABLE", branches=(branch_id,))
    # Reject dependence of new draws on old histories or other samples (when one
    # extension row contains two new variables). Restrictions on new samples
    # are exact one-coordinate supports, never conditional on previous samples.
    for row in extension:
        if not row.affine.variables <= set(new_variables):
            audit.fail("C2_EXTENSION_DEPENDS_ON_PARENT", branches=(branch_id,))
        if len(row.affine.variables) > 1:
            audit.fail("C2_EXTENSION_COUPLES_NEW_SAMPLES", branches=(branch_id,))
    represented = set().union(*(r.affine.variables for r in extension)) if extension else set()
    if represented != set(new_variables):
        audit.fail("C2_EXTENSION_MISSING_SAMPLE_SUPPORT", branches=(branch_id,))
    if new_variables:
        ext_rec = audit.ask(extension, new_variables, "extension_nonempty", (branch_id,))
        if ext_rec.status != FEASIBLE:
            audit.fail("C2_EXTENSION_EMPTY_SUPPORT", ext_rec)
    expected = tuple(parent) + tuple(guard) + tuple(extension)
    actual = tuple(child_constraints)
    if _same_guard_rows(expected) == _same_guard_rows(actual):
        # Literal exact conjunction equality, regardless of row names/order.
        return
    # Check actual AND NOT expected: each complement fragment is an outside witness.
    for fragment in complement_conjunction(expected):
        r = audit.ask(actual + fragment, vv, "child_subset", (branch_id,))
        if r.status == FEASIBLE:
            audit.fail("C2_CHILD_OUTSIDE_EXPECTED_PRODUCT", r)
    for fragment in complement_conjunction(actual):
        r = audit.ask(expected + fragment, vv, "child_superset", (branch_id,))
        if r.status == FEASIBLE:
            audit.fail("C2_CHILD_MISSING_PRODUCT_POINTS", r)


def check_product_extension(parent, guard, variables, new_variables, extension,
                            child_constraints, *, max_checks=10000,
                            max_rows=50000, max_work=200000, max_bits=4096,
                            max_total_work=3000000):
    """Check exact equality of child with (parent∩guard)×extension.

    This proves geometric product, not that submitted local support matches
    CanonicalContract laws. The caller and independent C1 checker must derive
    extension from those laws, bind sample identities, and verify law support.
    """
    a = _Auditor(max_checks,max_rows,max_work,max_bits,max_total_work)
    try:
        variables, new_variables = _valid_vars(variables), _valid_vars(new_variables)
        parent = _valid_rows(parent, variables, "parent")
        guard = _valid_rows(guard, variables, "guard")
        extension = _valid_rows(extension, tuple(variables)+tuple(new_variables),"extension")
        child_constraints = _valid_rows(child_constraints, tuple(variables)+tuple(new_variables),"child")
        _product(a,parent,guard,variables,new_variables,extension,child_constraints,"product")
        raise _Stop("PASS","C2_PRODUCT_EQUAL")
    except _Stop as stop:
        return a.outcome(stop)
    except (TypeError, ValueError) as exc:
        return a.outcome(_Stop("FAIL", "C2_MALFORMED_INPUT:"+str(exc)))


def check_partition(parent, guards, variables=None, *, exclusive=True,
                    expected_categories=None, max_checks=10000,
                    max_rows=50000, max_work=200000,max_bits=4096,
                    max_total_work=3000000):
    """Prove parent-coordinate cover and optional disjointness within categories.

    guards: iterable BranchSpec or iterable of constraint conjunctions. Bare
    conjunctions share the sole category continuous. With discrete choice,
    C1 must supply expected_categories, from independently computed enabled
    immediate choices. expected_categories=None accepts continuous-only.

    Parent coordinates are explicit if supplied; omitted variables are derived
    from parent rows only. Guards may NOT introduce latent sample variables.
    Child constraints, if supplied, are checked against the exact expected
    product. No status is definitive on a solver/budget error.

    A domain's support can have overlapping tie histories; use exclusive=False
    only when proving support cover. Probability path regions require
    exclusive=True and explicit zero-measure boundary regions.
    """
    if type(exclusive) is not bool:
        raise TypeError("exclusive must be bool")
    a = _Auditor(max_checks,max_rows,max_work,max_bits,max_total_work)
    try:
        parent = tuple(parent)
        variables = _valid_vars(_derive_vars(parent) if variables is None else variables)
        parent = _valid_rows(parent, variables,"parent")
        branch_list = []
        for i, b in enumerate(guards):
            if type(b) is not BranchSpec:
                b = BranchSpec(f"b{i}", tuple(b))
            token(b.id); token(b.category)
            branch_list.append(BranchSpec(b.id,
                _valid_rows(b.guard,variables,"guard"), b.category,
                _valid_vars(b.new_variables), tuple(b.extension),
                None if b.child_constraints is None else tuple(b.child_constraints)))
        ids = [b.id for b in branch_list]
        if len(ids) != len(set(ids)):
            a.fail("C2_DUPLICATE_BRANCH_ID")
        groups = {}
        for b in branch_list:
            groups.setdefault(b.category,[]).append(b)
        cats = tuple(expected_categories) if expected_categories is not None else ("continuous",)
        for c in cats:
            token(c)
        if len(cats) != len(set(cats)):
            a.fail("C2_DUPLICATE_EXPECTED_CATEGORY")
        if not set(groups) <= set(cats):
            a.fail("C2_UNEXPECTED_OR_UNDECLARED_DISCRETE_CATEGORY",
                   branches=tuple(sorted(set(groups)-set(cats))))
        parent_rec = a.ask(parent,variables,"parent_feasibility")
        if parent_rec.status == INFEASIBLE:
            # Empty parent is vacuously covered. Still require submitted children
            # to have the empty domain; don't permit detached forged child sets.
            for b in branch_list:
                if b.child_constraints is not None:
                    vv = tuple(variables)+b.new_variables
                    extension=_valid_rows(b.extension,vv,"extension")
                    child=_valid_rows(b.child_constraints,vv,"child")
                    _product(a,parent,b.guard,variables,b.new_variables,extension,child,b.id)
                elif b.new_variables or b.extension:
                    a.fail("C2_EXTENSION_WITHOUT_CHILD",branches=(b.id,))
            raise _Stop("PASS","C2_EMPTY_PARENT_VACUOUS")
        if not cats:
            a.fail("C2_NONEMPTY_PARENT_WITHOUT_CATEGORY",parent_rec)
        for category in cats:
            group = groups.get(category,[])
            if not group:
                a.fail("C2_MISSING_DISCRETE_CATEGORY_OR_EMPTY_COVER", parent_rec,
                       branches=(category,))
            # Any optional actual child set must match the exact expected product.
            for b in group:
                if b.child_constraints is None:
                    if b.new_variables or b.extension:
                        a.fail("C2_EXTENSION_WITHOUT_CHILD",branches=(b.id,))
                else:
                    vv = tuple(variables)+b.new_variables
                    extension=_valid_rows(b.extension,vv,"extension")
                    child=_valid_rows(b.child_constraints,vv,"child")
                    _product(a,parent,b.guard,variables,b.new_variables,extension,child,b.id)
            live = []
            for b in group:
                rec=a.ask(parent+b.guard,variables,"branch_feasibility",(category,b.id))
                if rec.status==FEASIBLE:
                    live.append(b)
            if exclusive:
                for i,b in enumerate(live):
                    for c in live[i+1:]:
                        rec=a.ask(parent+b.guard+c.guard,variables,"pair_overlap",(category,b.id,c.id))
                        if rec.status==FEASIBLE:
                            a.fail("C2_OVERLAPPING_BRANCHES",rec)
            # Cover proof: recursively subtract each feasible guard.
            # Each disjoint complement-fragment is checked before recursion;
            # every unsatisfiable leaf is accompanied by a linear contradiction.
            if not live:
                a.fail("C2_PARENT_NOT_COVERED",parent_rec,branches=(category,))
            # Reorder only proof-search operations, never the model branches:
            # simple axis-aligned cuts tend to prune expensive comparison trees.
            # Literal rows already in parent are redundant on every residual.
            live = [BranchSpec(b.id,_simplify_conjunction(b.guard,parent),b.category) for b in live]
            live.sort(key=lambda b: (sum(len(c.affine.terms)>1 for c in b.guard),
                                     sum(c.relation=="==" for c in b.guard),len(b.guard)))
            stack=[(0,parent,())]  # index, residual constraints, explicit split route
            while stack:
                i, residual, route=stack.pop()
                if i == len(live):
                    # All ancestors were checked feasible; a residual is a real witness.
                    rec=a.ask(residual,variables,"uncovered_residual",(category,)+route)
                    if rec.status==FEASIBLE:
                        a.fail("C2_PARENT_NOT_COVERED",rec)
                    continue
                b=live[i]
                # Branch whose guard is TRUE covers every remaining point.
                if not b.guard:
                    continue
                for j,frag in enumerate(complement_conjunction(b.guard)):
                    rows=residual+_simplify_conjunction(frag,residual)
                    next_route=route+(f"{b.id}:not:{j}",)
                    rec=a.ask(rows,variables,"cover_complement",(category,)+next_route)
                    if rec.status==FEASIBLE:
                        stack.append((i+1, rows, next_route))
        reason = "C2_DISJOINT_COVER" if exclusive else "C2_SUPPORT_COVER"
        raise _Stop("PASS",reason)
    except _Stop as stop:
        return a.outcome(stop)
    except (TypeError, ValueError) as exc:
        return a.outcome(_Stop("FAIL", "C2_MALFORMED_INPUT:"+str(exc)))


def validate_checks(result):
    """Check all recorded affirmative linear-geometry certificates directly.

    This is NOT a coverage verifier by itself. A missing proof-check row is not
    caught by this helper; independent check_partition must reconstruct the
    entire proof from the original parent, branch manifest and guards.
    """
    try:
        from .exact_feasibility import verify_witness, verify_infeasibility
    except ImportError:
        from exact_feasibility import verify_witness, verify_infeasibility
    if type(result) is not PartitionResult or result.checks != len(result.proof):
        return False
    if result.work != sum(r.work for r in result.proof):
        return False
    for r in result.proof:
        if r.status==FEASIBLE:
            if r.certificate or not verify_witness(r.rows,dict(r.witness),r.variables):
                return False
        elif r.status==INFEASIBLE:
            if r.witness or not verify_infeasibility(r.rows,r.certificate):
                return False
        elif result.status != "UNKNOWN":
            return False
    return True
