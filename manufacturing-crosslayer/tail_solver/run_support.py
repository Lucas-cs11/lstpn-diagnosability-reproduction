"""OS supervision of both support engines. No C7 promotion here: raw attempt
receipts and exact resource measurements for the subsequent certificate gate."""
from pathlib import Path
import json,os,subprocess,resource,signal,time
from hashlib import sha256
from fractions import Fraction as F
from canonical_model import load_model
def filehash(p):return sha256(p.read_bytes()).hexdigest()
def run(d,exe,tag,*,isolated=True):
    req=d/'request.json';c,_=load_model(req.read_bytes())
    wall=float(c.budget.wall_seconds);cpu=float(c.budget.cpu_seconds)
    target=d/(tag+'.csv');target.unlink(missing_ok=True)
    so=d/(tag+'.stdout');se=d/(tag+'.stderr')
    t=time.monotonic_ns();timed=False
    def cap():resource.setrlimit(resource.RLIMIT_CPU,(max(1,int(cpu)-1),int(cpu)))
    with so.open('wb') as stdout,se.open('wb') as stderr:
        p=subprocess.Popen([str(d/exe),str(target)],stdout=stdout,stderr=stderr,preexec_fn=cap,start_new_session=isolated)
        while True:
            pid,st,ru=os.wait4(p.pid,os.WNOHANG)
            if pid:break
            if (time.monotonic_ns()-t)/1e9>=wall:
                timed=True
                if isolated:os.killpg(p.pid,signal.SIGKILL)
                else:p.kill()
                pid,st,ru=os.wait4(p.pid,0);break
            time.sleep(.005)
        p.returncode=os.waitstatus_to_exitcode(st)
    ws=F(time.monotonic_ns()-t,10**9);cs=F.from_float(ru.ru_utime)+F.from_float(ru.ru_stime)
    data=dict(request_sha=filehash(req),header_sha=filehash(d/'model.hpp'),exe_sha=filehash(d/exe),attempt=sha256((str(t)+str(req)+tag).encode()).hexdigest(),
        exit=p.returncode,timed=timed,cpu_s=str(cs),wall_s=str(ws),cpu_cap=str(c.budget.cpu_seconds),wall_cap=str(c.budget.wall_seconds),rss_kib=ru.ru_maxrss,
        stdout_sha=filehash(so),stderr_sha=filehash(se),result_sha=filehash(target) if target.exists() else None,
        complete=p.returncode==0 and not timed and cs<=c.budget.cpu_seconds and ws<=c.budget.wall_seconds and so.read_text().startswith('complete=1 '))
    (d/(tag+'.receipt.json')).write_text(json.dumps(data,indent=2)+'\n')
    print(d.name,tag,data['complete'],round(float(cs),3),round(float(ws),3),so.read_text().strip(),se.read_text().strip(),flush=True)
    return data
if __name__=='__main__':
    for d in sorted((Path(__file__).resolve().parent.parent/'evaluations').glob('r*')):
        a=run(d,'enum','subject');b=run(d,'ref','reference')
        if a['complete'] and b['complete']:
            assert a['result_sha']==b['result_sha'],'independent support result mismatch'
