"""Reproduce one group using the accompanying probabilistic diagnostic core.

Input content is taken from the archived scientific request bundle. A new
execution does not reuse or claim the original proof or receipt identity.
"""
import argparse,csv,gzip,json,copy,sys
from pathlib import Path
from fractions import Fraction as F
ROOT=Path(__file__).resolve().parent.parent
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def main():
 p=argparse.ArgumentParser();p.add_argument('model_id');p.add_argument('observation',choices=['continuous','half_second','one_second']);p.add_argument('--core',required=True,help='location of the accompanied core source directory');a=p.parse_args()
 source=Path(a.core).resolve();sys.path[:0]=[str(source)]+[str(source/('r%d_tests'%i)) for i in (4,3,2,1)]
 from core.r4.entry import solve_subject_vnext
 from core.contracts import ExecutionStatus,Verdict
 from core.decide import evaluate_math
 from verify_r4.explicit_policy import wrap_explicit,parse_explicit
 from verify_r3.risk import evaluate_risk,verify_risk_result
 from verify_r4.c6 import verify_c6
 all_inputs=json.load(gzip.open(ROOT/'models'/'archived_group_inputs.json.gz','rt'));item=all_inputs[a.model_id+'-'+a.observation]
 policy=dict(legal_stop_markings=[],completion_time_available=True,include_record_end_zero=True,termination_marks={k:None for k in ('z_c','z_e','z_d','z_h')})
 def input_for(spec):
  x=copy.deepcopy(item['common']);x['request']['spec']=spec;return wrap_explicit(canonical(x),**policy)
 specs=item['specifications'];assert len(specs)==135
 raw=input_for(specs[0]);rep=parse_explicit(raw);result=solve_subject_vnext(raw)
 assert result.status is ExecutionStatus.CERTIFIED
 c=rep.contract;q=result.r1;m=result.r2;proj=result.projection
 left=c.budget.max_splits-q.support_tree.used_splits-q.mass_tree.used_splits
 r2cap=min(128,left//3);left-=m.used_splits;pc=min(256,left//2)
 assert verify_c6(rep.legacy_raw,q,m,proj,result.risk,result.c6,policy_attestation=result.attestation,
   explicit_wrapper=raw,source_postword=(proj.source_map is not None),expected_projection_splits=pc,
   expected_r2_splits=r2cap,expected_risk_splits=128,root_budget=128)
 projection=result.projection;ledger=result.r2.ledger;b=result.c6.budgets
 cap=min(128,rep.contract.budget.max_splits-b.support_splits-b.mass_splits-b.r2_splits-b.projection_splits)
 refs={}
 with gzip.open(ROOT/'data'/'diagnostic_decisions.csv.gz','rt') as f:
  for row in csv.DictReader(f):
   if row['model_id']==a.model_id and row['observation']==a.observation:
    refs[tuple(F(row[k]) for k in ('pi0','pi1','delta','epsilon','gamma_threshold'))]=row
 assert len(refs)==135
 risks={};done=0
 for spec in specs:
  s=parse_explicit(input_for(spec));c=s.contract;d=c.decision
  assert (c.model,c.task,c.observation,c.budget,s.declaration)==(rep.contract.model,rep.contract.task,rep.contract.observation,rep.contract.budget,rep.declaration)
  assert s.joint_key==rep.joint_key
  key=(d.pi0,d.pi1,d.delta)
  if key not in risks:
   rk=evaluate_risk(ledger.q0,ledger.q1,(d.pi0,d.pi1),d.delta,projection.cells,projection.atoms,projection.unresolved,max_splits=cap,root_budget=128)
   assert verify_risk_result(ledger.q0,ledger.q1,(d.pi0,d.pi1),d.delta,projection.cells,projection.atoms,projection.unresolved,rk,max_splits=cap,root_budget=128)
   risks[key]=rk
  rk=risks[key];out=evaluate_math(rk.applicability,result.c6.v_c,d.pi0,d.pi1,d.epsilon,d.gamma,rk.pe,rk.gamma)
  row=refs[key+(d.epsilon,d.gamma)]
  for v,n in [(rk.q0,'class_mass_H0'),(rk.q1,'class_mass_H1'),(rk.pe,'bayes_error'),(rk.gamma,'reliable_coverage')]:assert v.lo==v.hi==F(row[n])
  assert str(out.a_p.value)==row['applicability'] and str(out.v_c.value)==row['completion_requirement'] and str(out.v_p.value)==row['verdict'];done+=1
 assert len(risks)==15 and done==135
 print(json.dumps(dict(model_id=a.model_id,observation=a.observation,joint_measure_executions=1,risk_evaluations=len(risks),derived_decisions=done,exact_matches=done),sort_keys=True))
if __name__=='__main__':main()
