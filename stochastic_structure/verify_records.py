import argparse,dataclasses,enum,gzip,hashlib,importlib,json,os,platform,resource,signal,subprocess,sys,time,uuid
from fractions import Fraction as F
from pathlib import Path
ROOT=Path(__file__).resolve().parent; SOLVER=Path(os.environ.get('HISTORICAL_SOLVER_DIR',str(ROOT/'solver'))); sys.path.insert(0,str(SOLVER))
from core.contracts import ExecutionStatus,ExecutionReceiptSchema,Stage,ProofGraph,ProofNode,evidence_sha,bridge_legacy,DomainState
from core.r4.entry import FormalResult
from core.r4.transport import compressed
from verify_r4.explicit_policy import parse_explicit
from verify_r4.c6 import verify_c6
from canonical_adapter import parse_raw
from verify_r1.domain import DomainAssessment
from core.r1.semantics import ReplayPolicy
from core.r1.entry import Qualification
MODULES=['core.contracts','core.decide','core.r1.semantics','core.r1.entry','verify_r1.domain','verify_r1.exact_feasibility','verify_r1.partition_checker','verify_r1.concrete_replay','verify_r1.tree_checker','verify_r1.support','core.r2.contracts','verify_r2.exact_mass','verify_r2.mass_bounds','verify_r2.ledger','verify_r2.measure_checker','core.r3.projection','core.r3.source_postword_types','verify_r3.exact_projection','verify_r3.rank_projection','verify_r3.density_bounds','verify_r3.risk','core.r4.entry','verify_r4.c6','verify_r4.policy_attestation','verify_r4.explicit_policy']
TYPES={};ENUMS={}
for m in map(importlib.import_module,MODULES):
 for obj in vars(m).values():
  if isinstance(obj,type) and obj.__module__==m.__name__:
   if dataclasses.is_dataclass(obj):TYPES[obj.__name__]=obj
   if issubclass(obj,enum.Enum):ENUMS[obj.__name__]=obj
TYPES['ReplayPolicy']=ReplayPolicy
@dataclasses.dataclass(frozen=True)
class C7Record:
 receipt:ExecutionReceiptSchema
 case_id:str
 result_proof_sha:str|None
 graph:ProofGraph|None
 raw_underlying_sha:str|None
 wall_cap:F
 cpu_cap:F
 observed_resource_sha:str
 source_manifest_sha:str
 environment_manifest_sha:str
 scope:str=''
TYPES['C7Record']=C7Record
def ck(x,m):
 if not x:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def ps(p):return sha(p.read_bytes())
def enc(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
def dup(pairs):
 d={}
 for k,v in pairs:ck(k not in d,'duplicate key');d[k]=v
 return d
def decode(x):
 if type(x) is list:return tuple(decode(v) for v in x)
 if type(x) is dict:
  if '$rational' in x:
   ck(set(x)=={'$rational'} and type(x['$rational']) is str,'rational tag')
   v=F(x['$rational']);ck(str(v)==x['$rational'],'noncanonical rational');return v
  if '$enum' in x:
   ck(set(x)=={'$enum','value'} and x['$enum'] in ENUMS,'enum tag'); return ENUMS[x['$enum']](x['value'])
  if '$type' in x:
   ck(set(x)=={'$type','fields'} and x['$type'] in TYPES,'typed payload')
   ty=TYPES[x['$type']];fs=x['fields'];ck(type(fs) is dict and set(fs)=={f.name for f in dataclasses.fields(ty)},'type fields mismatch')
   return ty(**{k:(v if ty is DomainAssessment and k=='payload' else decode(v)) for k,v in fs.items()})
  ck(not any(k.startswith('$') for k in x),'unexpected tag');return {k:decode(v) for k,v in x.items()}
 ck(x is None or type(x) in (str,int,bool),'nonexact JSON type');return x
def read(p):
 with gzip.open(p,'rb') as f:b=f.read(200_000_001)
 ck(len(b)<=200_000_000,'evidence decode cap');return decode(json.loads(b,object_pairs_hook=dup))
def verify_result(w,result):
 ck(type(result) is FormalResult and result.request_sha==sha(w) and result.stage=='C0_C6','source identity')
 if result.c6 is None:
  ck(result.status is not ExecutionStatus.CERTIFIED,'no C6');return
 raw=parse_explicit(w).legacy_raw;c=bridge_legacy(parse_raw(raw));q=result.r1;m=result.r2;p=result.projection;r=result.risk
 ck(result.underlying_raw_sha==sha(raw) and q.support_tree.contract==q.mass_tree.contract==c and result.status==result.c6.status and result.reason==result.c6.reason and result.attestation is not None,'source/result binding')
 nod=min(512,c.budget.max_nodes//2);sp=min(512,c.budget.max_splits//2)
 for t in (q.support_tree,q.mass_tree):
  ck((t.node_limit,t.split_limit,t.depth_limit)==(nod,sp,c.budget.max_depth),'R1 budget drift')
  ck(t.used_splits==sum(max(0,len(e.edges)-1) for e in t.expansions),'R1 splits')
 left=c.budget.max_splits-q.support_tree.used_splits-q.mass_tree.used_splits;c2=min(128,left//3);ck(m.requested_splits==c2,'R2 budget drift')
 left-=m.used_splits;pc=min(256,left//2);ck(p.requested_splits==pc,'R3 budget drift')
 ck(verify_c6(raw,q,m,p,r,result.c6,policy_attestation=result.attestation,explicit_wrapper=w,source_postword=False,
              expected_projection_splits=pc,expected_r2_splits=c2,expected_risk_splits=128,root_budget=128),'C0-C6 mismatch')
 ck(result.c6.source_request_sha==result.request_sha and result.c6.joint_key==result.attestation.formal_joint_key,'formal key')
 if result.status is ExecutionStatus.CERTIFIED:ck(result.c6.domain_proof.state is DomainState.PROVEN and result.c6.decision_ref is not None,'unproved conclusive')

def main():
    import csv
    p=argparse.ArgumentParser(description="Check archived numerical data and result identities without rerunning the solver.")
    p.add_argument('--check-historical',action='store_true',help='Revalidate the original mathematical proof using the exact original source directory supplied in HISTORICAL_SOLVER_DIR.')
    p.add_argument('--case',help='Only this configuration identifier; otherwise all available formal records.')
    args=p.parse_args()
    if args.check_historical:ck('HISTORICAL_SOLVER_DIR' in os.environ,'Provide the exact immutable historical solver directory')
    with (ROOT/'formal_results.csv').open() as stream: rows=list(csv.DictReader(stream))
    if args.case:
        rows=[r for r in rows if r['configuration_id']==args.case]
        ck(len(rows)==1,'Unknown configuration')
    for row in rows:
        folder=ROOT/'formal_results'/row['configuration_id']
        req=(folder/'request.json').read_bytes()
        ck(req==(ROOT/'requests'/(row['configuration_id']+'.json')).read_bytes(),'Input mismatch')
        ck(sha(req)==row['request_sha256'],'Input checksum mismatch')
        ck(ps(folder/'result.json.gz')==row['result_sha256'],'Result checksum mismatch')
        ck(ps(folder/'c7_receipt.json.gz')==row['receipt_sha256'],'Receipt checksum mismatch')
        # Scientific data inspection is independent of the historical implementation's source digest.
        with gzip.open(folder/'result.json.gz','rb') as f: payload=json.load(f,object_pairs_hook=dup)
        with gzip.open(folder/'c7_receipt.json.gz','rb') as f: evidence=json.load(f,object_pairs_hook=dup)
        z=payload['fields'];record=evidence['fields'];receipt=record['receipt']['fields']
        if args.check_historical:verify_result(req,decode(payload))
        ck(record['observed_resource_sha']==ps(folder/'resources.json'),'Resource record checksum mismatch')
        ck(receipt['status']==z['status'],'Execution status mismatch')
        ck(record['graph'] is not None,'Missing execution-bound mathematical graph')
        ck(receipt['request_sha256']==sha(req),'Receipt input checksum mismatch')
        ck(receipt['result_sha256']==row['result_sha256'],'Receipt result checksum mismatch')
        ck(receipt['cpu_seconds']['$rational']==row['cpu_seconds'],'CPU time mismatch')
        ck(receipt['wall_seconds']['$rational']==row['wall_seconds'],'Wall time mismatch')
        ck(str(receipt['rss_kib'])==row['peak_rss_kib'],'Memory mismatch')
        if z['c6'] is not None:
            c=z['c6']['fields']
            for value,key in ((c['q0'],'q0'),(c['q1'],'q1'),(c['pe'],'error'),(c['gamma'],'coverage')):
                v=[value['fields'][i]['$rational'] for i in ('lo','hi')] if value is not None else ['', '']
                ck(v==[row['certified_'+key+'_lower'],row['certified_'+key+'_upper']],'Table numeric mismatch')
            for value,key in ((c['a_p'],'applicability'),(c['v_c'],'completion'),(c['v_p'],'diagnostic_verdict')):
                ck((value['value'] if value is not None else '')==row[key],'Table verdict mismatch')
    print(f"Archived data/result/receipt bindings verified: {len(rows)}; historical source proof recheck: {args.check_historical}")

if __name__=='__main__': main()
