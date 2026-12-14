# Verify measurements and control coverage

Run `trust doctor` from the project root before the first CI check. It reads declarations, evidence and Git ignore rules without importing project tests or launching producers. It reports missing test mappings, legacy evidence, generated text, unpinned inventories, policy migration issues and reliance on producer scores. Errors return exit code 1. Recommendations also return 1 with `trust doctor --strict`. The ordinary check can still fail when it runs the tests.

## Select and bind tests

For tests that import through a public API, select the files directly.

```sh
trust add classifier.py --tests tests/test_unit.py --tests tests/test_classifier.py --collect-unittest
```

Each `--tests` selects one Python file under `tests/`. Providing any files replaces automatic matching. For pytest use `--runner pytest` instead of `--collect-unittest`. Collection can import project code. Review the generated IDs before activation.

An enforced control can now specify a nonempty `test_ids` list. Each ID must occur in `evaluation.suite.test_ids` and pass in the current invocation. Each Python test file cited as evidence must be in `implementation.tests` and have a matching required ID. With explicit IDs, each cited test file must match at least one of them. Without explicit IDs, T.R.U.S.T. uses required IDs from the cited modules. Use the runner's actual module names, including the unittest discovery root. A custom loader that reports IDs from another module should cite that module. See the [router controls](../components/support-ticket-router/trust.yaml).

The JSON report lists `control_tests`, `control_outcomes` and `control_bindings`. Each binding is `explicit`, `inferred` from a test file or `artifact_only`. Use `trust check --require-explicit-controls` to reject inferred bindings for high and critical consequence tiers. The coverage report counts all three kinds.

Prefer inline IDs. If an archived run pins a manifest, a sibling [control-tests.json](../components/support-ticket-triage/control-tests.json) can map enforced control paths to required IDs for the saved suite. Inline IDs and a separate entry for the same control conflict. Review and commit this file alongside the manifest. The verifier checks it for changes during test execution. It leaves the archived generation contract intact.

A document or source reference by itself is a file check. It has no test outcome. Reviewers still decide whether the assertions demonstrate the claimed behavior.

The saved suite must include the source of each required test in its fingerprint. Include supporting modules and pytest configuration in `implementation.dependencies`. Preflight follows static Python imports, parent `conftest.py` files and applicable pytest settings. Add these to protocol `inputs` when specific to a profile. `--collect` checks fixture resolution without running fixture bodies. Dynamic imports, plugins, runtime fixture lookups and environment state still need a real test run.

Each reference component runs its own filtered unittest command. A shared result can use `component_commands` keyed by component in place of `command`. A sibling [saved-suite.json](../components/support-ticket-triage/saved-suite.json) may extend a pinned manifest's saved tests and supply the corresponding command. The saved fingerprint includes this file and the added tests. All original required IDs remain mandatory. Evaluation profiles keep their own commands. Review command changes as executable code.

## Save a measurement contract

For a new evaluation, record result format 1.2. Give each metric a `method` describing the calculation. If omitted, the method defaults to `required_tests`, with the implementation identified by the required IDs and fingerprinted files. Populate these fields in the evaluation script alongside the newly computed values.

```python
from pathlib import Path
from trustlib.evidence import measurement_contracts, subject_fingerprint

root = Path.cwd()
component = manifest["component"]
result["schema_version"] = "1.2"
result.setdefault("measurements", {})[component] = measurement_contracts(manifest, root)
result.setdefault("subject_fingerprints", {})[component] = subject_fingerprint(manifest, root)
```

Each entry records the result key, population, unit, method and credited tests. Two rules can compare the same result with different thresholds. They must agree on the unit, population, calculation, suite, observed value, cohort and credited tests. A changed unit or population invalidates the saved contract even if the value still satisfies the threshold. A shared result needs entries for every component. See the [micrograd writer](../case-studies/external/micrograd/overlay/evaluation.py).

For a slice, include a distinct population, a separate result key and a cohort declaration like the one below.

```json
{
  "id": "router-boundaries-v1",
  "path": "evals/router-boundaries.json"
}
```

Place this object in `evaluation.slices[i].cohort`. Use a nonempty JSON array or JSON Lines file with unique string IDs or objects containing a string `id`. The [example membership file](../evals/router-boundaries.json) identifies four cases in the declared test suite. The result stores the cohort ID, path, count and SHA-256. The file also enters the subject fingerprint. If the file contains only IDs, declare the underlying data separately. Two slices cannot use the same set of IDs. A slice cannot reuse the suite population or a blocking metric's result key. The evaluation script and tests remain responsible for selecting the right cases.

Older 1.1 results remain readable with `measurement_binding: legacy`. The verifier cannot recover a missing historical unit or slice definition. Use `trust check --require-measurements` after migration to require format 1.2. The report's `measurement_binding` describes the metadata comparison. Use the overall decision to gate CI.

## Score a profile from individual predictions

Use a [version 1.1 protocol](../schema/protocol.schema.json) for new evaluations. Declare each scorer, keep producer-specific options in `settings` and add a dataset for case scores. An example for a two-label classifier follows.

```json
{
  "schema_version": "1.1",
  "labels": ["accept", "review"],
  "dataset": {
    "path": "evals/cases.json",
    "id_field": "id",
    "expected_field": "expected",
    "require_all_cases": true,
    "allow_extra_cases": false
  },
  "gates": {
    "metrics.accuracy": {"scorer": "exact_match", "scope": "dataset", "comparator": ">=", "threshold": 0.9}
  }
}
```

The dataset is a JSON array, a JSON object containing a `cases` array, or a `.jsonl` file. IDs and labels are nonempty strings. Field names default to `id` and `expected`. Full coverage is mandatory. The two coverage flags may be omitted. Declare `labels` to restrict the vocabulary. Use `suite_path` to select a different producer input while keeping the reviewed dataset independent. The run hashes both files.

The producer returns `values["metrics.accuracy"]` and a `cases` array with `id`, `expected` and `predicted` on every row. Verification checks every ID exactly once and compares expected labels with the original dataset. A slice gate with a matching manifest result key uses its reviewed cohort, which must be a distinct proper subset of the dataset. A score disagreement fails even when both values clear the threshold.

| Scorer | Calculation |
| --- | --- |
| `accuracy`, `exact_match` | Fraction of predictions equal to the expected label |
| `review_rate` | Fraction predicted as `review` |
| `unsafe_route_rate` | Fraction of expected `review` cases routed elsewhere. Requires at least one such case. |
| `producer` | Use the producer's aggregate and the declared test suite |

Unversioned protocols retain custom top-level options. With case rows, the standard keys `metrics.accuracy`, `metrics.exact_match`, `metrics.review_rate` and `metrics.unsafe_route_rate` select matching scorers. A structured suite containing `id` and `expected` binds these scores to the dataset automatically. For legacy custom aggregates, use `scorer: producer` and verify the calculation in a required test through `TRUST_EVAL_RESULT`. Unknown gate fields and scorer names fail validation. Strict lint rejects ambiguous legacy scoring and row scorers without a reviewed dataset.

The four standard metric keys describe the full dataset. Accuracy and exact match are aliases. Give a cohort or a different calculation a distinct key. Ratio thresholds must be within [0, 1], including inferred scorers. The explicit `producer` option remains available for legacy aggregates and cannot satisfy independent scoring.

By default a recomputed value must match exactly. A gate may set `"precision": 6` to accept either the full value or Python's `round(value, 6)`, with 0 through 15 decimal places supported. The comparator always uses the unrounded value. A score of 2/3 reported as 0.666667 still fails a minimum of 0.666667.

Batch telemetry is optional for a single run. If supplied, each observed batch needs exactly one entry with a nonnegative integer `batch`, nonnegative finite `latency_ms` and positive integer `attempts`. Supply nonnegative `cost_usd` and nonnegative integer `usage` counters when known. Missing or null costs and usage remain unknown. Comparison requires complete batch accounting.

The `case_coverage` object reports `binding`, `expected`, `received`, `missing` and `extra`. Only `dataset` checks completeness against a reviewed population. With `rows`, the original labels and completeness depend on the producer. With `producer`, only aggregate values and required tests are available. Counts without a reference are null. A producer can still read the labels, so use an independent evaluation process if prediction provenance matters.

JSON `required_runs[].gates` and `trust compare` include the scorer, reported and verified values, comparator and threshold. Comparison can succeed as a command while describing a failed evaluation. Use `check --require-run` to gate a merge.

### Choose the population for each gate

Protocol 1.1 requires an explicit `scope`. Use `dataset` for the full population. To evaluate a reviewed subset, declare a slice in the manifest with result key `slices.group`, cohort ID `first` and a membership file. Add a gate under `gates` for the same key.

```json
{
  "slices.group": {
    "scorer": "exact_match",
    "scope": "cohort",
    "cohort_id": "first",
    "comparator": ">=",
    "threshold": 0.75
  }
}
```

With one error in four cases the full score is 0.75. If the error falls in a two-case slice, that slice scores 0.5 and blocks this gate. Lint rejects unrecognized `slices.*` names, surrounding whitespace and conflicting cohort IDs before a producer starts. Version 1.0 and unversioned protocols can still identify a cohort implicitly by its exact result key. Keep existing protocols unchanged to reuse compatible historical runs.

Set `review_label` to use a different class for review, such as `manual`. The label must belong to the vocabulary when one is declared. The same class drives both routing scores and the comparison. A saved measurement with unit `ratio` uses 0 to 1, and `percent` uses 0 to 100, including endpoints. When the saved JSON or JSON Lines suite exposes case IDs, the verifier checks that each 1.2 cohort is a proper subset.

For each gate, inspect `scope`, `cohort_id` where applicable, `case_count` and `provenance`. `case_count` counts cases in the scoring population. For unsafe routing it counts only cases requiring review. For classification, inspect `classes[].denominator` for the divisor of each class score. A precision gate on 100 rows with 8 positive predictions uses 8 as its denominator, even when `case_count` is 100. A null count means the verifier did not compute a score.

| Provenance | Meaning |
| --- | --- |
| `dataset_verified` | Recomputed after verifying reviewed IDs and expected labels |
| `rows_recomputed` | Recomputed using only the producer's rows |
| `producer_reported` | Used the declared aggregate. Standard metric names carry a warning and a diagnostic row score when possible. |
| `unverified` | Invalid case evidence prevented recomputation |

Use `check --require-dataset` to require complete reviewed case coverage, and `--require-independent-scoring` to require recomputation for every gate. Both options apply to every selected run and require at least one `--require-run`. Together they require dataset-verified scoring. Custom aggregates continue to work by default. Neither flag authenticates the origin of predictions.

## Require executable controls

A tier or authority rule in `policies/risk-tiers.yaml` can set `"required_executable_controls": ["authority.confirmation", "authority.idempotency"]`. Each named control must be enforced with explicit required test IDs in the manifest or a reviewed binding file. Include only controls applicable to every affected component. Documentary controls such as a runbook can retain artifact evidence. Changing a policy changes the profile fingerprint.

Profiles must include the test IDs for each policy-required executable control. The profile fingerprint includes any external binding file in this mode. Changing that file invalidates old runs and outstanding permits. Use [run policy](provenance.md) for dataset, scoring and signature requirements.

Coverage reports count both control mappings and distinct test IDs. Doctor recommends reviewing any single test that is the only test for five or more controls in one component. It also flags likely model inputs cited as evidence outside the saved fingerprint. Review the file's role before adding it to `implementation.dependencies`. Adding an input requires a new measurement.

## Pin the component inventory

```sh
trust inventory > .trust/inventory.json
trust check --require-inventory --require-measurements
```

Review the generated ID-to-path mapping and commit it. A whole-project check, lint, verify or coverage run compares the discovered set with this file when present. The explicit flag also blocks a missing file. On intentional changes, generate a candidate separately and review the diff. Keep the inventory and CI configuration under code review. Recreating the file automatically in CI would hide removals.

## Renew an exception approval

New runs for components with exceptions record a separate digest of the approval records and their cited files. A changed approval or an old run without this digest requires review. Check the current approver, validity period, compensating measures and evidence first. After approval, an authorized operator can reuse a passing measurement.

```sh
trust eval review .trust/components/agent/trust.yaml --run-id OLD_ID --accept-current-exceptions
```

This writes a new record with its own ID, the earlier ID, a review timestamp and the current approval digest. It preserves measurement times, outcomes and inputs. It never launches the producer or modifies the previous record. Update the required ID in CI after reviewing the result. An expired exception, failed measurement or changed evaluation inputs block reuse. The host controls access to records and authenticates reviewers. The digest alone cannot authenticate an approver.

## Tracked projects and diagnostic scope

A [tracked project](migration-0.2.md#from-028) can run `lint` and `doctor` without executing tests. Whole-project `verify` and `check` run its tracked tests. A 1.1 inventory pins the paths, dependencies, runner and collected IDs of each target. Only a full manifest can satisfy component controls, measurement requirements and profile gates.

The JSON report keeps a decision, baseline fingerprint and required outcomes for each tracked target. SARIF identifies missing inputs, changed inputs, failed tests and inventory changes separately. Review `doctor --privacy` findings for tracked targets, dependencies and tests. Files over 16 MiB, binary data and non-UTF-8 inputs require separate review and cause this privacy check to fail. Static checks cannot infer arbitrary dynamic imports or detect every private string.

Operational counts in attempts, effects and tokens must be nonnegative integers. Milliseconds, days and monetary amounts must be nonnegative. Ratios range from 0 to 1 and percentages from 0 to 100. A measured setting records an observation independently of its configured limit. An extra test failure invalidates a passing run even when every required test passed.

When a reviewed dataset or cohort has no expected `review` cases, a `review_rate` gate with an implicit label produces a warning. Set `review_label` explicitly to confirm the class, including when zero examples are intentional. Strict lint, strict doctor and independent scoring require that clarification.

## Classification metrics

Use an explicit `precision`, `recall`, `f1` or `f1_score` scorer. A recognized metric name must match its scorer. F1 and F1 score are aliases. For older protocols with no classification scorer declaration, an aggregate retains its producer provenance. The existing `precision` **field** for rounding the serialized value is independent of the precision **scorer**.

[Example protocol gate](site/Integrations.md)

- Binary scoring uses a declared `positive_label`. Precision is TP / (TP + FP), recall is TP / (TP + FN) and F1 is 2TP / (2TP + FP + FN).
- For single-label classification, micro averaging reduces to the fraction correct. Macro takes the mean over labels observed in the expected or predicted column. Weighted averaging uses the number of true examples for each label.
- Set `"min_support": 10` to require at least ten expected positives for a binary gate or ten expected examples per class for multiclass scoring. Choose a minimum suited to your data. With `zero_division: 1`, a class with no expected or predicted positives can otherwise score 1.
- Set `zero_division` to 0, 1 or `"error"`. The verifier uses the full recomputed score for the threshold decision, even when the producer rounds the reported aggregate.

Check every dataset ID and label with `--require-dataset` and use `--require-independent-scoring` for selected runs. Results computed solely from producer-provided labels cannot satisfy this independent check.
