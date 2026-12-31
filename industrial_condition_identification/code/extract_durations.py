"""Derive task duration and named-stage durations from the source controller traces."""
import argparse,csv,hashlib,io,json
from decimal import Decimal
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile
from download_source import SHA
LABEL_SHA='f56685c18f67a1aba464e460e0e74327a881d0f68fbfc779981bd1b4b62d2c2b'
NAMES=('Finding','Thread forming','Pre-tightening','Tightening 1.4')
KEYS=('finding_ticks','thread_forming_ticks','pre_tightening_ticks','tightening_ticks')
def derive(p):
 assert hashlib.sha256(p.read_bytes()).hexdigest()==SHA
 with ZipFile(p) as z:
  lab=z.read('labels.csv');assert hashlib.sha256(lab).hexdigest()==LABEL_SHA
  labels=sorted(csv.DictReader(io.StringIO(lab.decode('utf-8-sig'))),key=lambda r:int(r['run_id']))
  assert len(labels)==5000
  out=[]
  for r in labels:
   j=json.loads(z.read(f"json/{r['class_value']}/{r['file_name']}"),parse_float=Decimal)
   assert str(j['id code'])==r['workpiece_id'] and j['result']==r['workpiece_result']
   total=Decimal(str(j['total time']));assert total>=0 and total.is_finite() and total*10==(total*10).to_integral_value()
   found=defaultdict(list)
   for step in j['tightening steps']:
    if step.get('name') in NAMES:
     v=(step.get('graph') or {}).get('time values') or []
     if v:found[step['name']].append([Decimal(str(t)) for t in v])
   assert all(len(v)==1 for v in found.values())
   valid=len(j['tightening steps'])==4;dur=[]
   for name in NAMES:
    if not found.get(name):dur.append('');valid=False;continue
    ts=found[name][0];span=(ts[-1]-ts[0])/Decimal('.0012')
    assert span==span.to_integral_value();dur.append(int(span));valid&=len(ts)>=2 and span>=0
   status='CONTROLLER_NON_OK' if j['result']!='OK' else 'OK' if valid else 'INVALID_STAGE'
   out.append(dict(run_id=r['run_id'],workpiece_id=r['workpiece_id'],condition=r['class_value'],location=r['workpiece_location'],condition_label=int(r['scenario_condition']=='faulty'),controller_result=j['result'],score_status=status,total_duration_s=str(total),**dict(zip(KEYS,dur))))
 return out
def main():
 a=argparse.ArgumentParser();a.add_argument('archive',type=Path);a.add_argument('--output',type=Path,default=Path('derived_duration_records.csv'));a.add_argument('--compare',type=Path,default=Path(__file__).resolve().parent.parent/'data/duration_records.csv');args=a.parse_args();rows=derive(args.archive)
 ref=list(csv.DictReader(args.compare.open()));assert len(ref)==len(rows)
 for r,b in zip(rows,ref):
  for k,v in r.items():
   if k=='total_duration_s':assert Decimal(str(v))==Decimal(b[k])
   else:assert str(v)==b[k],(r['run_id'],k)
 with args.output.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 print('All 5000 derived records agree with the included duration dataset.')
if __name__=='__main__':main()
