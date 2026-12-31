# Randomized temporal structure experiment

The experiment examines 30 controlled probabilistic timed Petri net models at three observation resolutions, giving 90 verifier executions. The models vary serial depth, independent parallel clocks, competition for a shared resource token, finite rework unrolling, explicit resource acquisition and release, or the number and coefficients of piecewise density intervals. The evaluated rework models are finite unrollings; they do not establish performance on arbitrary stochastic cyclic nets.

The verifier determines 72 of 90 diagnostic specifications and returns a resource-undetermined outcome for 18. Among the 72 determinate verdicts, 63 are negative and nine positive. The resource-undetermined outcomes are not false verdicts or operating-system failures. All 90 bounded completion predicates are positive.

## Data and model files

- `formal_results.csv`: the 90 actually executed configurations, with analytic reference intervals, numerical bounds, diagnostic verdicts and measured computation resources.
- `model_structure.csv`: structural quantities for the 30 model variants.
- `requests/`: explicit mathematical inputs. The field `legacy_raw_b64` decodes to the original UTF-8 mathematical request, including model, observation, specification and solver budget.
- `models/`: model topology and transition distributions as JSON.
- `formal_results/<configuration_id>/`: retained original request, typed mathematical result and receipt, and resource measurement. Machine-schema vocabulary is retained to preserve serialized proof identities. Original execution metadata and process logs are not necessary to run the mathematical calculations and are not republished here.
- `solver/`: mathematical implementation and typed result serialization for this experiment.
- `analytic_reference.py`: independent rational calculations of model laws, risk and coverage. It uses exact density integrals or strict rational interval bounds; it does not call the candidate verifier. The two resource-capacity models use branch isomorphism rather than computing individual observation-bin masses.
- `verify_records.py`: checks stored scientific values, raw request/result/receipt hashes and retained resource hash without calling the solver. Full historical mathematical proof verification requires the immutable original implementation. The source-organized implementation generates and validates new certificates.

## Variables

The model identifier combines `mechanism`, its parameter `level`, and `variant`. The three observation resolutions are continuous, half-second bins and one-second bins (half-open bins, origin zero). For serial depth, the level is the clock count in sequence. For parallel clocks and competition, the level is the number of clocks. For finite rework unrolling, it is the maximum number of allowed retries; for resource acquisition and release, it is the number of operations. In the piecewise density cases, it is the number of intervals of the chosen density.

`reference_kind` distinguishes an exact value from a rigorous nondegenerate analytic enclosure. Lower/upper endpoints are equal for exact values. The two class completion probabilities are q0 and q1. Error denotes minimum expected classification error, and coverage is the probability mass satisfying the required posterior error threshold. Applicability assesses whether probability diagnosis is defined; completion assesses bounded task completion. In the diagnostic verdict column, 1 is positive, 0 is negative, the symbol ⊥ denotes an unresolved value, and ∅ denotes an unavailable diagnostic verdict. There are 14 cases with unavailable verdict due to unresolved applicability and four with unresolved verdict despite established applicability. A missing metric is never zero. In particular, when applicability cannot be certified, risk and coverage may be unavailable. The distinction between formal verifier results and reference bounds is preserved.

`P`, `T`, and `A` count declared places, transitions, and arcs. Remaining model-structure columns count reachable markings, structural edges, active transitions, timed/immediate transitions, structurally complete histories, path/sample bounds, marking token bounds, enabled transitions and conflicting/nonconflicting pairs. Structural counts are untimed reachability quantities, not stochastic state-class counts.

`cpu_seconds` is child-process CPU time, `wall_seconds` is elapsed time for an individual process, `peak_rss_kib` is maximum resident memory, and `nodes` and `splits` count bounded operations. Summed process wall times are not parallel computing makespan. SHA-256 identifiers bind the stored request, result, and receipt bytes. Rational quantities use integer or numerator/denominator strings and seconds for time. Do not interpret different observation wires or model families as directly comparable performance measurements.

## Reproduction

Use Python 3.12 on Linux. From the module directory:

```bash
sha256sum -c SHA256SUMS
python3 -B analytic_reference.py
python3 -B verify_records.py
python3 -B reproduce_case.py parallel_clocks_1_same_continuous /tmp/structure-result.json.gz
```

The final command performs one fresh evaluation. Its execution metadata is not expected to match the old process records. The new mathematical proof is independently checked against the organized implementation and its numerical values are compared to the archived result.

Source organization changes comments and documentation and the optional historical-archive lookup, which requires a supplied archive and fails when it is absent. The explicitly supplied model calculations are unchanged. The original mathematical certificates, requests and execution receipts are retained byte-for-byte; their source hashes bind the historical version and cannot be verified under the organized source identity. To recheck those original mathematical certificates, use the original byte-identical solver with `HISTORICAL_SOLVER_DIR=/path/to/original/solver python3 -B verify_records.py --check-historical`. The organized source is the runnable reproduction version and generates new source-bound mathematical certificates. Existing machine-schema names are preserved for compatibility.
