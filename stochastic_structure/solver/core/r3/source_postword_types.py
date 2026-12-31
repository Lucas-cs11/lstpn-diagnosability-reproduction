"""Transport records shared by source observation producer/checker."""
from dataclasses import dataclass
from core.contracts import Affine,Class

@dataclass(frozen=True)
class SourceProjectionRow:
    region_id:str
    source_region_sha:str
    class_id:Class
    kind:str # AFFINE_TIME_WORD, MISSING_TIME, TIE_ZERO, UNRESOLVED
    first_completion:Affine|None
    word:tuple[str,...]|None
    completion_step_id:str|None
    post_steps:tuple[str,...]

@dataclass(frozen=True)
class SourceProjection:
    source_raw_sha:str
    input_sha256:str
    original_joint_key:str
    source_policy_ref:str
    source_joint_key:str
    r1_run_key:str
    r1_tree_sha256:str
    rows:tuple[SourceProjectionRow,...]
    complete:bool
    scope:str='SOURCE_POLICY_BOUND_CONTINUOUS_PROJECTION_MAP_ONLY'
    formal_solver_calls:int=0
