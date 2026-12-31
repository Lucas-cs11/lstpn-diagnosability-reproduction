"""Validate numerical-table structure and joint-measure consistency independently."""
from fractions import Fraction as F
from pathlib import Path
import csv,gzip,json
from recompute import conditional_pieces,integral,metrics
ROOT=Path(__file__).resolve().parent.parent
def readrows(name):
 p=ROOT/name
 with (gzip.open(p,'rt') if p.suffix=='.gz' else p.open()) as f:return list(csv.DictReader(f))
def check_cells(record,group):
 a=F(group['fault_service_lower']);law=group['fault_service_density'];pp=conditional_pieces(a,law)
 prior=[F(group['class_mass_H0']),F(group['class_mass_H1'])]
 cells=sorted(record['cells'],key=lambda c:F(c['lower']))
 total=[F(0),F(0)];end=F(0)
 def trim(x):
  x=list(x)
  while len(x)>1 and not x[-1]:x.pop()
  return x
 for cell in cells:
  l,r=F(cell['lower']),F(cell['upper']);assert end<=l<r;end=r
  if r>7:
   w=F(1,2) if record['observation']=='half_second' else F(1)
   assert record['observation']!='continuous' and l==7 and r==7+w
   assert F(cell['joint_mass_H0'])==F(cell['joint_mass_H1'])==0
   continue
  for i in (0,1):
   overlaps=[(max(l,b),min(r,e),[v*prior[i] for v in (x,y)[i]]) for b,e,x,y in pp if max(l,b)<min(r,e)]
   assert overlaps
   m=sum(integral(p,b,e) for b,e,p in overlaps)
   if record['observation']=='continuous':
    p=list(map(F,cell['joint_density_H'+str(i)]))
    assert all(trim(p)==trim(q) for _,_,q in overlaps)
    assert integral(p,l,r)==m
   else:
    w=F(1,2) if record['observation']=='half_second' else F(1)
    assert l%w==0 and r-l==w and F(cell['joint_mass_H'+str(i)])==m
   total[i]+=m
 assert total==prior
def check():
 groupkeys=('model_id','observation');riskkeys=groupkeys+('pi0','pi1','delta');deckeys=riskkeys+('epsilon','gamma_threshold')
 def index(rows,keys):
  x={tuple(r[k] for k in keys):r for r in rows};assert len(x)==len(rows);return x
 groups=index(readrows('data/model_observation_groups.csv'),groupkeys);assert len(groups)==567
 risks=index(readrows('data/risk_evaluations.csv.gz'),riskkeys);assert len(risks)==8505
 decisions=index(readrows('data/diagnostic_decisions.csv.gz'),deckeys);assert len(decisions)==76545
 for k,r in risks.items():
  g=groups[k[:2]]
  for a,b in g.items():assert r[a]==b,(k,a)
  assert (F(r['bayes_error']),F(r['reliable_coverage']))==metrics(F(g['fault_service_lower']),g['fault_service_density'],g['observation'],F(r['pi0']),F(r['delta']))
 for k,r in decisions.items():
  for a,b in risks[k[:5]].items():assert r[a]==b,(k,a)
 measure_sets={}
 for file in ('analytic_joint_measures.jsonl.gz','producer_joint_measures.jsonl.gz'):
  records=[json.loads(l) for l in gzip.open(ROOT/'data'/file,'rt')]
  by=index(records,groupkeys)
  for k,r in by.items():check_cells(r,groups[k])
  measure_sets[file]=set(by)
 assert measure_sets['analytic_joint_measures.jsonl.gz']==set(groups)
 actual=index(readrows('data/group_execution_measurements.csv'),groupkeys)
 assert measure_sets['producer_joint_measures.jsonl.gz']==set(actual)
 for k,r in actual.items():
  assert k in groups and int(r['risk_certificates'])==15 and int(r['derived_decisions'])==135 and int(r['exit_code'])==0
  assert F(r['process_cpu_seconds'])>=0 and F(r['wall_seconds'])>=0 and int(r['peak_resident_memory_KiB'])>=0
 print(json.dumps({'groups':len(groups),'risk_evaluations':len(risks),'decisions':len(decisions),'producer_group_records':len(actual)},sort_keys=True))
if __name__=='__main__':check()
