"""Recompute archived mathematical certificate payload and execution-graph links.
This does not claim the portable source or environment is byte-identical to the
one named in the original execution receipt.
"""
from pathlib import Path
import sys,json
from fractions import Fraction as F
P=Path(__file__).resolve().parent
sys.path.insert(0,str(P/'tail_solver'))
from canonical_model import load_model
from certify_math import verify
from supervise import graph_from,sha,objectsha
from core.contracts import ExecutionReceiptSchema,ExecutionStatus,ProofNode,ProofGraph,Stage,evidence_sha
def check(d):
    req=(d/'request.json').read_bytes();c,_=load_model(req)
    r=json.loads((d/'C7-receipt.json').read_text());o=json.loads((d/'candidate-result.json').read_text());e=json.loads((d/'source-environment.json').read_text())
    assert r['source_sha']==e['source_sha']==objectsha(e['source'])
    assert r['environment_sha']==e['environment_sha']==objectsha(e['environment'])
    assert r['request_sha']==sha(d/'request.json') and r['result_sha']==sha(d/'candidate-result.json')
    assert r['stdout_sha']==sha(d/'entry.stdout') and r['stderr_sha']==sha(d/'entry.stderr')
    if r['proof_graph'] is None:
        assert o['fallback'];return 'no mathematical decision claimed'
    assert verify(d,o),'independent mathematical replay mismatch'
    g=graph_from(o)
    old=ExecutionReceiptSchema(r['request_sha'],r['source_sha'],r['environment_sha'],r['attempt'],ExecutionStatus(r['status']),r['result_sha'],r['stdout_sha'],r['stderr_sha'],F(r['cpu_s']),F(r['wall_s']),r['rss_kib'],r['exit_code'])
    node=ProofNode(g.input_sha256,Stage.EXECUTION,'tail-new-candidate-actual-supervised-execution/v1',(g.nodes[-1].id,),evidence_sha((old,r['result_sha'],sha(d/'source-environment.json'))))
    full=ProofGraph(g.input_sha256,g.nodes+(node,))
    act=[dict(id=x.id,stage=x.stage.value,rule=x.rule_id,parents=list(x.parents),payload_sha=x.payload_sha256) for x in full.nodes]
    assert act==r['proof_graph'],'archived receipt payload graph mismatch'
    return 'mathematical payload and recorded receipt graph verified'
if __name__=='__main__':
    for d in sys.argv[1:]:print(d,check(P/d))

