# Data dictionary

All probabilities, densities, time parameters and decision thresholds are represented as exact rational strings where appropriate. Time values are in seconds. Scientific model identifiers are shared across the tables; combine a model identifier with its observation configuration to identify a model-observation group.

| Field | Meaning |
|---|---|
| model_id | Parameterized manufacturing model identifier |
| fault_service_lower | Lower support endpoint of the fault-recovery service duration (upper endpoint 5 s) |
| fault_service_density | Uniform, decreasing linear, or two-level piecewise constant density |
| normal_branch_weight; fault_branch_weight | Immediate-choice weights defining model-induced class mass |
| observation | Continuous, half-second or one-second completion-time precision |
| class_mass_H0; class_mass_H1 | Probabilities of no in-window fault and in-window fault, respectively, under the model |
| pi0; pi1 | Independent decision prior probabilities |
| delta | Maximum posterior error for a reliable observation |
| epsilon | Upper limit on minimum average misclassification probability |
| gamma_threshold | Lower limit on reliable observation coverage |
| applicability | Whether both classes have positive probability and the diagnostic problem is applicable |
| completion_requirement | Whether the fault-completion requirement is satisfied |
| bayes_error | Minimum average misclassification probability under the specified priors |
| reliable_coverage | Mixture probability of observations with posterior error at most delta |
| verdict | Satisfaction (1) or failure (0) of the diagnostic specification |
| threshold_equality | Exact equality of at least one risk or coverage value to its decision threshold |

Joint measure records use the same class mass convention. Continuous cells store joint density polynomials by coefficient list in ascending powers of absolute completion time. Bins store joint probability mass in each half-open interval. The measure is the raw joint measure before conditioning on fault class and applying decision priors. Continuous endpoints here have zero probability mass; the benchmark has no completion-time atoms. Solver output includes the outer quantization bin beginning at 7 s, with zero mass in both classes. The analytical reference omits this empty bin.

Group execution measurements describe one model-observation group process each, with CPU and elapsed time in seconds and peak resident memory in KiB. Each group supports fifteen distinct prior/reliability-threshold valuations and 135 derived specifications, not 135 independent process executions. Operating-system and Python versions describe the execution environment; these measurements do not constitute a cross-platform timing comparison.
