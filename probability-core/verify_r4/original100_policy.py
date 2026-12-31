"""Resolve the exact fixed original100 *corrected-pilot* task policy.

Original 76,545 execution-source binding is NOT certified. This module
independently joins archived raw, original artifacts, source snapshot and corrected
pilot execution records and establishes the observation-map policy under a
structurally terminal completion model. It invokes no probability solver.
"""
from pathlib import Path
from hashlib import sha256,sha1
from collections import deque,Counter
from fractions import Fraction as F
from functools import lru_cache
import tarfile,io,json,csv
from canonical_adapter import parse_raw
from core.contracts import bridge_legacy,ObsDimension,TimePrecision
from verify_r1.domain import PolicyResolution

ARCHIVE_SHA='f1e5dc5247cf23d292ffcc9559dd8abb6f2d9e312b221fe16641841c29d6408b'
SNAPSHOT_SHA='f6811167b40b9161d73aa927f49fa5af8f83f3120645ee5807873252960a01ba'
LEDGER_SHA='341ba97fbc90c086801eaed918f43ce0065d965619e78a067a21596428339dae'
SOURCE_COMMIT='7571304c67250097d8ce25c33e5276901bd2470e'
RULE_SHA={'continuous_v2.py':'bdaf43d623ac34c36943ccf6692e6c2eeb2348186f8c78ac1dc6250d604283a7',
          'subject_entry.py':'d9cef223b353d38b4edff0ab9834faf26790ad9d9f570650737c47db08a04f68'}
DEFAULT_ARCHIVE=Path(__file__).resolve().parents[1]/'historical-source-evidence/archived-original-probability-requests-and-source-evidence.tar.gz'
sha=lambda b:sha256(b).hexdigest()
def require(b,s):
    if not b:raise ValueError(s)
def canonical_json(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def csv_rows(b):return list(csv.DictReader(io.StringIO(b.decode())))
def sparse_mark(v):return tuple(sorted((p,n) for p,n in v.items() if n))
def structural_graph(r):
    initial=sparse_mark(r['model']['initial']); cm={sparse_mark(m) for m in r['task']['completion_markings']}; tc=set(r['task']['completion_transitions'])
    ts=r['model']['transitions'];K=r['domain']['k_bound'];nodes={initial};todo=deque([initial]);edges=[];deadlocks=[]; completion_out=[];rank_edges=[]
    require(initial not in cm,'initial completion unexpected')
    while todo:
        s=todo.popleft();d=dict(s);outs=[]
        for t in ts:
            if not all(d.get(p,0)>=k for p,k in t['pre'].items()):continue
            q=d.copy()
            for p,k in t['pre'].items():q[p]-=k
            for p,k in t['post'].items():q[p]=q.get(p,0)+k
            require(max(q.values(),default=0)<=K,'structural bound violated')
            dst=sparse_mark(q);outs.append(t['id']);e=(s,t['id'],dst);edges.append(e);rank_edges.append((s,dst))
            require(s in cm or (t['id'] in tc)==(dst in cm),'structural completion biconditional violation')
            if s in cm:completion_out.append(e)
            if dst not in nodes:
                require(len(nodes)<1024,'structural graph cap')
                nodes.add(dst);todo.append(dst)
        if not outs:deadlocks.append(s)
    require(cm<=nodes and not completion_out,'completion reachable, but not structurally terminal')
    require(set(deadlocks)<=cm,'structural noncompletion deadlock')
    # Directed closure graph must be acyclic; distinct mark order not assumed.
    indeg=dict.fromkeys(nodes,0);out={x:[] for x in nodes}
    for a,b in rank_edges:indeg[b]+=1;out[a].append(b)
    stack=deque(x for x,n in indeg.items() if not n);visited=0
    while stack:
        a=stack.popleft();visited+=1
        for b in out[a]:
            indeg[b]-=1
            if not indeg[b]:stack.append(b)
    require(visited==len(nodes),'structural cycles')
    return {'nodes':[dict(x) for x in sorted(nodes)],'edges':[[dict(a),t,dict(b)] for a,t,b in edges],
            'completion_markings':[dict(x) for x in sorted(cm)],'deadlocks':[dict(x) for x in sorted(deadlocks)],'completion_outgoing':[],'acyclic':True}

def _needed(n):
    return (n in ('SHA256SUMS','execution_ledger.csv','inputs/manifest.json','worker.py','freeze.py','source_identity_audit.csv',
                  'versions/pilot_candidate_7571304.tar.gz','recovered/pilot_runner.py','recovered/pilot_task_roster.csv')
            or n.startswith('inputs/PILOT-')
            or n.startswith('historical_git/')
            or (n.startswith('corrected/pilot/PILOT-') and n.endswith(('/candidate/receipt.json','/candidate/result.json'))))
class Original100Archive:
    def __init__(self,archive_path=DEFAULT_ARCHIVE):
        self.data=Path(archive_path).read_bytes()
        require(sha(self.data)==ARCHIVE_SHA,'untrusted source archive')
        members={}
        with tarfile.open(fileobj=io.BytesIO(self.data),mode='r:gz') as t:
            for m in t:
                n=m.name
                if m.isfile() and _needed(n):
                    require(n not in members,'duplicate archive member')
                    members[n]=t.extractfile(m).read()
        self.members=members; self.manifest={}
        for ln in members['SHA256SUMS'].decode().splitlines():
            if ln.strip():
                h,n=ln.split(maxsplit=1); n=n.strip().lstrip('*').removeprefix('./')
                require(n not in self.manifest,'duplicate manifest path');self.manifest[n]=h
        for n,v in members.items():
            if n!='SHA256SUMS':require(self.manifest.get(n)==sha(v),'archived member SHA mismatch '+n)
        require(sha(self.get('execution_ledger.csv'))==LEDGER_SHA,'ledger digest drift')
        self.ledger=csv_rows(self.get('execution_ledger.csv'));self.freeze=json.loads(self.get('inputs/manifest.json'))
        self.roster=csv_rows(self.get('recovered/pilot_task_roster.csv'))
        self.byraw={x['request_sha256']:x for x in self.freeze};self.bypilot={x['pilot_id']:x for x in self.roster}
        require(len(self.freeze)==len(self.byraw)==len(self.bypilot)==100,'original roster uniqueness')
        require(set(self.bypilot)=={x['pilot_id'] for x in self.freeze}=={'PILOT-%03d'%i for i in range(100)},'pilot IDs')
        self.source_snapshot=self.get('versions/pilot_candidate_7571304.tar.gz')
        require(sha(self.source_snapshot)==SNAPSHOT_SHA,'candidate snapshot mismatch')
        self.rules={}
        with tarfile.open(fileobj=io.BytesIO(self.source_snapshot),mode='r:gz') as t:
            for n in ('continuous_v2.py','subject_entry.py','quantized_observation.py'):
                b=t.extractfile('implementations/probability/'+n).read()
                if n in RULE_SHA:require(sha(b)==RULE_SHA[n],'candidate source mismatch '+n)
                self.rules[n]=b
        needles={
        'continuous_v2.py':[b"normal_termination_markings', []",b"record_leaf(s, 'first_completion', 'z_c')",b"record_leaf(s, 'normal_termination', 'z_e'",b"record_leaf(s, 'deadlock', 'z_d')",b"interval [tau_c, min{tau_c+B_d, horizon}].",b"visible labels of the post-completion events, in order",b"key = 'completion_time:unavailable'"],
        'subject_entry.py':[b"Q1(t)=t",b"Q2(t)=floor(2t)/2",b"Q3(t)=floor(t)",b"empty_word_exact",b"EXACT_CONSTANT_EMPTY_WORD",b"bins = observe_regions"],
        'quantized_observation.py':[b"Q2(t) = floor(2t)/2",b"Q3(t) = floor(t)",b"WIDTHS = {'Q2': F(1, 2), 'Q3': F(1)}",b"bins.append((count * width, None))",b"if lo <= point",b"def observe_regions"]
        }
        for k,ns in needles.items():
            for n in ns:require(n in self.rules[k],'missing source rule '+repr(n))
        wk=self.get('worker.py')
        require(b'from implementations.probability.subject_entry import solve_subject' in wk and b'result = solve_subject(**request)' in wk and b'versions/candidate' in wk,'incorrect worker route')
        self.historical_git=self._git()
    def get(self,p):return self.members[p]
    def _git(self):
        mp=json.loads(self.get('historical_git/object_to_source_map.json'))
        rows=csv_rows(self.get('source_identity_audit.csv'))
        require(len(rows)==len(mp)==6,'wrong historic commits')
        seen=set();records=[]
        for r in rows:
            oid=r['commit'];md=json.loads(self.get('historical_git/'+oid+'.json'));tree=json.loads(self.get(r['tree_metadata']))
            require(md['sha']==oid and oid in mp and not tree['truncated'],'git metadata mismatch')
            files={x['path']:x['sha'] for x in tree['files'] if x['type']=='blob'}
            require(files==mp[oid] and len(files)==int(r['recovered_files']),'git source mapping mismatch')
            for path,blob in files.items():
                b=self.get('historical_git/blobs/'+blob)
                require(sha1(b'blob '+str(len(b)).encode()+b'\x00'+b).hexdigest()==blob,'git blob content mismatch')
                seen.add(blob)
            require(r['execution_binding']=='EXECUTION_BINDING_PENDING','unexpected source status')
            records.append({'commit':oid,'recovered_file_count':len(files),'archived_execution_task_count':r['task_count'],'execution_binding':r['execution_binding']})
        return {'commit_metadata_count':len(records),'verified_unique_git_blobs':len(seen),'commit_records':records,
                'scope':'Archived git object content/index verified; original execution identity remains pending.'}
    def resolve(self,raw):
        require(type(raw) is bytes,'exact raw bytes required');h=sha(raw);require(h in self.byraw,'raw not exact member of frozen corrected cohort')
        m=self.byraw[h];pid=m['pilot_id'];p='inputs/'+pid+'/'
        require(self.get(p+'request.json')==raw,'stored raw differs')
        ro=self.bypilot[pid]
        for k,v in ro.items():require(m.get(k)==v,'frozen roster mismatch '+k)
        blobs={k:self.get(p+k+'.json') for k in ('model','observation','spec')}
        for k,field in [('model','net_sha256'),('observation','observation_sha256'),('spec','spec_sha256')]:
            require(sha(blobs[k])==m[field],'frozen original input artifact SHA mismatch')
        net,obs,spec=[json.loads(blobs[k]) for k in ('model','observation','spec')]
        w=json.loads(raw);r=w['request'];kind=w['observation_kind']
        require(set(w)=={'request','observation_kind','b_d'} and kind in ('Q1','Q2','Q3') and w['b_d']=='1','unexpected wrapper')
        require(kind==m['quantization']==obs['quantization'] and obs['config_id']==m['config_id'] and obs['net_id']==m['net_id'] and net['net_id']==m['net_id'] and spec['spec_id']==m['spec_id'],'frozen artifact identity mismatch')
        # Reimplement the archived input constructor: no old code execution.
        pn=net['pn']
        expected={'model':{'initial':pn['initial_marking'],'transitions':pn['transitions']},
                  'task':{**{k:pn['task'][k] for k in ('fault_transitions','completion_transitions','completion_markings')},'observation':{'kind':'completion_time_continuous'}},
                  'domain':{'wire':'e4-continuous/v2','k_bound':20,'horizon':'7','H_psi':'1','B_c':'5','B_d':'1'},
                  'spec':{k:spec[k] for k in ('pi0','pi1','epsilon','delta','gamma')},
                  'budget':{'max_nodes':10000,'max_depth':100,'max_splits':1000}}
        require(r==expected,'archived constructor replication mismatch')
        require(set(r['task'])=={'fault_transitions','completion_transitions','completion_markings','observation'} and 'normal_termination_markings' not in r['task'],'closed task schema')
        # The original observation artifact explicitly defines the map. No new
        # quantizer guessed from the label; corroborate its whole exact shape.
        definitions={'Q1':'identity(t) = t; continuous, no finite bin partition',
                     'Q2':'floor(2t)/2; half-unit half-open bins [k/2,(k+1)/2) with outer tail',
                     'Q3':'floor(t); unit half-open bins [k,k+1) with outer tail'}
        widths={'Q1':None,'Q2':'1/2','Q3':'1'}
        require(obs['definition']==definitions[kind] and obs.get('bin_width')==widths[kind] and obs['observable']['quantity']=='first completion time' and obs['observable']['transition'] in r['task']['completion_transitions'],'original observation rule mismatch')
        c=bridge_legacy(parse_raw(raw))
        require(c.source_raw_sha==h and c.observation.dimensions==(ObsDimension.TIME,) and c.task.B_d==F(1),'canonical legacy observation mismatch')
        if kind=='Q1':require(c.observation.precision is TimePrecision.EXACT and c.observation.origin is None and c.observation.width is None,'canonical Q1 mismatch')
        else:require(c.observation.precision is TimePrecision.QUANTIZED and c.observation.origin==0 and c.observation.width==F(widths[kind]),'canonical quantizer mismatch')
        graph=structural_graph(r)
        cr=[x for x in self.ledger if x['pilot_id']==pid and x['role']=='candidate']
        require(len(cr)==1,'candidate ledger record missing')
        z=cr[0]
        require(z['source_identity']==SOURCE_COMMIT and z['request_sha256']==h and z['task_id']==m['old_task_id'] and z['request']==p+'request.json' and z['exit']=='0' and z['status']=='OK','candidate ledger/source mismatch')
        for k in ('net_sha256','observation_sha256','spec_sha256'):require(z[k]==m[k],'candidate input artifact mismatch')
        rec=self.get(z['receipt_path']);jsb=self.get(z['result_path']);receipt=json.loads(rec);result=json.loads(jsb)
        require(receipt['pilot_id']==pid and receipt['role']=='candidate' and receipt['request_sha256']==h and receipt['exit']==0 and receipt['status']=='OK' and receipt['result_sha256']==z['result_sha256']==sha(jsb),'exact candidate receipt mismatch')
        require(str(receipt['pid'])==z['pid'],'candidate pid mismatch')
        e=result['evidence'];engine=e['engine'];j=engine['joint_window']
        require(e['observation_kind']==kind and e['b_d']=='1' and e['horizon']=='7','archived actual map mismatch')
        require(j['status']=='EXACT' and all(F(v)==0 for v in j['unresolved_mass'].values()) and F(engine['frontier_mass'])==0 and F(engine['leaf_mass'])==1,'archived actual observation incomplete')
        require(bool(j['leaves']) and all(x['status']=='EXACT' and F(x['unresolved_mass'])==0 and {v['word'] for v in x['words']}=={''} for x in j['leaves']),'post-completion words not constant empty')
        if kind!='Q1':
            o=e['observation']
            require(o['window_projection']=='EXACT_CONSTANT_EMPTY_WORD' and o['map']['kind']==kind and o['map']['width']==widths[kind] and F(o['total_joint_mass'])==1 and not o['atoms'] and not o['unresolved'],'actual quantized policy mismatch')
        scope='Corrected frozen original100 source policy: structurally terminal completion and archived constant-empty post word. No original 76,545 execution-source assertion and no current solver verdict.'
        details={'version':'r4-original100-policy-resolver/v1','policy_id':'corrected-frozen-original100/'+kind+'/v1',
                 'pilot_id':pid,'raw_sha256':h,'input_sha256':c.semantic_sha,'joint_key':c.joint_key,
                 'archive_sha256':ARCHIVE_SHA,'source_snapshot_sha256':SNAPSHOT_SHA,'ledger_sha256':LEDGER_SHA,'source_commit':SOURCE_COMMIT,
                 'historical_execution_request_sha256':m['historical_request_sha256'],'historical_execution_binding':'PENDING_NOT_SAME_AS_CORRECTED_PILOT',
                 'source_rule_sha256':{k:sha(v) for k,v in self.rules.items()},'worker_sha256':sha(self.get('worker.py')),
                 'archived_constructor_sha256':sha(self.get('recovered/pilot_runner.py')),
                 'model_artifact_sha256':m['net_sha256'],'observation_artifact_sha256':m['observation_sha256'],'spec_artifact_sha256':m['spec_sha256'],
                 'corrected_receipt_sha256':sha(rec),'corrected_result_sha256':sha(jsb),'corrected_attempt_id':z['attempt_id'],
                 'semantics':{'legal_stop_markings':[],'external_termination':'unavailable','completion_time_available':True,'termination_observable':False,'closed_record_endpoint':True,
                              'postcompletion_window':'[tau_c,min(tau_c+B_d,H_A)] closed; word structurally constant empty','precision':kind,
                              'time_map':definitions[kind],'bin_width':widths[kind],
                              'quantized_noncompletion':'archive does not claim a bin verdict for missing time; scope limited to reachable completed records'},
                 'structural_graph':graph,'scope':scope}
        return PolicyResolution(c.semantic_sha,h,details['policy_id'],(),'unavailable',kind+'_first_completion_time_empty_postword',canonical_json(details))

# If caller repeats many requests, cache only the immutable archive by its exact bytes
# (not path or mtime). Any mutated archive bytes are rejected on every call.
@lru_cache(maxsize=2)
def _immutable_archive(b):
    # Use selected source archive path; no other data allowed.
    return _archive_instances[b]

_archive_instances={}
def resolve_original100_policy(raw,archive_path=DEFAULT_ARCHIVE):
    path=Path(archive_path); data=path.read_bytes()
    require(sha(data)==ARCHIVE_SHA,'untrusted raw-source archive')
    if data not in _archive_instances:_archive_instances[data]=Original100Archive(path)
    return _archive_instances[data].resolve(raw)

def verify_original100_policy(raw,archive_path,resolution):
    try:return type(resolution) is PolicyResolution and resolution==resolve_original100_policy(raw,archive_path)
    except Exception:return False

def audit_all(archive_path=DEFAULT_ARCHIVE):
    a=Original100Archive(archive_path);rows=[]
    for m in sorted(a.freeze,key=lambda x:x['pilot_id']):
        raw=a.get('inputs/'+m['pilot_id']+'/request.json');pol=a.resolve(raw)
        rows.append({'pilot_id':m['pilot_id'],'raw_sha256':pol.source_raw_sha,'semantic_sha256':pol.contract_sha,
                     'policy_ref':pol.sha,'precision':pol.payload['semantics']['precision'],'corrected_source_commit':SOURCE_COMMIT,
                     'record_sha256':pol.payload['corrected_receipt_sha256'],'result_sha256':pol.payload['corrected_result_sha256'],
                     'graph_node_count':len(pol.payload['structural_graph']['nodes']),'graph_edge_count':len(pol.payload['structural_graph']['edges']),
                     'historical_execution_request_sha256':m['historical_request_sha256'],'source_execution_binding':'CORRECTED_PILOT_LEDGER_SOURCE_IDENTITY_NOT_OLD_HISTORICAL_EXECUTION'})
    return {'archive_sha256':ARCHIVE_SHA,'source_snapshot_sha256':SNAPSHOT_SHA,'execution_ledger_sha256':LEDGER_SHA,
            'count':len(rows),'precision_counts':dict(Counter(x['precision'] for x in rows)),'historical_raw_hash_differences':sum(x['raw_sha256']!=x['historical_execution_request_sha256'] for x in rows),
            'historical_git':a.historical_git,'rows':rows,'formal_solver_calls':0}
if __name__=='__main__':print(json.dumps(audit_all(),sort_keys=True,indent=2))
