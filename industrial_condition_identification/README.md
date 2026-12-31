# Industrial screw-driving condition identification

This folder contains the data derivatives, fitted finite probability laws, predictions, evaluation tables, and executable reproduction code for two evaluations of screw-driving condition identification. The observations are controller-reported task completion duration or the four recorded stage durations. The response variable is the published assembly-condition label, not a time-stamped occurrence of a runtime fault. The results evaluate identification under the recorded conditions; they do not establish formal probabilistic diagnosability of a Petri net or performance under previously unseen industrial conditions.

## Data source

The source is West, Nikolai, and Deuse, Jochen (2025), *Industrial screw driving dataset collection: Time series data for process monitoring and anomaly detection*, version v1.2.3 [dataset], Zenodo, [DOI 10.5281/zenodo.16031381](https://doi.org/10.5281/zenodo.16031381), distributed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The exact file from the [versioned record](https://zenodo.org/records/16031381) is `s04_variations-in-assembly-conditions-2.zip` (SHA-256 `a85bb4593c8732159cf0e7b5c239594e06d86dcf68e7ee744641ee16cd025a77`). The raw controller archive is available from the cited dataset and is not duplicated here. The included duration records and assembly-condition labels are derived from this source; stage windows were converted to elapsed ticks and experimental splits, fitted models, and evaluation results were added. The source data license applies to the source-derived data; it does not determine the license for the implementation.

The dataset section contains 5,000 runs from 2,500 workpieces. Each workpiece has two screw-driving records. The original condition labels are retained. The four stage durations are computed from the first and last time values in each named stage, using the reported 0.0012 s tick. Controller-reported total duration is retained separately; it is not replaced by the sum of the four stage durations. An eligible observation has controller result `OK`, all four valid stages, and a valid total duration.

## Evaluation designs

- **Fixed workpiece holdout:** 2,500 training and 2,500 test records, with workpiece groups separated. There are 2,156 eligible training records and 2,147 common scored test records. The three inner validation folds belong to the training set.
- **Grouped nested evaluation:** three outer workpiece folds, each with three separate inner workpiece folds. The outer split is stratified by the recorded condition and groups workpieces before eligibility filtering. The 5,000 outer test records appear exactly once; 4,303 have common scores. All 25 evaluated conditions occur in each outer set. Thus, this evaluation concerns new workpieces under observed conditions, not held-out condition families.

Both designs compare the finite class-conditional probability model, logistic regression, random forest, histogram gradient boosting, Gaussian naive Bayes, CatBoost and a class-prior constant using the same two observation views. Training subsets alone determine the class prior, kernel dictionary, model parameters and preprocessing. Three-fold mean negative log likelihood selects hyperparameters; a parameter setting with an incomplete validation fold is not selected. A finite probability objective is optimized by weighted projected Armijo iterations with a 2,000-iteration limit and a projected-gradient residual threshold of \(10^{-6}\). These are first-order stationarity requirements, not a proof of global optimality. One grouped-validation setting failed to satisfy the stopping criterion; the finite probability final models were fitted using complete alternative settings from the specified grid. The corresponding validation outcome remains in `results/hyperparameter_selection.csv`.

The primary evaluation retains the original labels and the empirical prior learned in each training set. Two sensitivity analyses remove either all control-group records or only control-group records labeled changed. A separate equal-prior analysis uses odds conversion from the fitted training prior; it does not change the fitted models or infer a new prior from test labels. The equal-prior results weight the two true classes equally in the evaluation cohort. Observations without a probability retain their score status and are not counted as correct predictions.

## Files

| Path | Contents |
|---|---|
| `data/duration_records.csv` | Derived durations, source condition labels, workpiece identifiers, and eligibility status |
| `data/fixed_holdout_split.csv` | Fixed train/test design and inner-fold memberships |
| `data/grouped_nested_folds.csv` | Outer and inner workpiece fold memberships |
| `results/predictions.csv` | 105,000 method/view/run records, including non-scored observations |
| `results/hyperparameter_selection.csv` | Validation outcomes, mean negative log likelihood and selected parameter settings |
| `results/fixed_holdout_*.csv` | Fixed-holdout probability metrics, selective risks, calibration and paired intervals |
| `results/grouped_nested_*.csv` | Per-fold, weighted and pooled probability metrics; selective risks, acceptance distributions and paired intervals |
| `models/*.json` | Eight fitted finite probability laws with triangular kernels and rational class-conditional weights |
| `code/` | Source acquisition, feature derivation, finite-law implementation, model training, prediction and statistical reproduction |

See [DATA_DICTIONARY.md](DATA_DICTIONARY.md) for variable definitions.

## Reproduction

From this directory, use Python 3.12 with the package versions in `requirements.txt`.

```sh
python -m pip install -r requirements.txt
python code/replay_results.py
```

This entry point checks all prediction identities, prior conversion, finite-law predictions and the reported probability metrics. It does not require the raw controller file or train any model.

To regenerate the source duration table, obtain the source archive from the DOI above (or use the downloader):

```sh
python code/download_source.py
python code/extract_durations.py source/s04_variations-in-assembly-conditions-2.zip
```

The downloader verifies the exact archive SHA-256. If the Zenodo file service is inaccessible, obtain the named archive from the cited record manually and supply its path to `extract_durations.py`; the same archive and label checks apply.

To reproduce fixed-holdout statistics (including 2,000 paired workpiece bootstrap replicates):

```sh
python code/reproduce_holdout_statistics.py reproduced/fixed_holdout
```

To reproduce the grouped evaluation statistics and intervals:

```sh
python code/reproduce_grouped_statistics.py all_records empirical reproduced/grouped_primary
python code/reproduce_grouped_statistics.py exclude_control_group empirical reproduced/grouped_exclude_control
python code/reproduce_grouped_statistics.py exclude_changed_control_group empirical reproduced/grouped_exclude_changed_control
```

Replace `empirical` with `equal` and use a new output directory for the equal-prior counterparts. Grouped metrics are computed within each outer fold and weighted by its common scored count; pooled out-of-fold probabilities provide supplementary measures. Coverage targets use the ceiling of the requested fraction of the specified denominator within each fold, with confidence ties resolved by numeric run identifier. Grouped bootstrap resamples workpieces within each frozen outer fold. Fixed-threshold acceptance uses confidence at least 0.85 and is an empirical risk assessment, not a guarantee of a particular error rate.

Optional fitting of one observation model uses the same frozen grid and split rules:

```sh
python code/train_model.py --design grouped_nested --outer-fold 0 \
  --observation four_stage_duration --method finite_probability \
  --output reproduced/fitted_model --train
```

Omit `--train` to check the split without fitting. Training a finite probability model with thousands of observations is more computationally demanding than replaying its stored predictions. A reproduced iteration-limit result is preserved as incomplete rather than relabeled successful. Run all methods and observation views and all outer folds to reproduce the complete grouped model fitting study. Timing varies with hardware; the supplied score tables permit direct evaluation without repeating the fits.
