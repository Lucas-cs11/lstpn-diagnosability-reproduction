from independent_c0c3 import *
from verify_r4.explicit_policy import wrap_explicit
import copy

def raw_net(transitions,*,completion,stop=(),B_c='5',H_psi='1',B_d='0',initial={'s':1},fault=('f',),done=('c',),places=('s','n','z','d')):
    q=dict(model=dict(places=list(places),initial=initial,transitions=transitions),
       task=dict(completion_markings=completion,completion_transitions=list(done),fault_transitions=list(fault),observation={'kind':'external_word_first_completion_time'}),
       domain=dict(B_c=B_c,B_d=B_d,H_psi=H_psi,horizon=str(F(B_c)+F(H_psi)+F(B_d)),k_bound=1,wire='e4-continuous/v2'),
       spec=dict(pi0='1/2',pi1='1/2',epsilon='1/5',delta='3/20',gamma='4/5'),
       budget=dict(max_nodes=96,max_depth=10,max_splits=96,wall_seconds='10',cpu_seconds='10'))
    raw=json.dumps(dict(request=q,observation_kind='Q1',b_d=B_d),sort_keys=True,separators=(',',':')).encode()
    return wrap_explicit(raw,legal_stop_markings=list(stop),completion_time_available=True,include_record_end_zero=True,termination_marks={k:None for k in ('z_c','z_e','z_d','z_h')})
def t(i,p,z,a=None,b=None,label=None):
    return dict(id=i,kind='immediate' if a is None else 'uniform',pre={p:1},post={z:1},delay=None if a is None else [str(a),str(b)],weight='1' if a is None else None,label=label)
# Two-way immediate class branch, then same completion transition.
tr=[t('f','s','n'),t('g','s','n'),t('c','n','z',1,2,label='done')]
r=raw_net(tr,completion=[{'z':1}])
n=Net(r)
boxes={k:dict(seq=[i,'c'],centers={'c@step1':'3/2'},radii={'c@step1':'1/4'},cls=k) for k,i in [('H0','g'),('H1','f')]}
result=n.qualify(boxes)
assert result['q0']==result['q1']==['1/4','3/4']
print('generic immediate competition positive class bounds pass',result['q0'])
# timed competitor is blocked by immediate priority; old graph ignoring policy includes a false deadlock
tr2=tr+[t('bad','s','d',0,1)]
n=Net(raw_net(tr2,completion=[{'z':1}]))
assert n.graph()[1]['paths']==2
print('immediate priority suppresses timed deadlock branch')
tests=[('reachable deadlock',raw_net(tr+[t('bad','s','d')],completion=[{'z':1}])),
       ('too small Bc',raw_net(tr,completion=[{'z':1}],B_c='1')),
       ('cycle',raw_net(tr+[t('loop','n','n')],completion=[{'z':1}])),
       ('legal stop',raw_net(tr,completion=[{'z':1}],stop=[{'n':1}])),
       ('positive Bd',raw_net(tr,completion=[{'z':1}],B_d='1'))]
for name,raw in tests:
    try:Net(raw).graph()
    except Unknown as e:print(name,'UNKNOWN',e)
    else:raise AssertionError('incorrect sufficient certification '+name)
