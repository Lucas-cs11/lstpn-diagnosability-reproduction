"""Paired baseline run using exactly the same explicit request and budgets.
The original frozen R4 entry and its result verifier are unchanged."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from fractions import Fraction as F
from hashlib import sha256
import os,sys,subprocess,resource,signal,json,time,shutil
from canonical_model import R4
from verify_r4.explicit_policy import parse_explicit
from core.contracts import ExecutionStatus
P=Path(__file__).resolve().parent
def sha(p):return sha256(p.read_bytes()).hexdigest()
from certificate_io import read
from verify_probability_result import verify_result
def run(d):
    raw=(d/'request.json').read_bytes();c=parse_explicit(raw).contract
    cpu=float(c.budget.cpu_seconds);wall=float(c.budget.wall_seconds)
    # Preserve the superseded wall-limited attempt before the stricter CPU-stop replay.
    prior=d/'baseline-first-wall-limit';prior.mkdir(exist_ok=True)
    for x in d.glob('baseline*'):
        if x.is_file() and not (prior/x.name).exists():shutil.copy2(x,prior/x.name)
    out=d/'baseline-result.json.gz';out.unlink(missing_ok=True)
    so=d/'baseline.stdout';se=d/'baseline.stderr';start=time.monotonic_ns();timed=False;cpu_stop=False;ticks=os.sysconf('SC_CLK_TCK')
    cmd=[sys.executable,'-B',str(R4/'solve_probability.py'),str(d/'request.json'),str(out)]
    env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':str(R4),'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
    # preexec_fn from a threaded process can deadlock, use a shell resource
    # launcher that execs the fixed Python command instead of running arbitrary code.
    launch=['bash','-c','ulimit -t "$1"; shift; exec "$@"','baseline-cap',str(int(cpu)),*cmd]
    with so.open('wb') as stdout,se.open('wb') as stderr:
        p=subprocess.Popen(launch,cwd=R4,env=env,stdout=stdout,stderr=stderr,start_new_session=True)
        while True:
            pid,st,r=os.wait4(p.pid,os.WNOHANG)
            if pid:break
            # Supervisory CPU limit independent of OS rlimit enforcement.
            # Single-threaded isolated original solver: /proc stat includes
            # process user and system CPU, checked every 10 ms.
            try:
                fields=Path(f'/proc/{p.pid}/stat').read_text().rsplit(')',1)[1].split()
                used=(int(fields[11])+int(fields[12]))/ticks
            except (FileNotFoundError,IndexError):used=0
            if used>=cpu-0.05:
                cpu_stop=True;os.killpg(p.pid,signal.SIGKILL);pid,st,r=os.wait4(p.pid,0);break
            if (time.monotonic_ns()-start)/1e9>=wall:
                timed=True;os.killpg(p.pid,signal.SIGKILL);pid,st,r=os.wait4(p.pid,0);break
            time.sleep(.01)
        p.returncode=os.waitstatus_to_exitcode(st)
    cs=F.from_float(r.ru_utime)+F.from_float(r.ru_stime);ws=F(time.monotonic_ns()-start,10**9)
    exceeded=timed or cpu_stop or cs>c.budget.cpu_seconds or ws>c.budget.wall_seconds or p.returncode in (-signal.SIGXCPU,-signal.SIGKILL)
    result=None;check=False;reason=None;vp=None
    if out.exists() and p.returncode==0:
        result=read(out);check=bool(verify_result(raw,result));reason=result.reason
        if result.c6 and result.c6.v_p is not None:vp=result.c6.v_p.value
    status=ExecutionStatus.RESOURCE_LIMIT.value if exceeded else (result.status.value if result and check else ExecutionStatus.INTERNAL_ERROR.value)
    data=dict(request_sha=sha(d/'request.json'),original_source_manifest=sha(R4/'R4_SHA256SUMS'),status=status,v_p=vp,reason=reason,actual_exit=p.returncode,
       timed=timed,cpu_stop=cpu_stop,exceeded=exceeded,cpu_s=str(cs),wall_s=str(ws),cpu_cap=str(c.budget.cpu_seconds),wall_cap=str(c.budget.wall_seconds),rss_kib=r.ru_maxrss,
       independent_original_replay=check,result_sha=sha(out) if out.exists() else None,stdout_sha=sha(so),stderr_sha=sha(se),command=cmd)
    (d/'baseline-receipt.json').write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
    print(d.name,status,round(float(cs),3),round(float(ws),3),check,reason,flush=True)
    return data
if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=2) as e:list(e.map(run,sorted((P.parent/'evaluations').glob('r*'))))
