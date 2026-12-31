"""Transport bindings only. Independent ledger/checker establishes mathematics.
C3,C4 typed proof ancestry; no C5-C7. Root frontier may have raw mass bound but
cannot fabricate C2 ancestry. All graph claims are qualification scope only.
"""
from core.contracts import (JointMeasureEnvelope,ObservationMeasure,CertifiedMeasure,MeasureKind,MeasureState,
    ProofNode,ProofGraph,Stage,evidence_sha)

def build_envelope(c,ledger,contributions):
    cells=[]
    for x in ledger.cells:
        key=evidence_sha(('r2-cell/v1',x.unit,x.class_id))
        cm=CertifiedMeasure(c.semantic_sha,key,key,MeasureKind.MASS,
              MeasureState.EXACT if x.bounds.lo==x.bounds.hi else MeasureState.INTERVAL,
              x.bounds,evidence_sha(('r2-cell-aggregate',x)), 'SUM_UNNORMALIZED_JOINT_MASS')
        cells.append(ObservationMeasure(x.unit,x.class_id,cm,None,x.source_region_ids))
    return JointMeasureEnvelope(c.semantic_sha,c.joint_key,ledger.q0,ledger.q1,tuple(cells),ledger.frontier_mass,
        ledger.frontier_refs,ledger.complete,evidence_sha(('r2-joint-envelope',ledger,contributions)))

def build_graph(tree,v,projections,contributions,ledger,finite):
    c=tree.contract
    root=ProofNode(c.semantic_sha,Stage.INPUT,'r2-bound-original-input/v1',(),evidence_sha((c,tree.policy,tree.run_key)))
    nodes=[root];parents={tree.root_id:root.id};partitions=dict(v.proof_payloads)
    c2ids=set()
    for ex in tree.expansions:
        old=tuple(dict.fromkeys((root.id,parents.get(ex.node_id,root.id))))
        f=ProofNode(c.semantic_sha,Stage.FIRING,'r1-independent-edge/v1',old,evidence_sha(ex.edges));nodes.append(f)
        part=partitions[ex.node_id]
        if part.status!='PASS':raise ValueError('unverified expanded parent')
        b=ProofNode(c.semantic_sha,Stage.PARTITION,'r1-independent-partition/v1',(f.id,),evidence_sha(part));nodes.append(b);c2ids.add(b.id)
        for edge in ex.edges:
            if edge.child_id is not None:parents[edge.child_id]=b.id
    byreg={}
    for x in contributions:byreg.setdefault(x.region_id,[]).append(x)
    massids=[]
    for pj in projections:
        parent=parents[pj.region_id]
        if parent not in c2ids:
            # Root computational frontier: no invented C1/C2 ancestor, no C3 node.
            if pj.region_id!=tree.root_id:raise ValueError('mass leaf lacks C2 ancestor')
            continue
        if pj.exact_cover is not None:
            z=ProofNode(c.semantic_sha,Stage.PARTITION,'r2-half-open-projection-cover/v1',(parent,),evidence_sha(pj));nodes.append(z);parent=z.id;c2ids.add(z.id)
        cm=[]
        for x in byreg[pj.region_id]:
            n=ProofNode(c.semantic_sha,Stage.MASS,'r2-independent-product-law-mass/v1',(parent,),evidence_sha(x));nodes.append(n);cm.append(n.id);massids.append(n.id)
        # C4 checks the finite observable partition and class assignment.
        if finite and any(x.category=='RESOLVED' for x in byreg[pj.region_id]):
            n=ProofNode(c.semantic_sha,Stage.PROJECTION,'r2-finite-observation-projection/v1',tuple(cm),evidence_sha((pj,tuple(byreg[pj.region_id]))));nodes.append(n)
    # Global bookkeeping binds every contribution, including the root frontier
    # if present. With no actual C3 ancestor leave graph at C0 (ledger retained).
    if finite and massids:
        nodes.append(ProofNode(c.semantic_sha,Stage.PROJECTION,'r2-joint-mass-ledger/v1',tuple(massids),evidence_sha(ledger)))
    return ProofGraph(c.semantic_sha,tuple(nodes))
