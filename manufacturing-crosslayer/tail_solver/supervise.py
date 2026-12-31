"""Actual outer C7 supervisor for new candidate, using frozen R0 receipt and
proof graph types. It separately checks mathematical readback. No legacy
or unqualified result is misrepresented as a certified new-branch verdict."""
from pathlib import Path
import subprocess,resource,time,os,signal,sys,json,platform
from fractions import Fraction as F
from hashlib import sha256
from canonical_model import R4
from verify_r4.explicit_policy import parse_explicit
from core.contracts import Stage,ProofNode,ProofGraph,ExecutionReceiptSchema,ExecutionStatus,evidence_sha
from certify_math import verify,freeze
P=Path(__file__).resolve().parent
def sha(p):return sha256(p.read_bytes()).hexdigest()
def objectsha(x):return sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def source_manifest():
    candidate={name:sha(P/name) for name in ('canonical_model.py','structural.py','witness.py','fresh_tail.py','support_mass.py','project.py','independent_mass.py','certify_math.py','run_support.py','candidate_entry.py','dispatch_policy.py','enumerate.cpp','reference_enumerate.cpp','supervise.py')}
    checker={'independent_c0c3.py':sha(P.parent/'independent/independent_c0c3.py')}
    core={}
    for folder in ('core','verify_core','verify_r1','verify_r2','verify_r3','verify_r4'):
        core.update({str(p.relative_to(R4)):sha(p) for p in (R4/folder).rglob('*.py') if not p.name.startswith('._')})
    core['canonical_adapter.py']=sha(R4/'canonical_adapter.py')
    return dict(candidate=candidate,checker=checker,frozen_core=core,frozen_manifest_sha=sha(R4/'R4_SHA256SUMS'))
def graph_from(out):
    g=[]
    for n in out['proof_graph']:
        t=ProofNode(out['semantic_sha'],Stage(n['stage']),n['rule'],tuple(n['parents']),n['payload_sha'])
        if t.id!=n['id']:raise ValueError('proof graph node mismatch')
        g.append(t)
    return ProofGraph(out['semantic_sha'],tuple(g))

def supervise(d,validate=True,control=False):
    d=d.resolve();req=d/'request.json';c=parse_explicit(req.read_bytes()).contract
    sh=source_manifest(); source=objectsha(sh)
    env=dict(python=sys.version,platform=platform.platform(),compiler=subprocess.check_output(['g++','--version'],text=True).splitlines()[0],scope='actual supervised tail candidate')
    eh=objectsha(env)
    (d/'source-environment.json').write_text(json.dumps(dict(source_sha=source,source=sh,environment_sha=eh,environment=env),indent=2,sort_keys=True)+'\n')
    cpu=float(c.budget.cpu_seconds);wall=float(c.budget.wall_seconds)
    result=d/'candidate-result.json';result.unlink(missing_ok=True)
    so=d/'entry.stdout';se=d/'entry.stderr';start=time.monotonic_ns();timed=False
    def cap():resource.setrlimit(resource.RLIMIT_CPU,(max(1,int(cpu)-1),int(cpu)))
    with so.open('wb') as stdout,se.open('wb') as stderr:
        p=subprocess.Popen([sys.executable,'-B',str(P/'candidate_entry.py'),str(d)]+(['--control'] if control else []),stdout=stdout,stderr=stderr,start_new_session=True,preexec_fn=cap)
        while True:
            pid,st,r=os.wait4(p.pid,os.WNOHANG)
            if pid:break
            if (time.monotonic_ns()-start)/1e9>=wall:
                timed=True;os.killpg(p.pid,signal.SIGKILL);pid,st,r=os.wait4(p.pid,0);break
            time.sleep(.01)
        p.returncode=os.waitstatus_to_exitcode(st)
    ws=F(time.monotonic_ns()-start,10**9);cs=F.from_float(r.ru_utime)+F.from_float(r.ru_stime)
    over=timed or cs>c.budget.cpu_seconds or ws>c.budget.wall_seconds
    out=json.loads(result.read_bytes()) if result.exists() else None
    math_ok=False;graph=None
    if not over and p.returncode==0 and out and not out.get('fallback'):
        # Verify the canonical graph and identical mathematical certificate
        # in a separate replay, using actual checked support/reference tables.
        math_ok=validate and verify(d,out)
        if math_ok:graph=graph_from(out)
    if over or p.returncode in (-signal.SIGXCPU,-signal.SIGKILL):status=ExecutionStatus.RESOURCE_LIMIT
    elif not out or p.returncode!=0:status=ExecutionStatus.INTERNAL_ERROR
    elif out.get('fallback'):status=ExecutionStatus.RESOURCE_LIMIT if out['reason']=='INCOMPLETE_SUPPORT_EXECUTION' else ExecutionStatus.DOMAIN_UNPROVEN
    elif not math_ok:status=ExecutionStatus.INTERNAL_ERROR
    else:status=ExecutionStatus(out['candidate_status'])
    receipt=ExecutionReceiptSchema(sha(req),source,eh,sha256((str(start)+str(d)+source).encode()).hexdigest(),status,
       sha(result) if result.exists() else None,sha(so),sha(se),cs,ws,r.ru_maxrss,p.returncode)
    c7=None
    if graph is not None and status in (ExecutionStatus.CERTIFIED,ExecutionStatus.RESOURCE_LIMIT):
        n=ProofNode(graph.input_sha256,Stage.EXECUTION,'tail-new-candidate-actual-supervised-execution/v1',(graph.nodes[-1].id,),
            evidence_sha((receipt,sha(result),sha(d/'source-environment.json'))))
        full=ProofGraph(graph.input_sha256,graph.nodes+(n,))
        c7=[dict(id=x.id,stage=x.stage.value,rule=x.rule_id,parents=list(x.parents),payload_sha=x.payload_sha256) for x in full.nodes]
    record=dict(request_sha=receipt.request_sha256,source_sha=source,environment_sha=eh,attempt=receipt.attempt_id,result_sha=receipt.result_sha256,
        stdout_sha=receipt.stdout_sha256,stderr_sha=receipt.stderr_sha256,status=receipt.status.value,exit_code=p.returncode,cpu_s=str(cs),wall_s=str(ws),
        cpu_cap=str(c.budget.cpu_seconds),wall_cap=str(c.budget.wall_seconds),rss_kib=r.ru_maxrss,timed=timed,over_budget=over,independent_math_readback=math_ok,
        proof_graph=c7)
    (d/'C7-receipt.json').write_text(json.dumps(record,sort_keys=True,indent=2)+'\n')
    print(d.name,status.value,round(float(cs),3),round(float(ws),3),out and out.get('decision'),out and out.get('reason'),flush=True)
    return record,out
if __name__=='__main__':
    for x in sys.argv[1:]:supervise(Path(x))
