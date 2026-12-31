"""Read-only archive checks. Does not claim reexecution of archived solver."""
from pathlib import Path
from fractions import Fraction as F
from hashlib import sha256
import csv,json,gzip,collections
P=Path(__file__).resolve().parent
def digest(p):return sha256(p.read_bytes()).hexdigest()
def objsha(x):return sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def rd(p):return json.loads(p.read_bytes())
def verify_provenance():
 rows=list(csv.DictReader((P/'artifact_provenance.csv').open()))
 assert len(rows)==len({r['relative_path'] for r in rows})
 for r in rows:
    assert digest(P/r['relative_path'])==r['file_sha256'],r['relative_path']
    assert (r['source_sha256']==r['file_sha256'])==(r['representation']=='byte_preserved')
 return len(rows)
def verify_support():
 for r in ('15.9','36.4','36.5','36.6'):
    d=P/'support/cases'/r
    def read(p):return {(x['class'],x['seq1based']):(x['word'],x['lo_ds'],x['hi_ds']) for x in csv.DictReader(p.open())}
    a,b=read(d/'paths_A_extended.csv'),read(d/'paths_B.csv')
    assert a==b and len(a)==12924
    groups=collections.defaultdict(lambda:[[],[]])
    for (cl,seq),(w,lo,hi) in a.items():groups[w][cl=='F'].append((int(lo),int(hi)))
    counts=[0,0,0]
    for n,f in groups.values():
        for x,y in n:
            for u,v in f:
                gap=min(y,v)-max(x,u)
                counts[0 if gap<0 else 1 if gap==0 else 2]+=1
    assert counts=={'15.9':[132267,10047,764832],'36.4':[907122,0,24],'36.5':[907122,24,0],'36.6':[907146,0,0]}[r]
    assert len(groups)==108 and sum(bool(n and f) for n,f in groups.values())==54
 print('4 independent support ledgers, 51,696 paths per method; exact pair counts match')
def verify_actual():
 counts=collections.Counter()
 for top in ('evaluations','mechanism_controls'):
  for d in sorted((P/top).iterdir()):
    if not d.is_dir():continue
    r=rd(d/'C7-receipt.json');o=rd(d/'candidate-result.json');e=rd(d/'source-environment.json')
    assert r['request_sha']==digest(d/'request.json')
    assert r['result_sha']==digest(d/'candidate-result.json')
    assert r['stdout_sha']==digest(d/'entry.stdout') and r['stderr_sha']==digest(d/'entry.stderr')
    assert r['source_sha']==e['source_sha']==objsha(e['source'])
    assert r['environment_sha']==e['environment_sha']==objsha(e['environment'])
    counts[top,r['status']]+=1
    if r['proof_graph'] is None:
      assert o['fallback']
      continue
    assert len(r['proof_graph'])==8 and len(o['proof_graph'])==7 and r['proof_graph'][:-1]==o['proof_graph']
    assert r['independent_math_readback'] and not r['timed'] and not r['over_budget']
    assert F(r['cpu_s'])<=F(r['cpu_cap']) and F(r['wall_s'])<=F(r['wall_cap']) and r['exit_code']==0
    for name in ('subject','reference'):
      s=rd(d/(name+'.receipt.json'))
      assert s['complete'] and s['request_sha']==r['request_sha']
      for k,f in [('header_sha','model.hpp'),('exe_sha','enum' if name=='subject' else 'ref'),('stdout_sha',name+'.stdout'),('stderr_sha',name+'.stderr'),('result_sha',name+'.csv')]:
        assert s[k]==digest(d/f)
    assert digest(d/'subject.csv')==digest(d/'reference.csv')
    if top=='evaluations':
      b=rd(d/'baseline-receipt.json');assert b['request_sha']==r['request_sha'] and b['status']=='RESOURCE_LIMIT' and b['cpu_stop'] and b['result_sha'] is None
      assert F(b['cpu_s'])<=15 and F(b['wall_s'])<=20
      tab={x['model']:x for x in rd(P/'summary.json')};x=tab[d.name]
      assert o['pe']==x['Pe'] and o['gamma']==x['Gamma'] and o['decision']['v_p']==x['vP']
 print('17 recorded executions bound by request/result/receipt hashes:',dict(counts))
def verify_regression():
 summary=rd(P/'regression/comparison.json')
 old={x['case_id']:x for x in csv.DictReader((P/'regression/reference_attempts.csv').open())}
 assert len(summary['rows'])==len(old)==112
 env=rd(P/'regression/cases/environment_summary.json')
 assert env['representation']=='scientific_environment_summary'
 provenance={r['relative_path']:r for r in csv.DictReader((P/'artifact_provenance.csv').open())}
 env_prov=provenance['regression/cases/environment_summary.json']
 assert env['original_record_sha256']==env_prov['source_sha256']!=env_prov['file_sha256']
 ledger={x['case_id']:x for x in csv.DictReader((P/'regression/cases/attempt_ledger.csv').open())}
 assert len(ledger)==112
 ids=set()
 for x in summary['rows']:
    c=x['case'];d=P/'regression/cases'/c
    assert digest(d/'result.json.gz')==old[c]['result_sha']
    row=ledger[c]
    assert digest(d/'result.json.gz')==row['result_sha'] and digest(d/'c7_receipt.json.gz')==row['receipt_sha'] and digest(d/'resources.json')==row['resource_sha']
    receipt=json.loads(gzip.decompress((d/'c7_receipt.json.gz').read_bytes()))['fields']
    raw=receipt['receipt']['fields']
    assert receipt['source_manifest_sha']==env['original_source_manifest_sha256'] and receipt['environment_manifest_sha']==env['original_environment_manifest_sha256']
    assert raw['source_sha256']==row['source_sha']==env['original_source_inventory_sha256']
    assert raw['environment_sha256']==row['environment_sha']==env['original_environment_object_sha256']
    assert raw['request_sha256']==row['request_sha']==x['request_sha'] and raw['result_sha256']==row['result_sha']
    assert raw['attempt_id']==row['attempt_id']==x['new_attempt_id']
    assert x['request_sha']==old[c]['request_sha'] and x['equal_result_bytes'] and x['equal_status']
    assert x['new_attempt_id']!=old[c]['attempt_id'] and x['new_attempt_id'] not in ids;ids.add(x['new_attempt_id'])
 print('112 result files byte-identical to archived reference SHA; unique comparison attempt IDs; archived source/environment manifest identities match all receipts')
if __name__=='__main__':
 print('artifact hashes checked:',verify_provenance());verify_support();verify_actual();verify_regression()

