# Certified probability diagnosis

This implementation accepts a bounded labeled stochastic time Petri net, a task-completion condition, a declared observation policy, prior class probabilities, a classification-confidence parameter, error and coverage thresholds, and computational limits. It constructs symbolic firing regions, independently checks their support and partition properties, computes certified joint probability masses, constructs observation measures, evaluates strict error and coverage enclosures, and applies the mathematical decision rule.

## Execution and certificate checking

Python 3.11 or newer and the standard library suffice for the rational, finite-support requests included in the computational-budget study. Optional SymPy supports exact polynomial root isolation where available; an unavailable optional method does not justify a narrower bound.

Run one request:

```sh
python -B probability-core/solve_probability.py \
  computational-budget/requests/window-race-continuous-nominal-max-splits-16/diagnostic-request.json \
  result.json.gz
```

Use an isolated process with appropriate operating-system CPU, wall-clock and memory bounds. A solver result is mathematical evidence; actual supervised execution and its receipt are separate evidence.

Read any distributed explicit request and its mathematical certificate:

```sh
export PYTHONPATH="$PWD/probability-core"
python -B - <<'PY'
from pathlib import Path
from certificate_io import read
from verify_probability_result import verify_result
root = Path('computational-budget')
name = 'window-race-continuous-nominal-max-splits-16'
request = (root/'requests'/name/'diagnostic-request.json').read_bytes()
result = read(root/'certificates'/name/'mathematical-result.json.gz')
assert verify_result(request, result)
print(result.status.value)
PY
```

The immutable serialized requests and certificates refer to technical identifiers (including module names, request-wire strings and proof-rule identifiers). These are retained for exact decoding and replay. The two domain-checking source files are retained byte-for-byte because certificates explicitly bind their source hashes; renaming or rewriting those files would invalidate the proofs. The distributed source corresponds to the explicit-policy route. Source adapters for other archival request identities are retained for compatibility, but their original source archives are not required for, or part of, this study. Such requests are not silently assigned an observation policy. Legacy archive verification requires the exact archive bytes at the adapter’s descriptive archive path; a missing archive, mismatching SHA-256, or ambiguous manifest root prevents source-policy verification.

## Scope of evidence

C0–C6 denotes the mathematical chain from source input through firing, region partition, mass, observation projection, risk and decision. C7 denotes the separately measured supervised process and receipt. An incomplete certificate is never interpreted as a definite diagnostic result. The original resource limits and native intervals remain in the study's result tables.

Documentation-only changes produce a distinct distribution file manifest; original execution source identities are retained in the immutable receipts. Neither the anonymized environment view nor the distributed source manifest is represented as byte-identical to its original execution record.
