# Computational budgets and strict probability-diagnosis bounds

Ten stochastic timed-net model families examine search budgets, numerical subdivision budgets, and decision thresholds. All 92 configurations use the declared first-completion task and observation policy in their submitted requests. Exact model, task, fault set, timing constraints, observation dimensions, priors, confidence parameter, and thresholds are provided for each configuration.

## Files

- `models/`: model topology, timed transitions, initial marking, and firing distributions.
- `requests/`: exact submitted request, its decoded model/task/specification, and the exact analytical reference values.
- `certificates/`: original typed mathematical result and supervised execution receipt, CPU and wall-clock measurements, logs, and resource limits. Search and integration counters are provided where formed. The environment view retains relevant platform, runtime, hardware and limits; private account attributes are omitted. Its original digest identifies the unmodified source record.
- `results.csv`: all 92 configurations, declared and measured resources, mathematical outcomes, class-probability bounds, conditional error bounds and reliable coverage bounds.
- `intervals-and-analytic-reference.csv`: exact rational intervals or blank (not formed), together with independent analytical reference values.
- `budget-pair-comparisons.csv`: 121 within-model comparisons of budgets, native interval width/nesting and exact observed CPU time.
- `certificate-identities.csv`: exact original request, mathematical result, supervised process receipt and source/environment identifiers.
- `analytic_reference.py`: independent analytical truth calculations.
- `check_dataset.py`: exact dataset, mathematical reference and execution identity checks, with optional independent certificate replay.

## Study design

The ten families are a race with a fault window; its zero-probability fault-window limit; maxima of two and three independent uniform clocks (continuous and half-unit temporal observations); maxima of two and four clocks; order statistics of four and five clocks; a fault-dependent search frontier with a satisfiable and an unsatisfiable completion bound; a serial sum of uniform delays; and two distinct observable words at the same completion time. For continuous observations, valid continuous-density calculations are required; a coarse time bin cannot be substituted as an exact continuous observation.

Fifty configurations vary one computational budget at five levels within each family. The remaining 42 use thresholds below, equal to, or above the analytical error/coverage value with the smallest and largest requested subdivision budgets. The priors are fixed at one half for each class. Resource limits refer to actual single executions.

The outcomes distinguish 17 diagnosable and 8 not-diagnosable configurations, 4 with undefined conditional diagnosis because a class probability is zero, 21 with valid mathematical evidence that does not determine the requested verdict, and 42 with incomplete budget-limited evidence. There are 170 valid numerical intervals retaining the analytical reference. A missing interval is not zero probability. A complete mathematical and execution certificate does not imply a conclusive verdict when strict bounds still straddle a threshold. In particular, the order-statistics four/five-clock configurations remain unresolved within the tested limits.

## Reproduce the data checks

From this directory, run:

```sh
python -B check_dataset.py
```

To independently check the mathematical content of a selected certificate, run:

```sh
python -B check_dataset.py --mathematical-certificate window-race-continuous-nominal-max-splits-16
```

The common probability implementation must be beside this directory as `probability-core/`, or specified through `LSTPN_CORE_ROOT`. Option `--all-mathematical-certificates` rechecks all 92 recorded mathematical results and their receipt graphs without invoking the solver; large proof replay can require substantial CPU and memory. The released environment view is descriptive; reconstituting its omitted identifiers is not required for mathematical verification. Original receipt byte digests and proof-rule identifiers remain unchanged, and the sanitized source/metadata are not represented as original runtime byte identities.

All inputs preserve their machine wire fields and proof-bound bytes. Human-facing filenames and result-table names identify mathematical families and actual budget values. The source-bound identifiers in typed records are compatibility values, not scientific variables.

Native intervals from independent bounded runs need not be nested. Among the 121 budget pairs, 37 permit comparison of each class-probability interval; 31 widths are equal, 3 smaller and 3 larger. Of 24 comparisons each for conditional error and reliable coverage, 13 and 12 widths respectively decrease, and the others remain equal. A conclusive decision is not the same as reduced interval width. The resource figures are one execution per configuration, not a repeated timing benchmark or a cross-platform speedup claim.
