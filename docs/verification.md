# Verify measurements and control coverage

Run `trust doctor` from the project root before the first CI check. It reads declarations, evidence and Git ignore rules without importing project tests or launching producers. It reports missing test mappings, legacy evidence, generated text, unpinned inventories, policy migration issues and reliance on producer scores. Errors return exit code 1. Recommendations also return 1 with `trust doctor --strict`. The ordinary check can still fail when it runs the tests.

## Select and bind tests

For tests that import through a public API, select the files directly.

```sh
trust add classifier.py --tests tests/test_unit.py --tests tests/test_classifier.py --collect-unittest
```

Each `--tests` selects one Python file under `tests/`. Providing any files replaces automatic matching. For pytest use `--runner pytest` instead of `--collect-unittest`. Collection can import project code. Review the generated IDs before activation.

An enforced control can now specify a nonempty `test_ids` list. Each ID must occur in `evaluation.suite.test_ids` and pass in the current invocation. Each Python test file cited as evidence must be in `implementation.tests` and have a matching required ID. With explicit IDs, each cited test file must match at least one of them. Without explicit IDs, T.R.U.S.T. uses required IDs from the cited modules. Use the runner's actual module names, including the unittest discovery root. A custom loader that reports IDs from another module should cite that module. See the [router controls](../components/support-ticket-router/trust.yaml).

The JSON report lists `control_tests` and `control_outcomes`. A document or source reference by itself is a file check. It has no test outcome. Reviewers still decide whether the assertions demonstrate the claimed behavior.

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

Each entry records the result key, population, unit, method and credited tests. Thresholds remain reviewable policy choices. A changed unit or population invalidates the saved contract even if the value still satisfies the threshold. A shared result needs entries for every component. See the [micrograd writer](../case-studies/external/micrograd/overlay/evaluation.py).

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

A generation protocol can require an independent calculation.

```json
{
  "gates": {
    "metrics.accuracy": {"scorer": "exact_match", "comparator": ">=", "threshold": 0.9}
  }
}
```

The producer must supply `values["metrics.accuracy"]` and a nonempty `cases` array with unique string IDs and string `expected` and `predicted` labels. Generation and offline verification recompute scores. A disagreement fails even when both values clear the threshold. Missing or invalid rows prevent completion.

| Scorer | Calculation |
| --- | --- |
| `accuracy`, `exact_match` | Fraction of predictions equal to the expected label |
| `review_rate` | Fraction predicted as `review` |
| `unsafe_route_rate` | Fraction of expected `review` cases routed elsewhere. Requires at least one such case. |
| `producer` | Use the producer's aggregate and the declared test suite |

When a legacy protocol includes case rows, `metrics.accuracy`, `metrics.exact_match`, `metrics.review_rate` and `metrics.unsafe_route_rate` use their matching scorers automatically. Other keys and aggregate-only records retain producer scoring. Explicitly declare a scorer to make case rows mandatory. For custom metrics, use a required test to check the calculation through `TRUST_EVAL_RESULT`. Tests should independently validate labels and completeness against a reviewed dataset. The built-in arithmetic cannot establish that the producer supplied the correct dataset.

JSON `required_runs[].gates` and `trust compare` include the scorer, reported and verified values, comparator and threshold. Comparison can succeed as a command while describing a failed evaluation. Use `check --require-run` to gate a merge.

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
