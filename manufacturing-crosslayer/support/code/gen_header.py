"""Translate the preserved neutral model to exact decisecond constants."""
from pathlib import Path
from fractions import Fraction as F
import json,sys
def header(path):
    d=json.loads(Path(path).read_bytes());P=d['places']; T=d['transitions']; S=d['spec']
    assert len(P)==21 and len(T)==17 and [t['id'] for t in T]==[f't{i}' for i in range(1,18)]
    assert d['semantics']['single_server'] and d['semantics']['strong_time'] and d['semantics']['immediate_priority']
    def tick(x):
        y=F(x)*10;assert y.denominator==1;return str(y.numerator)
    def arr(s):return '{'+','.join(map(str,s))+'}'
    def marks(m):return arr(m.get(p,0) for p in P)
    lines=[f'constexpr int NP={len(P)},NT={len(T)},L={S["L"]},H={tick(S["H_s"])};',
        'using M=std::array<int,NP>;',
        'const M initial='+marks(d['initial_marking'])+', target='+marks(S['completion'])+';',
        'struct Tr {M pre,post; int lo,hi; const char* word; bool fault,immediate;};','const Tr trans[NT]={']
    for t in T:
        lines.append('{'+','.join([marks(t['pre']),marks(t['post']),*(tick(x) for x in t['interval_s']),json.dumps(t['label'] or ''),str(int(t['id'] in S['Tf'])),str(int(t['law']['kind']=='immediate'))])+'},')
    lines.append('};')
    return '\n'.join(lines)+'\n'
if __name__=='__main__':Path(sys.argv[2]).write_text(header(sys.argv[1]))
