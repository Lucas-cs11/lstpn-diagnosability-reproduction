from pathlib import Path
import json
from supervise import supervise
from certify_math import verify
from copy import deepcopy
statuses=[]
for d in sorted((Path(__file__).resolve().parent.parent/'mechanism_controls').iterdir()):
    expected=json.loads((d/'expected.json').read_text())
    receipt,out=supervise(d,control=True)
    want=expected['status']
    if want=='FALLBACK':
        assert out and out.get('fallback') and receipt['proof_graph'] is None,(d.name,receipt,out)
    else:
        assert receipt['independent_math_readback'] and len(receipt['proof_graph'])==8,(d.name,receipt)
        assert out['decision']['v_p']==('1' if want=='YES' else '⊥'),(d.name,out['decision'])
        assert out['conditional_caps']['upper']==expected['caps'],(d.name,out['conditional_caps']['upper'])
        # Tamper claims one at a time; independent round trip must reject.
        for field,val in [('pe',['0','0'] if out['pe']!=['0','0'] else ['0','1']),('gamma',['0','0']),('support_sha','0'*64)]:
            tampered=deepcopy(out);tampered[field]=val
            if tampered!=out:assert not verify(d,tampered),('tampered field accepted',d.name,field)
        tampered=deepcopy(out);tampered['positive_boxes']['H0']['cls']='H1'
        assert not verify(d,tampered),('tampered class accepted',d.name)
        tampered=deepcopy(out);tampered['proof_graph'][4]['payload_sha']='f'*64
        assert not verify(d,tampered),('tampered C4 accepted',d.name)
    statuses.append(dict(case=d.name,want=want,status=receipt['status'],actual=out.get('decision') if out else None,c7=bool(receipt['proof_graph'])))
Path('mechanism_summary.json').write_text(json.dumps(statuses,indent=2)+'\n');print('all controls passed',len(statuses))
