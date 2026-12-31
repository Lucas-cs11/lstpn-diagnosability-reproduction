"""New branch route selection; frozen R4 remains default for all legacy,
unsupported, small, and insufficiently budgeted requests. The threshold
is a computational policy only, not a mathematical eligibility criterion.
No input-ID exceptions, no change to actual decision parameters.
"""
import json
from structural import inspect_graph
MIN_STRUCTURAL_PATHS=1024

def select(raw,*,threshold=MIN_STRUCTURAL_PATHS):
    try:x=json.loads(raw)
    except (ValueError,TypeError,UnicodeDecodeError):return 'frozen-r4','canonical parser will reject/handle raw'
    if not isinstance(x,dict) or x.get('wire')!='p1-explicit-policy/v1':
        return 'frozen-r4','historical or other frozen source semantics'
    try:stats=inspect_graph(raw)
    except (ValueError,RecursionError,TypeError):return 'frozen-r4','tail structural sufficient condition not proved'
    if stats['paths']<threshold:return 'frozen-r4','small structural support: preserve full risk computation'
    return 'uniform-tail-candidate','large finite structural support and qualified source'

def original_passthrough(raw):
    route,reason=select(raw)
    if route!='frozen-r4':
        raise ValueError('tail candidate route requires actual supervised certificate runner')
    from core.r4.entry import solve_subject_vnext
    return solve_subject_vnext(raw)
