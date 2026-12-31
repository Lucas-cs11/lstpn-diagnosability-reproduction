# Data and result variables

## Duration records

- `run_id`, `workpiece_id`: identifiers from the cited source. The workpiece identifier defines the two-run grouping used for splitting and resampling.
- `condition`, `location`: published assembly condition and side. These fields are grouping/annotation information, not classifier inputs.
- `condition_label`: 0 = normal, 1 = changed (the source's faulty scenario). Labels describe assembly conditions, not measured fault occurrence times.
- `controller_result`: the result field from the controller JSON.
- `total_duration_s`: controller-reported total duration, seconds.
- `finding_ticks`, `thread_forming_ticks`, `pre_tightening_ticks`, `tightening_ticks`: respective stage end minus start, in integer 0.0012 s ticks. Empty values denote unavailable stages.
- `score_status`: `OK` denotes an eligible duration record; `CONTROLLER_NON_OK` denotes a non-OK controller result; `INVALID_STAGE` denotes failure to obtain all eligible stage windows. All these records remain in the full-source denominator.

## Partitions

Fixed holdout: `partition` = train or test; `validation_fold` applies to eligible training records. Grouped nested evaluation: `outer_test_fold` identifies the sole outer test fold of each workpiece; `inner_fold_0`, `inner_fold_1`, `inner_fold_2` identify the corresponding inner validation fold when that workpiece belongs to the respective outer training set. A blank indicates membership in that outer test fold. Inner membership is defined by workpiece.

## Predictions and metrics

- `design`: fixed workpiece holdout or grouped nested evaluation.
- `outer_fold`: 0 for the fixed holdout; 0, 1 or 2 for the grouped design.
- `observation`: total duration or four stage durations.
- `method`: finite probability law or one of the six named reference methods.
- `training_changed_prior`: changed-class proportion estimated on the eligible outer training subset.
- `probability_empirical_prior`: predicted probability of the changed class with the estimated training prior.
- `probability_equal_prior`: probability after odds conversion to equal class priors.
- `normal_mass`, `changed_mass`: finite-law class-conditional observation probability masses. These fields are only applicable to the finite probability model. Conventional classifiers do not produce corresponding masses.
- `score_status`: score availability for the record. A probability is absent for non-scored records.
- `label_selection`: all records; remove the entire control condition (001); or remove only changed-labeled runs in that condition. The latter two analyses use the same stored predictions and do not reassign labels.
- `prior`: empirical or equal prior; the equal-prior evaluations use class-balanced weights within the respective evaluation cohorts.
- AUROC, BA, Brier, NLL: area under the ROC curve, balanced accuracy at probability threshold 0.5, Brier score, and negative log likelihood. NLL clips probabilities at \(10^{-15}\) only for evaluation. For the grouped design, the `weighted` row is the common-score-count-weighted mean of the three outer folds; `pooled` is the supplementary pooled out-of-fold result.
- `full_source` coverage counts all records in the evaluation cohort; `common_scored` (or `scored` for the fixed design) counts records with comparable scores. Requested coverage uses ceiling rounding. The threshold rows use confidence \(\max(p,1-p)\geq0.85\). Error counts are integers; the equal-prior weighted risk additionally accounts for class weights.
- Bootstrap intervals: 2,000 workpiece-paired resamples, conditional on the fitted models and split. Grouped resampling is stratified by frozen outer fold. Deltas are first method minus second; higher AUROC/BA or lower Brier/NLL/risk denotes better performance. The intervals are individual percentile intervals, not multiplicity-adjusted simultaneous confidence regions.
- Hyperparameter selection: parameter values are from the defined grid; validation rows report validation NLL when available. `ITERATION_LIMIT` denotes that the stationarity criterion was not satisfied before the fixed iteration limit. Incomplete settings do not compete in mean NLL selection.
