#!/usr/bin/env python3
"""Recheck exact source bytes and historical policy only. No historical solver invocation."""
from pathlib import Path
from collections import deque
import csv, hashlib, io, json, tarfile

ROOT=Path(__file__).resolve().parent
ARCH={
 'competition':('archived-concurrent-clock-source-evidence.tar.gz','1d0a9da1e7d8af902d5981fb532739e3083a639b3fe1bd42816505a4eb39c5ce',''),
 'highbound':('archived-density-bound-source-evidence.tar.gz','d301db0bc68be42237c5822e4001b4b9d29571160f18843762ece99a69bed18d',''),
 'closure':('archived-postcompletion-observation-source-evidence.tar.gz','a69ad37c39e91fac65f43dae0a9fee09748067ef4ef72a3d578f680c8e9e7937',''),
}
ANCHORS={
 'RACE_WINDOW_Q1':('competition','102a4068f7d007a93931b639213b8d7864f173b66605e04af3032f9dd11c822a','RACE_WINDOW_Q1'),
 'RACE_MAX_Q1':('competition','ef66ae39f16a133030064bebdb5dceb752adda7df0a569f07fa8d86d5941788e','RACE_MAX_Q1'),
 'ATOM_WORD_Q1':('competition','f87fa05e87c733e4df68e4ff91feb370a9f3c81654cb51fbe9382c119502f743','ATOM_WORD_Q1'),
 'RACE_MAX_2V4':('highbound','426904ab236267c077544ea87de50010ee5241cb47a08600d9bbf688016b8eb2','COUNTEREXAMPLE_RACE_MAX_2V4'),
 'F11_V2_WINDOW_FAULT':('highbound','45203bdc4aac3555538e5112858575dfe9d6f19ed03bf70f99af1773d815b63f','F11_V2_WINDOW_FAULT'),
 'Bpost_Q1':('closure','1b0237da4a995ee1becb4857cc6281fca62a6d6920c5076a719748de0842e9da','R_Bpost_Q1'),
 'M18_EXP':('closure','6c966bb3c0604a97f167087e431d6092b7fb2240c3a0570074ec4b1a3b2d8811','M18_infinite_exponential')
}
sha=lambda b:hashlib.sha256(b).hexdigest()
def demand(x,reason):
 if not x:raise ValueError(reason)
class Bundle:
 def __init__(self,key):
  name,self.digest,self.prefix=ARCH[key]; b=(ROOT/'source_archives'/name).read_bytes()
  demand(sha(b)==self.digest,'archive mismatch '+name)
  self.tar=tarfile.open(fileobj=io.BytesIO(b), mode='r:gz')
  if not self.prefix:
   matches=[n for n in self.tar.getnames() if n.endswith('/SHA256SUMS') or n=='SHA256SUMS']
   demand(len(matches)==1,'manifest uniqueness'); self.prefix=matches[0][:-len('SHA256SUMS')]
  self.manifest={}
  for line in self.read_raw('SHA256SUMS').decode().splitlines():
   if line.strip():
    h,n=line.split(maxsplit=1); n=n.strip().lstrip('*'); self.manifest[n.removeprefix('./')]=h
 def read_raw(self,path):
  return self.tar.extractfile(self.prefix+path).read()
 def get(self,path):
  b=self.read_raw(path)
  demand(path in self.manifest and sha(b)==self.manifest[path],'member not verified '+path)
  return b
 def rows(self,p):return list(csv.DictReader(io.StringIO(self.get(p).decode())))
def snap(name,b,lines):
 s=b.decode().splitlines();return {'name':name,'sha256':sha(b),'lines':lines,'text':'\n'.join(s[lines[0]-1:lines[1]])}
def independent_structure(rq):
 m=rq['model'];t=rq['task']; K=rq['domain']['k_bound']
 mark=lambda x:tuple(sorted((p,v) for p,v in x.items() if v))
 init=mark(m['initial']); cms={mark(x) for x in t['completion_markings']}; cids=set(t['completion_transitions'])
 seen={init}; todo=deque([init]); edges=[]; completion_after=[]; violations=[]; deadlock_noncompletion=[]
 while todo:
  a=todo.popleft(); d=dict(a); out=[]
  for tr in m['transitions']:
   if not all(d.get(p,0)>=v for p,v in tr['pre'].items()): continue
   q=d.copy()
   for p,v in tr['pre'].items():q[p]-=v
   for p,v in tr['post'].items():q[p]=q.get(p,0)+v
   demand(max(q.values(),default=0)<=K,'structural bound violated')
   b=mark(q); out.append(tr['id']); e={'from':dict(a),'transition':tr['id'],'to':dict(b),'label':tr['label'],'kind':tr['kind']}
   edges.append(e)
   if a in cms:completion_after.append(e)
   elif (tr['id'] in cids)!=(b in cms):violations.append(e)
   if b not in seen:
    demand(len(seen)<1024,'structural cap'); seen.add(b); todo.append(b)
  if not out and a not in cms:deadlock_noncompletion.append(dict(a))
 demand(not violations,'completion biconditional failed')
 return {'markings':len(seen),'edges':len(edges),'reachable_completion_markings':len(cms&seen),'completion_outgoing':completion_after,'noncompletion_deadlocks':deadlock_noncompletion}
def read_affine(b):
 path='code/candidate/implementations/probability/'
 rr=b.get(path+'race_regions.py');en=b.get(path+'subject_entry.py')
 checks=[(b"if D: raise Unsupported('post-completion",rr),(b"leaves.append(dict(s,termination='z_c'));continue",rr),(b"if not ids: leaves.append(dict(s,termination='z_d'))",rr),(b"if all(x>H for x,y in spans):",rr),(b"if any(y>H for x,y in spans): frontier.append",rr),(b"if t['label'] is not None and words:",rr),(b"k='unavailable' if term!='z_c'",rr),(b"return affine_public(request, observation_kind)",en)]
 for x,s in checks:demand(x in s,'policy rule mismatch '+repr(x))
 return [snap('race_regions.py',rr,(43,56)), snap('race_regions.py',rr,(98,134)),snap('race_regions.py',rr,(223,228)),snap('subject_entry.py',en,(768,775))]
def read_closure(b):
 p=b.get('versions/46f3424.tar.gz')
 demand(sha(p)=='87ae9f08309433261114a9c7e9f624f3aa61478f822b779a63f94be28c88ed47','closure source mismatch')
 s=tarfile.open(fileobj=io.BytesIO(p),mode='r:gz'); path='implementations/probability/'
 rr=s.extractfile(path+'continuous_v2.py').read(); en=s.extractfile(path+'subject_entry.py').read()
 checks=[(b"nm_raw = task.get('normal_termination_markings', [])",rr),(b"record_leaf(s, 'normal_termination', 'z_e'",rr),(b"record_leaf(s, 'deadlock', 'z_d')",rr),(b"record_leaf(s, 'first_completion', 'z_c')",rr),(b"interval [tau_c, min{tau_c+B_d, horizon}].",rr),(b"'word_rule': 'visible labels of the post-completion events, in order'",rr),(b"key = 'completion_time:unavailable'",rr),(b"if word_mass is not None:",rr),(b'Q1(t)=t',en)]
 for x,y in checks:demand(x in y,'policy rule mismatch '+repr(x))
 return [snap('continuous_v2.py',rr,l) for l in [(1961,1965),(2079,2091),(2297,2308),(2480,2491),(2725,2755),(2979,3009)]]+[snap('subject_entry.py',en,(26,42))]
def main():
 bundles={k:Bundle(k) for k in ARCH}
 report={}
 for anchor,(which,rawsha,case) in ANCHORS.items():
  b=bundles[which];rows=b.rows('execution_ledger.csv')
  if which=='closure':
   rows=[r for r in rows if r['request_sha256']==rawsha and r['role']=='subject' and r['version']=='46f3424fd6e1ed100ece57c918e2435fb056cedb']
   demand(len(rows)==1,'exact final closure row');r=rows[0];raw=b.get(r['input_path'])
  else: raw=b.get(f'inputs/{case}/request.json')
  demand(sha(raw)==rawsha,'raw digest mismatch '+anchor)
  w=json.loads(raw); rq=w['request']; st=independent_structure(rq)
  demand(w['observation_kind']=='Q1' and str(w['b_d'])==str(rq['domain']['B_d']),'wrapper observation mismatch')
  semantics={'legal_stop_markings':[], 'completion_time_available_on_completion':True,
             'time_noncompletion':'unavailable','termination_observable':False,'closed_record_endpoint':True}
  receipt_evidence=[]; scope=''
  if which=='competition':
   snippets=read_affine(b);worker=b.get('worker.py')
   demand(b"sys.path.insert(0,str(root/'code'/variant))" in worker and b"result=solve_subject(**w)" in worker,'candidate role dispatch mismatch')
   rows=[r for r in rows if r['task']==case and r['role']=='candidate-subject']
   demand(bool(rows),'missing exact candidate receipt')
   for r in rows:
    result=b.get(r['raw_result']); receiptpath=r['attempt']+'/receipt.json'; recbytes=b.get(receiptpath); rec=json.loads(recbytes)
    demand(rec['request_sha256']==r['request_sha256']==rawsha and rec['result_sha256']==r['result_sha256']==sha(result),'receipt/result identity')
    demand(rec['pilot_id']==case and rec['role']==r['role'] and rec['status']==r['status']=='OK' and rec['exit']==0 and r['exit']=='0','receipt role/status')
    js=json.loads(result)
    demand(js.get('evidence',{}).get('race_measure',{}).get('observation_kind')=='Q1','result policy evidence absent')
    receipt_evidence.append({'row':r,'receipt_sha256':sha(recbytes),'result_sha256':sha(result)})
   snippets.append(snap('worker.py',worker,(5,25)))
   scope='SOURCE_POLICY_RECONSTRUCTED_ARCHIVE_ROLE_BOUND'
   caveat='Archive manifest jointly binds candidate source, worker role dispatch and exact receipts. Receipts do not individually carry immutable source-tree/commit digest; not formal candidate execution identity.'
  elif which=='highbound':
   snippets=read_affine(b);prev=read_affine(bundles['competition'])
   demand([x['sha256'] for x in snippets]==[x['sha256'] for x in prev],'policy source differs from competition')
   rr=[r for r in rows if r['case']==case and r['role']=='patched-subject'];demand(len(rr)==1,'missing highbound attempt')
   r=rr[0]; result=b.get(r['artifact']); receiptpath=f'raw/{r["attempt"]}/receipt.json'
   rec= b.get(receiptpath) if receiptpath in b.manifest else None
   receipt_evidence.append({'row':r,'receipt_sha256':None if rec is None else sha(rec),'receipt_fields':None if rec is None else json.loads(rec),'result_sha256':sha(result)})
   scope='SOURCE_RULES_RECOVERED_EXECUTION_BINDING_UNPROVEN'
   caveat='Exact request and candidate source jointly manifest-bound; policy files byte-identical to competition. Patched attempt receipt lacks request/result/source digests or is absent, so no source-connected execution identity.'
  else:
   snippets=read_closure(b)
   demand(r['request_sha256']==rawsha and r['status']=='OK' and r['exit']=='0','closure execution mismatch')
   result=b.get(r['result_path']);recbytes=b.get(r['receipt_path']);rec=json.loads(recbytes)
   demand(sha(result)==r['result_sha256'] and rec['request_sha256']==rawsha and rec['result_sha256']==sha(result),'closure receipt mismatches')
   js=json.loads(result)
   receipt_evidence.append({'row':r,'receipt_sha256':sha(recbytes),'result_sha256':sha(result),'result_reason':js['reason'],'decision_status':js['decision_status']})
   if anchor=='Bpost_Q1':
    demand(rq['domain']['B_d']=='1' and bool(st['completion_outgoing']),'postcompletion paths absent')
    j=js['evidence']['engine']['joint_window'];demand(j['B_d']=='1' and 'post-completion word' in j['basis'],'actual joint window evidence absent')
    semantics['observation']='Q1 joint completion time and post-completion visible labels only'
    semantics['postcompletion_window']='closed [tau_c,min(tau_c+B_d,H_A)]; no change to frozen completion and fault class'
    semantics['historical_record_evidence']= {'windows':js['evidence']['engine']['observation_windows'],'joint_window_sha256':sha(json.dumps(j,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())}
    scope='SOURCE_POLICY_RECONSTRUCTED_POSTWORD_ADAPTER_REQUIRED'
    caveat='Actual archived source/receipt connected to commit 46f3424. R1 frozen policy qualification requires structurally deadlocked completion; actual Bpost has outgoing transitions, so requires explicit post-completion word mapping and independent recheck.'
   else:
    demand(js['decision_status']=='NOT_CERTIFIED' and 'unknown fields' in js['reason'],'expected refused request')
    scope='DOMAIN_UNPROVEN_HISTORICAL_INPUT_REFUSED'
    caveat='Exact receipt is a clean process return but source refused exponential transition rate before semantic execution. Continuous-wire declared policies do not prove observation of this unsupported law; no source policy resolution for exact anchor.'
  if which!='closure':
   demand(rq['domain']['B_d']=='0' and set(rq['task'])=={'completion_markings','completion_transitions','fault_transitions','observation'},'affine syntax not matching closed source')
   demand(not st['completion_outgoing'],'completion is not structural deadlock')
   kind=rq['task']['observation']['kind']
   demand(kind in ('external_word_first_completion_time','completion_time_continuous'),'unsupported affine observation')
   semantics['observation']=('Q1 identity jointly with visible labels up to first completion (for noncompletion, prefix word and unavailable time)' if kind=='external_word_first_completion_time' else 'Q1 completion time only')
   semantics['postcompletion_window']='B_d=0; completion terminates; no post-completion events (structural graph independently checked)'
  report[anchor]={'source_archive_sha256':b.digest,'raw_sha256':rawsha,'scope':scope,'semantics':None if anchor=='M18_EXP' else semantics,'declared_only_semantics':semantics if anchor=='M18_EXP' else None,'source_evidence':snippets,'receipt_evidence':receipt_evidence,'structural_recheck':st,'caveat':caveat,'formal_solver_calls':0}
 out={'schema':'independent-historical-policy-audit/v1','anchors':report,'formal_solver_calls':0,'scope':'policy and archived source identity only; no formal decision or probability proof'}
 print(json.dumps(out,sort_keys=True,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
