# Manufacturing-cell logic and probability diagnosis

This module accompanies the manufacturing example in the study. It separates exact logical support, analytical probability bounds, and recorded executions of a structured probability solver.

## Data and model

The four models use the same two-workpiece manufacturing cell with recovery intervals [r,r+0.2] s: r=15.9, 36.4, 36.5 and 36.6. The released 21-place, 17-transition, 49-arc model is an independent reconstruction of the documented cell and was reconciled transition by transition with the recovered structural analysis source. The original machine-readable inputs and complete execution ledgers for the earlier four-configuration analysis were unavailable. These are new independent replications, not recovered original runs.

The two additional places enforce at most one slip and one rework; the immediate completion transition t17 consumes two completed workpieces. All positive-width timed laws are independent uniform draws when newly enabled. Persistent timers retain their earlier draw. Immediate transitions take priority; closed logical support includes feasible tied firing orders. The logical limits are L=14 and H=150 s. The probability task uses a first-fault window of 11 s, a fault-to-completion bound of 150 s, no post-completion recording, and an analysis horizon of 161 s. The primary observation is the joint observable word and exact continuous first-completion time.

The independent support ledgers are in `support/cases/`. Both methods recover 4,308 normal and 8,616 faulty first-completion firing histories for each configuration, with 108 words overall, 54 shared words and 907,146 same-word cross-class path pairs. `results.csv` reports the exact intersection classification. These are path-pair counts, not probabilities. A closed singleton intersection is a logical possibility, not an atom of a continuous distribution.

## Probability results

| r (s) | Disjoint pairs | Singleton pairs | Positive-width pairs | Certified Bayes-error interval | Certified coverage interval |
|---|---:|---:|---:|---|---|
| 15.9 |132267|10047|764832| [0, 1/2] | [0, 1] |
| 36.4 |907122|0|24| [0, 1/124157214720000000] | [62078607359999999/62078607360000000, 1] |
| 36.5 |907122|24|0| [0, 0] | [1, 1] |
| 36.6 |907146|0|0| [0, 0] | [1, 1] |

The independent mathematical positive-density witnesses for r=15.9 and 36.4 are in `support/proofs/r*_positive_density.json`. For equal priors their Bayes-error lower bound is approximately 1.51372e-244. It is strictly positive but far too small to suggest practical risk magnitude. **These lower bounds are separate analytical evidence, not lower bounds produced by the structured solver.** The structured solver reports lower bound zero for both configurations; at r=15.9 its interval is insufficient for a verdict. The exact zero conclusions for r=36.5 and 36.6 follow from complete timed support and atomlessness (or disjoint support), not numerical rounding. The two-class positive-mass boxes prove applicability, not necessarily exact class probabilities. The independent structural/race calculation gives q0=1/4 and q1=3/4 for this specific cell.

The structured probability solver conditions on exclusive prefixes whose class and word are fixed and whose remaining suffix has freshly enabled independent serial uniform delays. It uses exact rational convolution of their sum. The common-support event on any such prefix is contained in an interval union shifted by an enclosing prefix-time range. Unqualified suffixes receive the trivial bound one; path count is never substituted for probability. The conditionally weighted event bounds yield Bayes-error upper bounds and reliability-coverage lower bounds. At r=36.4, the common-support band is [86.2,86.3] s over six normal and four faulty histories; each qualified tail has eleven positive-width independent uniform timers. The direct n-simplex volume check gives conditional overlap mass upper bound 1/62078607360000000. With equal priors the error bound is half that value, not an estimated point probability. The earlier two-clock independent analytical upper bound (1/120 per class) is preserved separately in the analytic proof, not substituted for the eleven-clock execution result.

The method is a sufficient certified rule for finite, priority-aware acyclic marking graphs with bounded uniform laws, first completion, exact joint observations, no legal early stopping and no post-completion recording. It does not establish general exact high-dimensional probabilities or universal applicability to arbitrary cyclic nets, exponential or arbitrary densities, quantized observations or competing suffix timers.

## Files and reproduction

- `results.csv`, `summary.json`: actual four-configuration results and resource records. The same declared input (160,000 nodes/splits, 15 CPU seconds, 20 wall seconds) was given to the structured solver and the general-purpose reference solver. The general solver stopped at the CPU limit for all four, and the structured solver reached three determinate decisions. These are determination-coverage comparisons, not a runtime speedup ratio for completed runs.
- `support/`: reconstructed mathematical models, closed support path tables, independent analytical probability certificates, exact replay and arithmetic source. The support tables are a different evidence layer from the supervised solver output.
- `evaluations/`: original four explicit requests and resulting certificates, support data, independently generated support tables, exact recorded result and operating-system receipts; same-input reference attempts including earlier wall-limited attempts.
- `mechanism_controls/`: 13 small mathematical controls (5 determinate, 3 valid but unresolved, 5 outside sufficient-rule scope). `mechanism_summary.json` provides their statuses.
- `additional_attempts/`: earlier executions retained separately from the final four-configuration result, including their actual unresolved or resource status. These are not counted again in the results table.
- `lower_budget_reference/`: separate reference-solver attempts using the original 96-node/96-split requests in support/requests; not part of the paired 160,000-node comparison.
- `tail_solver/`, `independent/`: portable implementations and verification source; the general probability core is supplied by the repository's `probability-core/` module.
- `regression/`: 112 actual general-core route regression outputs and reference attempt hashes. The exact input identity is the `request_sha`, corresponding to the general probability module's frozen historical requests and 12 control requests. The 112 new result files match the reference result SHA-256; their attempt IDs are distinct. No additional execution is inferred from the comparison. `regression/cases/environment_summary.json` records the execution platform, dependency versions and resource ceilings together with the original environment and source-manifest digests. The historical file inventory is not distributed. The summary is a new representation, not the original byte stream, and cannot reconstruct the archived inventory hash. The archived receipts retain their original manifest identities, which are checked against this summary; the independent probability results remain unchanged.
- `artifact_provenance.csv`: each copied artifact's original-source digest, released-file digest and whether the evidence bytes are unchanged or a new anonymous representation. Original baseline command records contain machine-specific paths; only the command display was converted to portable names. Original mathematical results and source/receipt identities remain unchanged. The original source manifests identify the archived implementation, not the hygienic, portable source. New execution has its own source and environment identity. Technical field/rule names and identifiers inside recorded mathematical certificates are retained to preserve schema and digest compatibility.
- `technical_id_aliases.csv` maps legacy identifiers retained inside the four checksum-bound lower-budget reference receipts to descriptive aliases. These identifiers are protocol fields, not scientific labels.

Python 3.12, C++17 and the shared probability core are required for the complete solver; the exact table and recorded receipt checks below only require Python's standard library. To verify distributed scientific values without recomputing high-dimensional solutions, from this directory:

```sh
sha256sum -c SHA256SUMS
python -B verify_archive.py
python -B support/code/verify_positive_density.py
```

These check exact support counts and cross-file identities, the 17 final actual records and their resource conditions, the 112 regression result hashes, and strict positive-density certificates. For separate mathematical payload replay with the shared probability core:

```sh
export LSTPN_CORE_ROOT=/absolute/path/to/probability-core
python -B verify_recorded_math.py evaluations/r36.4
```

That reconstructs the mathematical payload and archived receipt graph from actual bytes, rather than asserting that the portable source has the original source digest. In the released sources, the environment variable locates the shared core, defaulting to the sibling `probability-core/` directory.

For recomputation, **copy the module to a separate working directory before using these commands**; they generate new result files and must not overwrite the distributed evidence. From the copy with the same core environment:

```sh
python -B support/code/verify_support_and_probability.py
python -B support/code/verify_overlap_risk.py
(cd tail_solver && python -B -m unittest -v test_support_mass.py)
python -B tail_solver/verify_corner_volume.py
for c in evaluations/r*; do
  g++ -O2 -std=c++17 -I"$c" tail_solver/enumerate.cpp -o "$c/enum"
  g++ -O2 -std=c++17 -I"$c" tail_solver/reference_enumerate.cpp -o "$c/ref"
done
python -B tail_solver/supervise.py evaluations/r15.9 evaluations/r36.4 evaluations/r36.5 evaluations/r36.6
python -B tail_solver/run_baseline.py
```

The supervised commands are resource-bounded. CPU and wall-time outcomes may vary by machine, especially for the unresolved configuration. A new limit-reached result is an actual nondefinitive result, not a failed scientific comparison or an excuse to replace archived observations.

