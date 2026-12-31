# Reproducing the experiments

The materials accompany a study of bounded task-completion diagnosability and probabilistic diagnostic risk in labeled stochastic time Petri nets. The mathematical experiments use first-completion observations. The industrial data experiment evaluates empirical assembly-condition identification; it does not establish formal diagnosability or identify the time of a physical fault.

## Repository contents

| Directory | Scientific purpose | Recorded scope |
| --- | --- | --- |
| `probability-core/` | Strict probability verification and mathematical certificate checking | Shared implementation and explicit request format |
| `probability-matrix/` | Exact measurements, risk evaluation and specification decisions for a parameterized manufacturing model | 189 parameter variants, 567 joint-measure evaluations, 8,505 risk evaluations, 76,545 verdicts |
| `manufacturing-crosslayer/` | Logical support, shared observation regions and probability bounds for a two-workpiece manufacturing cell | Four recovery intervals and independent exact support and probability calculations |
| `observation_information/` | Observable event order, completion time, joint observations and quantization | 345 analytical configurations, 115 executed |
| `computational-budget/` | Strict numerical enclosures and bounded computation | 92 configurations and 121 budget comparisons |
| `stochastic_structure/` | Influence of structure, resource competition, finite rework and random-delay densities | 30 models, 90 executions |
| `industrial_condition_identification/` | Total versus four-stage times, fair baseline comparison and grouped workpiece evaluation | 5,000 observations, 2,500 workpieces |

Each experiment supplies the mathematical or empirical inputs, recorded results, variable definitions and reproduction commands. Large collections of per-case proof records are compressed separately from the readable summary tables and source files. The archives reproduce the directory structure needed by each module's verification scripts. Extract them at the repository root without altering the source files.

## Requirements and execution

Use Python 3.12 on Linux for the probability experiments and follow the industrial module's package requirements for numerical optimization and classifier fits. The strict rational reference calculations use Python's standard library. Some polynomial calculations optionally use SymPy. The manufacturing support enumeration additionally uses a C++ compiler; see its module documentation.

First verify the repository files using `sha256sum -c SHA256SUMS`. The main result tables and source files can be browsed without extraction. To run the complete checks, extract the relevant archives from the repository root, for example `tar -xzf data-archives/manufacturing-crosslayer.tar.gz`. The other archives use the same command with their respective filenames; see `data-archives/INDEX.md`. From the indicated module directories, run the following independent checks before attempting any fresh solver evaluation.

```sh
(cd probability-matrix && python3 -B code/validate_inputs.py && python3 -B code/recompute.py && python3 -B code/validate_tables.py)
(cd computational-budget && python3 -B check_dataset.py)
(cd manufacturing-crosslayer && python3 -B verify_archive.py)
(cd observation_information && python3 -B analytic_reference.py && python3 -B verify_records.py)
(cd stochastic_structure && python3 -B analytic_reference.py && python3 -B verify_records.py)
```

To reproduce a specific mathematical computation using the distributed source, use the commands in the corresponding directory. A fresh run has a new runtime and source-bound certificate identity. It must not be treated as the original process record. Computational-budget results distinguish determinate positive and negative verdicts from inapplicability, mathematical uncertainty, and incomplete computation. A missing numerical value is not zero.

For industrial data, use the official publisher dataset or the supplied derived feature tables. The released grouped workpiece evaluation and fixed holdout evaluation have different test protocols and denominators. Follow the industrial experiment README to inspect the fixed predictions, regenerate the summary statistics, or repeat the fitting procedure.

