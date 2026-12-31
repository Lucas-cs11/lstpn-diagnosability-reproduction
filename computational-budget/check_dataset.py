"""Check the scientific dataset and its exact original certificate identities."""
import argparse,base64,csv,gzip,hashlib,json,os,signal,sys
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
from analytic_reference import exact_truth,verdict

ROOT=Path(__file__).resolve().parent
def digest(data):return hashlib.sha256(data).hexdigest()
def sha(path):return hashlib.file_digest(path.open('rb'),'sha256').hexdigest()
def load(path):return json.loads(path.read_text())
def rows(path):return list(csv.DictReader(path.open()))
def rad(x):return F(x['$rational'])
def en(x):return x['value']
def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mathematical-certificate',action='append',default=[])
    parser.add_argument('--all-mathematical-certificates',action='store_true')
    args=parser.parse_args()
    data=rows(ROOT/'results.csv');ref={x['configuration_id']:x for x in rows(ROOT/'certificate-identities.csv')}
    assert len(data)==len(ref)==92
    intervals=rows(ROOT/'intervals-and-analytic-reference.csv');assert len(intervals)==368
    for x in data:
        name=x['configuration_id'];p=ROOT/'requests'/name;e=ROOT/'certificates'/name;r=ref[name]
        raw=(p/'diagnostic-request.json').read_bytes();wr=json.loads(raw);embedded=base64.b64decode(wr['legacy_raw_b64'],validate=True)
        assert digest(raw)==r['original_request_sha256'] and digest(embedded)==r['embedded_model_task_sha256']==wr['legacy_raw_sha256']
        assert embedded==(p/'model-task-and-parameters.json').read_bytes()
        req=json.loads(embedded)['request'];tr=exact_truth(x['model_family']);saved=load(p/'analytic-reference.json')
        assert (saved['class_0_probability'],saved['class_1_probability'],saved['diagnosis_applicable'],saved['fault_completion_valid'],saved['conditional_error'] or None,saved['reliable_coverage'] or None)==(*tr['q'],str(tr['a_p']),str(tr['v_c']),tr['pe'],tr['gamma'])
        v=verdict(tr,req['spec']);assert saved['probability_diagnosability']==('' if v is None else str(v))
        assert load(ROOT/'models'/(x['model_family']+'.json'))==req['model']
        for k,z in (('max_nodes','maximum_search_nodes'),('max_splits','maximum_subdivisions'),('max_depth','maximum_search_depth')):
            assert int(req['budget'][k])==int(x[z])
        for k,z in (('epsilon','error_threshold'),('delta','confidence_parameter'),('gamma','coverage_threshold'),('pi0','prior_class_0'),('pi1','prior_class_1')):
            assert F(req['spec'][k])==F(x[z])
        domain=req['domain']
        for k,z in (('H_psi','fault_occurrence_window_H_psi'),('B_c','completion_time_bound_B_c'),('B_d','observation_duration_B_d'),('horizon','physical_horizon'),('k_bound','marking_token_bound')):
            assert F(domain[k])==F(x[z])
        assert req['task']['observation']['kind']==x['observation_map']
        assert sha(e/'mathematical-result.json.gz')==r['original_result_sha256']
        assert sha(e/'execution-receipt.json.gz')==r['original_execution_receipt_sha256']
        assert sha(e/'resources.json')==r['original_resource_record_sha256']
        rec=json.load(gzip.open(e/'execution-receipt.json.gz','rt'))['fields'];receipt=rec['receipt']['fields'];res=load(e/'resources.json');env=load(e/'environment.json')
        assert receipt['request_sha256']==r['original_request_sha256'] and receipt['attempt_id']==r['attempt_identity']
        assert receipt['result_sha256']==r['original_result_sha256'] and receipt['source_sha256']==r['original_source_sha256']==env['original_source_manifest_sha256']
        assert rec['source_manifest_sha']==rec['environment_manifest_sha']==r['original_environment_record_sha256']==env['original_environment_record_sha256']
        assert receipt['environment_sha256']==env['original_environment_sha256']
        assert receipt['stdout_sha256']==sha(e/'stdout.txt') and receipt['stderr_sha256']==sha(e/'stderr.txt')
        assert rec['observed_resource_sha']==r['original_resource_record_sha256']
        assert F(x['cpu_seconds_exact'])==rad(receipt['cpu_seconds'])==F(res['cpu_total'])==F(res['cpu_user'])+F(res['cpu_system'])
        assert F(x['wall_seconds_exact'])==rad(receipt['wall_seconds'])==F(res['wall_seconds'])
        assert int(x['peak_rss_kib'])==receipt['rss_kib']==res['rss_kib']
        assert rad(rec['cpu_cap'])==F(x['cpu_limit_seconds'])==F(res['cpu_cap'])
        assert rad(rec['wall_cap'])==F(x['wall_limit_seconds'])==F(res['wall_cap'])
        assert (rec['graph'] is not None)==(x['certificate_scope']=='complete_certificate')
        assert en(receipt['status'])==x['execution_status']
        if x['outcome']=='diagnosable':assert v==1
        if x['outcome']=='not_diagnosable':assert v==0
        if x['outcome']=='not_applicable':assert v is None
    for x in intervals:
        if x['lower']:
            l,u,t=map(F,(x['lower'],x['upper'],x['analytical_reference']))
            assert l<=t<=u and F(x['width'])==u-l
        else:assert not x['upper'] and not x['width']
    idx={x['configuration_id']:x for x in data}
    pairs=rows(ROOT/'budget-pair-comparisons.csv');assert len(pairs)==121
    quantities=('class_0_probability','class_1_probability','conditional_error','reliable_coverage')
    for x in pairs:
        a,b=(idx[x[z]] for z in ('smaller_budget_configuration','larger_budget_configuration'))
        assert x['smaller_budget_outcome']==a['outcome'] and x['larger_budget_outcome']==b['outcome']
        assert F(x['smaller_budget'])<F(x['larger_budget'])
        for q in quantities:
            if not (a[q+'_lower'] and b[q+'_lower']):
                assert x[q+'_width_change']=='not_comparable';continue
            l,u=F(a[q+'_lower']),F(a[q+'_upper'])
            L,U=F(b[q+'_lower']),F(b[q+'_upper'])
            d=(U-L)-(u-l)
            assert F(x[q+'_width_difference_exact'])==d
            assert x[q+'_width_change']==('wider' if d>0 else 'narrower' if d<0 else 'equal')
            assert (x[q+'_new_interval_subset']=='True')==(l<=L<=U<=u)
    c=Counter(x['outcome'] for x in data)
    assert c=={'diagnosable':17,'not_diagnosable':8,'not_applicable':4,'undecided':21,'budget_incomplete':42}
    assert sum(bool(x['lower']) for x in intervals)==170
    print('92 scientific configurations:',dict(c))
    print('170 exact intervals contain analytical reference values; original receipt and resource identities agree.')
    targets=[x['configuration_id'] for x in data] if args.all_mathematical_certificates else args.mathematical_certificate
    if targets:
        core=Path(os.environ.get('LSTPN_CORE_ROOT',str(ROOT.parent/'probability-core')))
        sys.path.insert(0,str(core))
        from certificate_io import read
        from verify_probability_result import verify_result,expected_graph
        from core.r4.transport import canonical_bytes
        for name in targets:
            assert name in ref
            p=ROOT/'requests'/name;e=ROOT/'certificates'/name
            req=(p/'diagnostic-request.json').read_bytes()
            r=read(e/'mathematical-result.json.gz');rec=read(e/'execution-receipt.json.gz')
            assert canonical_bytes(r)==gzip.decompress((e/'mathematical-result.json.gz').read_bytes())
            assert canonical_bytes(rec)==gzip.decompress((e/'execution-receipt.json.gz').read_bytes())
            assert verify_result(req,r)
            assert rec.graph==expected_graph(r,rec)
            print(name,'represented mathematical scope verified',flush=True)
if __name__=='__main__':run()
