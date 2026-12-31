# Probability-based task-completion diagnosis: parameterized benchmark

The benchmark consists of 189 parameter combinations of a common manufacturing-task model, evaluated with three completion-time observation configurations. The model branches into normal processing and fault recovery by weighted immediate choices. Independent processing and verification durations run concurrently; task completion occurs when both operations have finished.

The fault-recovery lower time bound varies from 3 to 4 s in steps of 0.05 s; its upper bound is 5 s. Three probability densities (uniform, decreasing linear, two-level piecewise constant) and three immediate-choice weight pairs (1:1, 2:1, 1:2) define the remaining parameter axes. The fault is unobservable and occurs at the initial immediate choice. The fault-occurrence window is 1 s, the allowed post-fault completion interval is 5 s, and the observation extension is 1 s, giving a 7 s physical horizon. Completion is defined by the first entry into the terminal task marking. Normal processing duration is uniform on [2,4] s and verification duration is uniform on [1,3] s. Observation uses continuous completion time, half-second bins or one-second bins, with origin zero. Quantized observations also include an empty outer bin beginning at the horizon; all probability mass is within the physical horizon. The diagnosis uses three independent class-prior choices, five reliability thresholds, three error limits and three coverage requirements. The decision priors are distinct from the model-implied branch probabilities.

There are 567 model-observation groups. One joint probability measure supports 15 risk evaluations (prior and reliability threshold combinations); each risk evaluation supports nine diagnostic specifications. The 76,545 verdicts are derived from 8,505 risk evaluations and 567 actual group executions, rather than 76,545 independent solver processes. Exact rational comparison includes 9,594 cases in which an error or coverage value equals its specified threshold. There are 56,625 negative and 19,920 positive verdicts; none is unresolved or nonapplicable within this benchmark.

## Files

- `models/parameter_grid.csv`: 189 model parameter combinations and scientific identifiers.
- `models/archived_group_inputs.json.gz`: preserved mathematical input content for all 567 model-observation groups. Each contains its common model, task, budget and observation fields and 135 decision specifications. Original execution identifiers and private administrative metadata are omitted; these scientific-format copies are not claimed to have the original byte digests.
- `data/model_observation_groups.csv`: model-observation group table, class masses and applicability/completion requirement.
- `data/analytic_joint_measures.jsonl.gz`: exact independently reconstructed joint densities (coefficients in ascending power of absolute completion time) or binned joint masses for all 567 groups.
- `data/producer_joint_measures.jsonl.gz`: scientific-format joint measure cells from all 567 archived group outputs. Densities and masses were checked against the independent analytical formulas.
- `data/group_execution_measurements.csv`: actual CPU, wall and resident-memory records for the same 567 archived group processes. CPU and wall values are exact recorded rational strings, seconds; memory is KiB. The table includes operating-system and Python versions. Total process CPU time is 1,605.618357 s.
- `data/risk_evaluations.csv.gz`: 8,505 risk evaluations, including Bayesian error and reliable coverage.
- `data/diagnostic_decisions.csv.gz`: all 76,545 derived specifications and verdicts. A value of 1 denotes satisfaction, 0 denotes failure, and threshold equality denotes equality of the exact error or coverage with the corresponding criterion.

## Independent numerical reproduction

From this directory, run:

```sh
sha256sum -c SHA256SUMS
python3 code/validate_inputs.py
python3 code/recompute.py
python3 code/validate_tables.py
```

For a one-group solver replay using the accompanying probabilistic core source, use:
```sh
python3 code/replay_group.py model-011 continuous --core ../probability-core
```
This invokes the solver once for the common model, evaluates its independently checked certificate, independently checks the fifteen risk evaluations and compares all 135 derived decisions against the numeric table. A replay generates a new evaluation; it does not reuse the original execution identity.

The standalone reference uses Python's exact rational arithmetic and does not call the candidate solver. For the model family, task completion time is the maximum of the service time and independent verification time. Its conditional distribution is the product of their cumulative distribution functions; the reference integrates the resulting piecewise linear densities exactly. Continuous risk and coverage use all roots of the linear density-comparison conditions; binned observations use exact bin masses. The code independently recomputes all 8,505 distinct risks and all 76,545 diagnostic verdicts, including threshold equality.

The analytical reference and recorded solver results cover the same 567 model-observation groups. The original group input, result index, process receipt and fifteen risk result bindings were checked before deriving the scientific tables. For the older historical request inventory, original envelopes were available for 76,059 requests and the remaining 486 mathematical requests were recovered from preserved semantic materials. The new group evaluations use the preserved complete mathematical request inventory; this does not retroactively certify missing older execution identities. This benchmark does not establish behavior on arbitrary topologies, distributions, or cyclic systems. Recorded runtimes are not a cross-machine speed comparison.
