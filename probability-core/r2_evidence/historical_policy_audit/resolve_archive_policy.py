#!/usr/bin/env python3
"""Policy evidence adapter, deliberately not a DomainProof generator.

Reopen historical archives each time. Caller must independently verify the
new symbolic path and support/path-probability mass traversal and projection agree with these explicit policies before
authorizing a formal result. A source witness is not a new solver receipt.
"""
from pathlib import Path
import hashlib,json,subprocess,sys
ROOT=Path(__file__).resolve().parent
def resolve(raw: bytes):
 if type(raw) is not bytes:raise TypeError('exact original raw bytes required')
 h=hashlib.sha256(raw).hexdigest()
 out=subprocess.check_output([sys.executable,str(ROOT/'audit_policy.py')],cwd=ROOT)
 entries=json.loads(out)['anchors']
 found=[(name,row) for name,row in entries.items() if row['raw_sha256']==h]
 if len(found)!=1:raise ValueError('unknown exact archived raw request')
 name,row=found[0];scope=row['scope']
 if scope=='DOMAIN_UNPROVEN_HISTORICAL_INPUT_REFUSED':
  return {'name':name,'status':'POLICY_UNRESOLVED','reason':row['caveat']}
 if scope=='SOURCE_RULES_RECOVERED_EXECUTION_BINDING_UNPROVEN':
  return {'name':name,'status':'POLICY_UNRESOLVED','reason':row['caveat'],'source_rules':row['semantics']}
 projection=('POSTCOMPLETION_WORD_TIME_JOINT' if name=='Bpost_Q1' else
             'PREFIX_WORD_TIME_JOINT' if name=='ATOM_WORD_Q1' else 'COMPLETION_TIME_ONLY')
 rowbytes=json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
 evidence=hashlib.sha256(rowbytes).hexdigest()
 return {'name':name,'status':'SOURCE_POLICY_RECONSTRUCTED_PENDING_R1_R2_RECHECK',
         'raw_sha256':h,'evidence_sha256':evidence,'policy':{'legal_stop_markings':[],
         'completion_time_available':True,'termination_observable':False,'include_record_end_zero':True,
         'scope':'SOURCE_EVIDENCE_PENDING_CHECK','provenance_refs':[evidence]},
         'projection':projection, 'semantics':row['semantics'],'reason':row['caveat']}
if __name__=='__main__':
 if len(sys.argv)!=2:raise SystemExit('usage: resolve_archive_policy.py EXACT_LEGACY_REQUEST.json')
 print(json.dumps(resolve(Path(sys.argv[1]).read_bytes()),sort_keys=True,ensure_ascii=False,indent=2))
