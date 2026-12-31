"""Recompute exact positive-density boxes independently of the tail bound."""
from pathlib import Path
from fractions import Fraction as F
import json
from source_preflight import witness_box
ROOT=Path(__file__).resolve().parents[1]
for r in ('15.9','36.4'):
    x=json.load((ROOT/'proofs'/f'r{r}_positive_density.json').open());lo=[];hi=[];dens=[]
    for path in x['paths']:
        b=witness_box(F(r),tuple(int(t[1:]) for t in path['path']),F(x['target']))
        assert {k:F(v) for k,v in path['sample_centers'].items()}==b['sample_centers']
        assert {k:F(v) for k,v in path['sample_radii'].items()}==b['sample_radii']
        assert tuple(map(F,path['band']))==tuple(b['band']) and F(path['joint_density_floor'])==b['joint_density_floor']
        lo.append(b['band'][0]);hi.append(b['band'][1]);dens.append(b['joint_density_floor'])
    band=max(lo),min(hi);assert band[0]<band[1] and band==tuple(map(F,x['common_band']))
    for q in x['positive_risk']:
        w=F(q['pi1']);bound=(band[1]-band[0])*min((1-w)*dens[0]/F(1,4),w*dens[1]/F(3,4))
        assert bound==F(q['Pe_lower']) and bound>0
    print(r,'strictly positive independent Bayes-risk lower bound verified')

