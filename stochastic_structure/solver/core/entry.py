"""Fail-closed canonical entry. Does not issue a result without an implemented decision procedure."""
from canonical_adapter import parse_raw, InvalidInput, UnsupportedCapability
from .decide import EntryOutcome
from .contracts import ExecutionStatus

def prepare(raw:bytes):
    """Return normalized legacy input evidence. Domain remains unproven."""
    return parse_raw(raw)

def solve_subject_vnext(raw:bytes)->EntryOutcome:
    try: a=prepare(raw)
    except InvalidInput as exc: return EntryOutcome(ExecutionStatus.INVALID_INPUT,str(exc))
    except UnsupportedCapability as exc: return EntryOutcome(ExecutionStatus.UNSUPPORTED,str(exc))
    # No field/claim from a caller may promote this to formal certification.
    return EntryOutcome(ExecutionStatus.NOT_IMPLEMENTED,'R0 validated representation only; independent mathematical solver/proof stages not implemented',a.raw_sha256)
