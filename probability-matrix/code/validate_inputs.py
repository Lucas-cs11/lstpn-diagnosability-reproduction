"""Validate mathematical input definitions independently against parameter grid."""
from fractions import Fraction as F
import csv,gzip,json,collections
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
def main():
 g={r['model_id']:r for r in csv.DictReader((ROOT/'models/parameter_grid.csv').open())}
 groups=json.load(gzip.open(ROOT/'models/archived_group_inputs.json.gz','rt'))
 observations={'continuous':'Q1','half_second':'Q2','one_second':'Q3'}
 expected_arcs=[({'p1':1},{'p2':1}),({'p1':1},{'p3':1}),({'p2':1},{'p4':1}),({'p3':1},{'p4':1}),({'p5':1},{'p6':1}),({'p4':1,'p6':1},{'p7':1})]
 assert len(g)==189 and len(groups)==567
 counts=collections.Counter();total=0
 for mid,r in g.items():
  a=F(r['fault_service_lower']);law=r['fault_service_density'];n=F(r['normal_branch_weight']);b=F(r['fault_branch_weight'])
  for obs,q in observations.items():
   item=groups[mid+'-'+obs];c=item['common'];req=c['request'];m=req['model'];ts=m['transitions'];assert len(ts)==6 and m['initial']=={'p1':1,'p5':1}
   assert [(t['pre'],t['post']) for t in ts]==expected_arcs
   assert [t['id'] for t in ts]==[f't{i}' for i in range(1,7)]
   assert [t['label'] for t in ts]==[None]*5+['c']
   assert ts[0]['kind']==ts[1]['kind']==ts[5]['kind']=='immediate'
   assert [F(ts[i]['weight']) for i in (0,1,5)]==[n,b,F(1)]
   assert ts[2]['kind']==ts[4]['kind']=='uniform' and list(map(F,ts[2]['delay']))==[F(2),F(4)] and list(map(F,ts[4]['delay']))==[F(1),F(3)]
   d=ts[3]['density'];assert list(map(F,d['support']))==[a,F(5)] and ts[3]['weight'] is None
   if law=='uniform':
    assert ts[3]['kind']==d['kind']=='uniform' and not d['pieces'] and list(map(F,ts[3]['delay']))==[a,F(5)]
   else:
    assert ts[3]['kind']==d['kind']=='piecewise_polynomial' and ts[3]['delay'] is None
    expected=[([a,F(5)],[10/(5-a)**2,-2/(5-a)**2])] if law=='decreasing_linear' else [([a,(a+5)/2],[F(3,2)/(5-a)]),([(a+5)/2,F(5)],[F(1,2)/(5-a)])]
    assert [(list(map(F,t['interval'])),list(map(F,t['coeffs']))) for t in d['pieces']]==expected
   dom=req['domain'];assert [F(dom[k]) for k in ('H_psi','B_c','B_d','horizon')]==[1,5,1,7] and int(dom['k_bound'])==20
   assert c['observation_kind']==q and F(c['b_d'])==1 and req['task']=={'completion_markings':[{'p7':1}],'completion_transitions':['t6'],'fault_transitions':['t2'],'observation':{'kind':'completion_time_continuous'}}
   specs=item['specifications'];seen={tuple(F(s[k]) for k in ('pi0','pi1','delta','epsilon','gamma')) for s in specs};assert len(seen)==len(specs)==135
   assert all(pi0+pi1==1 for pi0,pi1,de,e,ga in seen)
   counts[(law,obs)]+=1;total+=len(seen)
 assert total==76545
 print(json.dumps(dict(models=len(g),groups=len(groups),input_specifications=total),sort_keys=True))
if __name__=='__main__':main()
