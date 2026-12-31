"""Canonical exact typed result transport. JSON lists in historical domain
payloads are intentionally retained; binary raw source lives separately."""
from dataclasses import fields,is_dataclass
from fractions import Fraction as F
from enum import Enum
from hashlib import sha256
import json,gzip
def jsonable(x):
    if type(x) is F:return {'$rational':str(x)}
    if isinstance(x,Enum):return {'$enum':type(x).__name__,'value':x.value}
    if is_dataclass(x):return {'$type':type(x).__name__,'fields':{f.name:jsonable(getattr(x,f.name)) for f in fields(x)}}
    if isinstance(x,(list,tuple)):return [jsonable(v) for v in x]
    if type(x) is dict:
        if not all(type(k) is str for k in x):raise TypeError('non-string transport key')
        return {k:jsonable(v) for k,v in x.items()}
    if x is None or type(x) in (str,int,bool):return x
    raise TypeError('non-exact transport type '+str(type(x)))
def canonical_bytes(o):
    return json.dumps(jsonable(o),sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
def proof_sha(o):return sha256(canonical_bytes(o)).hexdigest()
def compressed(o):return gzip.compress(canonical_bytes(o),mtime=0)
