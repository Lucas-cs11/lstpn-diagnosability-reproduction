"""Actual isolated candidate entry. This does not modify frozen R4.
Unavailable acceleration is an explicit fallback request; caller dispatches
to old R4 with remaining resource budgets, never promotes incomplete evidence.
"""
from pathlib import Path
import json,sys
from canonical_model import load_model,header
from structural import inspect_graph
from run_support import run
from certify_math import evaluate,Unknown
from dispatch_policy import select

def execute(d,control=False):
    req=(d/'request.json').read_bytes()
    if not control:
        route,reason=select(req)
        if route!='uniform-tail-candidate':return {'fallback':True,'reason':'FROZEN_R4_ROUTE','detail':reason}
    try:
        c,m=load_model(req)
        g=inspect_graph(req)
    except (ValueError,RecursionError) as e:return {'fallback':True,'reason':'UNQUALIFIED_TAIL_DOMAIN','detail':str(e)}
    if (d/'model.hpp').read_text()!=header(m):raise ValueError('candidate header mismatch')
    # No hand-waved support proof; require actual complete independent STN replay.
    sub=run(d,'enum','subject',isolated=False);ref=run(d,'ref','reference',isolated=False)
    if not sub['complete'] or not ref['complete']:
        return {'fallback':True,'reason':'INCOMPLETE_SUPPORT_EXECUTION','details':[sub,ref]}
    try:
        return evaluate(d)
    except Unknown as e:return {'fallback':True,'reason':'CLASS_APPLICABILITY_NOT_PROVEN','detail':str(e)}
    # Any mismatched certificate is an error, not fallback with fake data.
if __name__=='__main__':
    d=Path(sys.argv[1]).resolve()
    out=execute(d,control="--control" in sys.argv[2:])
    (d/'candidate-result.json').write_text(json.dumps(out,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
    print(out.get('decision',out.get('reason')),flush=True)
