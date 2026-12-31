"""canonical canonical input codec, strictly independent of any solver.
Syntactic acceptance is not a domain proof. Exact original bytes travel in
an evidence envelope; normalized content is derived and checked on every read.
"""
import base64
import hashlib
import json
import re
from dataclasses import dataclass
from fractions import Fraction as F
from math import comb
from typing import Any

VERSION='p1-canonical/v1'
ADAPTER='e4-wrapper/v1'
WIRES={'e4-continuous/v2','e4-affine-regions/v1'}
RAT=re.compile(r'[+-]?\d+(?:/[1-9]\d*|\.\d+)?\Z')

class InvalidInput(ValueError): pass
class UnsupportedCapability(ValueError): pass

def require(ok,msg):
    if not ok: raise InvalidInput(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def dumps(o): return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')
def pairs(xs):
    out={}
    for k,v in xs:
        require(k not in out,'duplicate key: '+k)
        out[k]=v
    return out
def no_float(x): raise InvalidInput('float forbidden: '+x)
def load(b):
    require(type(b) is bytes,'bytes required')
    try:
        return json.loads(b.decode('utf-8'),object_pairs_hook=pairs,parse_float=no_float,parse_constant=no_float)
    except (UnicodeError,json.JSONDecodeError) as e: raise InvalidInput('invalid JSON') from e
def shape(o,required,optional=(),name='object'):
    require(type(o) is dict,name+' must be an object')
    missing=set(required)-set(o); require(not missing,name+' missing '+repr(sorted(missing)))
    extra=set(o)-set(required)-set(optional)
    if extra: raise UnsupportedCapability(name+' unfamiliar fields '+repr(sorted(extra)))
def rat(x):
    require(type(x) is int or type(x) is str and RAT.fullmatch(x) is not None,'not exact rational: '+repr(x))
    try: return F(x)
    except (ValueError,ZeroDivisionError) as e: raise InvalidInput('invalid rational') from e
def rs(x): return str(rat(x))
def integer(x,lo=0):
    require(type(x) is int and x>=lo,'invalid integer: '+repr(x));return x
def token(x):
    require(type(x) is str and bool(x) and x.strip()==x,'invalid identifier');return x
def strings(x):
    require(type(x) is list,'identifier list required'); vals=[token(t) for t in x]
    require(len(vals)==len(set(vals)),'duplicate identifier');return sorted(vals)
def marking(x,arc=False):
    require(type(x) is dict,'marking/arc object required')
    out={token(p):integer(n,1 if arc else 0) for p,n in x.items()}
    return {p:n for p,n in sorted(out.items()) if n!=0}
def interval(x):
    require(type(x) is list and len(x)==2,'interval must be [lo,hi]')
    a,b=map(rat,x);require(0<=a<b,'support must be nonnegative and nondegenerate')
    return a,b
def integral(coeffs,a,b):
    return sum(c*(b**(i+1)-a**(i+1))/(i+1) for i,c in enumerate(coeffs))
def value(cs,x):return sum(c*x**i for i,c in enumerate(cs))
def nonneg_bound(cs,a,b):
    # Exact Bernstein enclosure of global-coordinate polynomial on a finite interval.
    n=len(cs)-1; scaled=[sum(cs[k]*comb(k,i)*a**(k-i)*(b-a)**i for k in range(i,n+1)) for i in range(n+1)]
    bern=[sum(scaled[i]*F(comb(j,i),comb(n,i)) for i in range(j+1)) for j in range(n+1)]
    return min(bern)>=0

def distribution(t,reasons):
    kind=t['kind']; delay=t['delay']; d=t.get('density')
    if kind=='immediate':
        require(delay is None and d is None and 'rate' not in t,'immediate transition cannot use a delay density')
        require(rat(t['weight'])>0,'immediate weight must be positive')
        return None
    require(t['weight'] is None,'timed transition cannot use immediate weight')
    if kind=='uniform':
        require('rate' not in t,'uniform cannot have rate')
        lo,hi=interval(delay)
        if d is not None:
            shape(d,('kind','support','pieces'),name='uniform density')
            require(d['kind']=='uniform' and interval(d['support'])==(lo,hi) and d['pieces']==[],'redundant uniform density mismatch')
        return {'kind':'uniform','support':[str(lo),str(hi)]}
    if kind=='piecewise_polynomial':
        require(delay is None and 'rate' not in t,'polynomial law has conflicting delay/rate')
        shape(d,('kind','support','pieces'),name='polynomial density')
        require(d['kind']=='piecewise_polynomial','density kind mismatch')
        lo,hi=interval(d['support']); cur=lo; mass=F(0); pp=[]
        require(type(d['pieces']) is list and d['pieces'],'empty polynomial pieces')
        for p in d['pieces']:
            shape(p,('interval','coeffs'),name='polynomial piece')
            a,b=interval(p['interval']);require(a==cur and b<=hi,'piece intervals must partition support')
            require(type(p['coeffs']) is list and p['coeffs'],'empty density coefficients')
            cs=list(map(rat,p['coeffs']))
            while len(cs)>1 and cs[-1]==0:cs.pop()
            require(any(c!=0 for c in cs),'zero density over positive-width segment contradicts exact support')
            require(value(cs,a)>=0 and value(cs,b)>=0 and value(cs,(a+b)/2)>=0,'negative density')
            if not nonneg_bound(cs,a,b):
                reasons.add('POLYNOMIAL_NONNEGATIVITY_PROOF_REQUIRED')
            mass+=integral(cs,a,b);cur=b
            pp.append({'interval':[str(a),str(b)],'coeffs':[str(z) for z in cs]})
        require(cur==hi and mass==1,'polynomial support/density normalization mismatch')
        return {'kind':'piecewise_polynomial','support':[str(lo),str(hi)],'coordinates':'absolute_delay','pieces':pp}
    if kind=='exponential':
        require(delay is None and d is None and 'rate' in t,'exponential requires explicit rate and real unbounded support')
        rate=rat(t['rate']);require(rate>0,'nonpositive exponential rate')
        return {'kind':'exponential','support':['0',None],'rate':str(rate)}
    raise UnsupportedCapability('unknown transition kind '+str(kind))

def normalize(raw):
    wrapper=load(raw)
    shape(wrapper,('request','observation_kind','b_d'),name='wrapper')
    r=wrapper['request'];shape(r,('model','task','domain','spec','budget'),name='request')
    m,t,d,s,b=(r[k] for k in ('model','task','domain','spec','budget'))
    shape(m,('initial','transitions'),('places',),name='model')
    shape(t,('completion_markings','completion_transitions','fault_transitions','observation'),('termination_policy',),name='task')
    shape(d,('B_c','B_d','H_psi','horizon','k_bound','wire'),name='domain')
    shape(s,('pi0','pi1','epsilon','delta','gamma'),name='decision')
    shape(b,('max_depth','max_nodes','max_splits'),('cpu_seconds','wall_seconds'),name='budget')
    wire=token(d['wire'])
    if wire not in WIRES:raise UnsupportedCapability('unsupported original wire '+wire)
    reasons={'DOMAIN_PROOF_REQUIRED'}
    require(type(m['transitions']) is list and m['transitions'],'empty transition set')
    trs=[]; places=set(); ids=set()
    initial=marking(m['initial'])
    for x in m['transitions']:
        shape(x,('id','kind','pre','post','delay','weight','label'),('density','rate','role'),name='transition')
        tid=token(x['id']);require(tid not in ids,'duplicate transition ID');ids.add(tid)
        pre=marking(x['pre'],True);post=marking(x['post'],True);places|=set(pre)|set(post)
        label=x['label'];require(label is None or type(label) is str and bool(label),'empty/invalid label')
        dis=distribution(x,reasons)
        tr={'id':tid,'kind':'immediate' if dis is None else 'timed','pre':pre,'post':post,'label':label,'weight':rs(x['weight']) if dis is None else None,'distribution':dis}
        if 'role' in x:
            require(type(x['role']) is str,'role must be string');tr['role']=x['role']
        trs.append(tr)
    if 'places' in m:
        explicit=set(strings(m['places'])); require(places<=explicit,'arc place not declared');places=explicit
    else:
        places|=set(initial)  # isolated initially marked place belongs to inferred net
    require(set(initial)<=places,'initial marking includes undeclared explicit place')
    require(places,'empty place set')
    faults=strings(t['fault_transitions']); completion=strings(t['completion_transitions'])
    require(set(faults+completion)<=ids,'task uses unknown transition')
    require(not any(x['id'] in faults and x['label'] is not None for x in trs),'observable fault forbidden')
    require(type(t['completion_markings']) is list and t['completion_markings'],'completion marking set empty')
    final=[marking(x) for x in t['completion_markings']]
    require(all(set(x)<=places for x in final),'completion marking references unknown place')
    require(len({dumps(x) for x in final})==len(final),'duplicate completion marking')
    require(initial not in final,'initial completion excluded by probability theory contract')
    h,bc,bd,ha=(rat(d[k]) for k in ('H_psi','B_c','B_d','horizon'))
    require(h>=0 and bc>0 and bd>=0 and ha==h+bc+bd,'invalid physical bounds')
    require(rat(wrapper['b_d'])==bd,'outer b_d contradicts domain B_d')
    term=t.get('termination_policy')
    if term is not None:
        # No verified legacy wire defines this optional field; fail explicitly.
        raise UnsupportedCapability('explicit termination policy is not defined on current legacy adapter')
    reasons.add('LEGAL_TERMINATION_POLICY_NOT_ENCODED_ON_LEGACY_WIRE')
    obs=t['observation'];shape(obs,('kind',),('quant_origin','quant_width','termination_observable'),name='observation')
    k=obs['kind'];prec=wrapper['observation_kind']
    if k not in ('completion_time_continuous','external_word_first_completion_time'):raise UnsupportedCapability('unsupported observation kind '+str(k))
    if prec not in ('Q1','Q2','Q3','QX'):raise UnsupportedCapability('unsupported precision '+str(prec))
    if prec=='QX':
        require('quant_origin' in obs and obs['quant_origin'] is not None and 'quant_width' in obs and obs['quant_width'] is not None,'QX requires explicit rational origin and width')
        origin=rs(obs['quant_origin']);width=rs(obs['quant_width'])
        require(rat(width)>0,'QX width must be positive')
    else:
        origin=None if prec=='Q1' else '0';width={'Q1':None,'Q2':'1/2','Q3':'1'}[prec]
        for key,expected in [('quant_origin',origin),('quant_width',width)]:
            if key in obs:
                actual=None if obs[key] is None else rs(obs[key])
                require(actual==expected,'precision/quantizer contradiction: '+key)
    visible=None
    if 'termination_observable' in obs:raise UnsupportedCapability('legacy termination observation field not certified')
    dec={z:rs(s[z]) for z in ('pi0','pi1','epsilon','delta','gamma')}
    require(rat(dec['pi0'])>0 and rat(dec['pi1'])>0 and rat(dec['pi0'])+rat(dec['pi1'])==1,'invalid priors')
    require(0<=rat(dec['epsilon'])<=1 and 0<rat(dec['delta'])<F(1,2) and 0<=rat(dec['gamma'])<=1,'invalid thresholds')
    budget={z:integer(b[z],0 if z=='max_splits' else 1) for z in ('max_nodes','max_splits','max_depth')}
    for z in ('cpu_seconds','wall_seconds'):
        if z in b:
            require(b[z] is None or rat(b[z])>0,'nonpositive budget duration');budget[z]=None if b[z] is None else rs(b[z])
    normalized={'model':{'places':sorted(places),'initial':initial,'transitions':sorted(trs,key=lambda x:x['id'])},
                'task':{'H_psi':str(h),'B_c':str(bc),'B_d':str(bd),'horizon':str(ha),'k_bound':integer(d['k_bound'],1),'fault_transitions':faults,'completion_transitions':completion,'completion_markings':sorted(final,key=dumps),'termination_policy':None},
                'observation':{'kind':k,'precision':prec,'quant_origin':origin,'quant_width':width,'dimensions':['time'] if k=='completion_time_continuous' else ['word','time'],'termination_observable':visible},
                'decision':dec,'budget':budget}
    return normalized,wire,tuple(sorted(reasons))

@dataclass(frozen=True)
class CanonicalInput:
    _raw:bytes
    _normalized_bytes:bytes
    source_wire:str
    reasons:tuple
    @property
    def adapter_id(self):return ADAPTER
    @property
    def normalized(self):return load(self._normalized_bytes)
    @property
    def raw_sha256(self):return sha(self._raw)
    @property
    def validation_status(self):
        return 'DOMAIN_UNPROVEN'
    @property
    def semantic_sha256(self):return sha(dumps([VERSION,self.normalized]))
    def section_hash(self,name):return sha(dumps([VERSION,name,self.normalized[name]]))
    @property
    def model_hash(self):return self.section_hash('model')
    @property
    def task_hash(self):return self.section_hash('task')
    @property
    def observation_hash(self):return self.section_hash('observation')
    @property
    def decision_hash(self):return self.section_hash('decision')
    @property
    def budget_hash(self):return self.section_hash('budget')
    @property
    def joint_key(self):
        x=self.normalized
        return sha(dumps([VERSION,x['model'],x['task'],x['observation']]))
    def restore_raw(self):return self._raw
    def to_bytes(self):
        return dumps({'version':VERSION,'adapter_id':ADAPTER,'source_wire':self.source_wire,'raw_b64':base64.b64encode(self._raw).decode(),'raw_sha256':self.raw_sha256,'normalized':self.normalized,'semantic_sha256':self.semantic_sha256,'joint_key':self.joint_key,'validation_status':self.validation_status,'reasons':list(self.reasons)})

def parse_raw(raw:bytes)->CanonicalInput:
    n,w,reasons=normalize(raw)
    return CanonicalInput(raw,dumps(n),w,reasons)

def parse_canonical(data:bytes)->CanonicalInput:
    e=load(data)
    shape(e,('version','adapter_id','source_wire','raw_b64','raw_sha256','normalized','semantic_sha256','joint_key','validation_status','reasons'),name='canonical evidence envelope')
    require(e['version']==VERSION and e['adapter_id']==ADAPTER,'unsupported envelope version')
    try:raw=base64.b64decode(e['raw_b64'],validate=True)
    except Exception as ex:raise InvalidInput('invalid raw payload') from ex
    a=parse_raw(raw)
    require(load(a.to_bytes())==e,'canonical content does not match independently rederived original request')
    require(a.to_bytes()==data,'canonical envelope is not canonically encoded')
    return a
