"""Independent direct n-simplex volume proof for extreme common-support tails.
Checks actual records, not hardcoded widths or target values.
"""
from pathlib import Path
from project import project
from support_mass import intersects
from fractions import Fraction as F
from math import factorial,prod
import json
P=Path(__file__).resolve().parent
d=P.parent/'evaluations/r36.4'
c,ls,cap,pe,g=project((d/'request.json').read_bytes(),d/'subject.csv',d/'reference.csv')
rows=[]
for x in ls:
    b=intersects((x.completion,),cap['common'].get(x.word,()))
    if not b:continue
    assert len(b)==1 and x.prefix is not None
    l,r=b[0];a,p=x.prefix
    low=sum(t[0] for t in x.tail);high=sum(t[1] for t in x.tail)
    widths=tuple(v-u for u,v in x.tail if v>u)
    # T in common band forces lower/upper tail event. For a corner cut
    # entirely contained within the uniform product box, volume is h^n/n!.
    h=max(F(0),min(r-a-low,high-(l-p)))
    assert h<=min(widths)
    u=h**len(widths)/(factorial(len(widths))*prod(widths))
    assert u==cap['upper'][x.class_id]
    rows.append(dict(class_id=x.class_id,tail_dims=len(widths),corner_leg=str(h),cap=str(u),word=x.word,path=x.path))
assert len(rows)==10
out=dict(records=rows,conditional_caps=list(map(str,cap['upper'])),risk=list(map(str,pe)),coverage=list(map(str,g)))
(P/'corner-volume-check.json').write_text(json.dumps(out,indent=2)+'\n')
print('10 fresh suffix corner volumes independently checked:',cap['upper'], 'risk',pe,'coverage',g)
