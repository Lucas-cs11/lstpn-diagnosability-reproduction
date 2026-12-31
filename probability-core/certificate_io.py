"""Read exact typed probability-diagnosis certificates without invoking a solver."""
import dataclasses,enum,json,gzip
from dataclasses import dataclass
from fractions import Fraction as F
from core import contracts,decide
from core.r1 import semantics,entry as firing_entry
from verify_r1 import domain,exact_feasibility,partition_checker,concrete_replay,tree_checker,support
from core.r2 import contracts as mass_contracts,postword
from verify_r2 import exact_mass,mass_bounds,ledger,measure_checker,policy_corroboration
from core.r3 import projection,source_postword_types
from verify_r3 import exact_projection,rank_projection,density_bounds,risk
from core.r4 import entry as diagnosis_entry
from verify_r4 import c6,policy_attestation,explicit_policy
from core.contracts import ExecutionReceiptSchema,ProofGraph
MODULES=(contracts,semantics,domain,exact_feasibility,partition_checker,concrete_replay,tree_checker,support,mass_contracts,postword,exact_mass,mass_bounds,ledger,measure_checker,policy_corroboration,projection,source_postword_types,exact_projection,rank_projection,density_bounds,risk,diagnosis_entry,c6,policy_attestation,explicit_policy)
TYPES={x.__name__:x for m in MODULES for x in vars(m).values() if isinstance(x,type) and dataclasses.is_dataclass(x) and x.__module__==m.__name__}
TYPES['ReplayPolicy']=semantics.ReplayPolicy
TYPES['Qualification']=firing_entry.Qualification
TYPES['MathOutcome']=decide.MathOutcome
ENUMS={x.__name__:x for x in vars(contracts).values() if isinstance(x,type) and issubclass(x,enum.Enum) and x is not enum.Enum}
@dataclass(frozen=True)
class C7Record:
    receipt:ExecutionReceiptSchema
    case_id:str
    result_proof_sha:str|None
    graph:ProofGraph|None
    raw_underlying_sha:str|None
    wall_cap:F
    cpu_cap:F
    observed_resource_sha:str
    source_manifest_sha:str
    environment_manifest_sha:str
    scope:str='LOCAL_SUPERVISED_EXECUTION_C7'
TYPES['C7Record']=C7Record
def ck(b,m):
    if not b:raise ValueError(m)
def dupe(pairs):
    d={}
    for k,v in pairs:
        ck(k not in d,'duplicate JSON key');d[k]=v
    return d
def decode(x):
    if type(x) is list:return tuple(decode(v) for v in x)
    if type(x) is dict:
        if '$rational' in x:
            ck(set(x)=={'$rational'} and type(x['$rational']) is str,'invalid rational tag')
            v=F(x['$rational']);ck(str(v)==x['$rational'],'noncanonical exact rational');return v
        if '$enum' in x:
            ck(set(x)=={'$enum','value'} and x['$enum'] in ENUMS,'invalid enum tag')
            return ENUMS[x['$enum']](x['value'])
        if '$type' in x:
            ck(set(x)=={'$type','fields'} and x['$type'] in TYPES,'unknown typed payload: '+str(x.get('$type')))
            ty=TYPES[x['$type']];fs=x['fields'];ck(type(fs) is dict and set(fs)=={f.name for f in dataclasses.fields(ty)},'type field mismatch')
            return ty(**{k:(v if ty is domain.DomainAssessment and k=='payload' else decode(v)) for k,v in fs.items()})
        ck(not any(k.startswith('$') for k in x),'unexpected tag')
        return {k:decode(v) for k,v in x.items()}
    ck(x is None or type(x) in (str,int,bool),'nonexact JSON type');return x
def read(path):
    with gzip.open(path,'rb') as f:b=f.read(200_000_001)
    ck(len(b)<=200_000_000,'evidence size cap')
    return decode(json.loads(b,object_pairs_hook=dupe))
