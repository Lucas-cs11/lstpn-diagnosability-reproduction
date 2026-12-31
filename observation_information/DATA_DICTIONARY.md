# Observation-information experiment

The experiment evaluates the use of observable event order, completion duration, and their combination for probabilistic fault diagnosis, with exact or quantized completion times. Thirteen models yield 345 analytically evaluated configurations. Of these, 115 were executed by the certified verifier and 230 were not executed. In the executed subset, 52 verdicts were positive and 63 negative. The 230 analytic-only configurations must not be counted as verifier executions.

## Data and model files

- `analytic_configurations.csv`: all 345 configurations; exact reference values. The column `formal_execution` distinguishes executed and analytic-only cases.
- `formal_results.csv`: only the 115 actually executed configurations. All reported risk and coverage bounds are exact in this subset.
- `requests/`: the explicit model, task, distribution, observation, threshold, and computational budget specification for each configuration. `legacy_raw_b64` decodes to the UTF-8 mathematical input consumed by the solver; its digest is verified by the parser.
- `models/`: model topology and transitions as JSON; the corresponding request supplies the observation and task specification.
- `formal_results/<configuration_id>/`: original raw request, typed mathematical result and receipt, and resource measurement. Machine-internal schema vocabulary is retained to preserve the serialized proof identity. Historical execution metadata and process logs are not necessary to run the mathematical calculation and are not republished here.
- `solver/`: mathematical implementation and typed result serialization for these inputs.
- `analytic_reference.py`: separate exact rational convolution and risk calculation for all 345 configurations. It computes analytic reference values without calling the verifier.
- `verify_records.py`: checks the stored scientific values, raw request/result/receipt hashes and retained resource hash without invoking the solver. Full historical mathematical proof verification requires the immutable original implementation; the source-organized implementation instead generates and validates new certificates.

## Variables

`configuration_id` is the join key; `model_id` names the model. The observation feature is `word`, `time`, or `joint`. A missing `bin_width` indicates exact (unquantized) observations; a missing `bin_origin` indicates no time quantization. A bin with width h and origin o is the half-open interval [o+jh,o+(j+1)h). Negative indexes may occur for positive origins, without implying a negative completion time.

`posterior_error_threshold` is the posterior error threshold delta; `postcompletion_window` is the delay bound after first completion. `reference_q0` and `reference_q1` are the two class completion probabilities, `reference_applicability` is the probability applicability predicate, `reference_completion` is the bounded completion predicate, `reference_error` is the minimum expected classification error, `reference_coverage` is the mass on observations satisfying the posterior reliability threshold, and `reference_verdict` is the joint diagnostic requirement verdict. A scientific verdict of 1 is positive and 0 is negative. The formal results use lower and upper endpoints for certified probability, risk and coverage bounds, with exact data represented by equal endpoints. Empty fields indicate unavailable values, never zero.

`cpu_seconds` is the child-process CPU time; `wall_seconds` is elapsed time for that individual process. `peak_rss_kib` is maximum resident memory in KiB. `nodes` and `splits` count bounded verification operations. SHA-256 identifiers bind the corresponding serialized byte streams. Rational values are written as integer or numerator/denominator strings, using seconds for times. The execution status is a scientific outcome; a negative verdict is not an execution failure.

## Reproduction

Use Python 3.12 on Linux. From the module directory:

```bash
sha256sum -c SHA256SUMS
python3 -B analytic_reference.py
python3 -B verify_records.py
python3 -B reproduce_case.py obs-000 /tmp/observation-result.json.gz
```

The final command runs one input and writes a new typed result. Its elapsed time, receipt and environment are not expected to match archived execution metadata. The new result is independently verified against its current source identity and compared with the archived mathematical values, without creating an old execution receipt. 

Source organization changes comments and documentation and the optional historical-archive lookup, which requires a supplied archive and fails when it is absent. The explicitly supplied model calculations are unchanged. The original mathematical certificates, requests and execution receipts are retained byte-for-byte; their source hashes bind the historical version and cannot be verified under the organized source identity. To recheck those original mathematical certificates, use the original byte-identical solver with `HISTORICAL_SOLVER_DIR=/path/to/original/solver python3 -B verify_records.py --check-historical`. The organized source is the runnable reproduction version and generates new source-bound mathematical certificates. Existing machine-schema names are preserved for compatibility.
