# Upgrade an existing project to 0.3.3

## From 0.3.2

Upgrade the CLI and update pinned Action references to `v0.3.3`. Existing manifests, saved results and SQLite stores need no changes. A [test timeout](diagnostics.md) now stops helpers in the runner’s process group on POSIX. Keep persistent services outside the test invocation.

## From 0.3.1

No SQLite migration or evidence rewrite is needed. Check each active profile with preflight. Case scorers now reject reserved measurement names such as `metrics.latency_ms` and `metrics.cost_usd`. Review and fix invalid gate definitions before producing new results. To require observations for every class, opt into [minimum class support](site/Metrics.md).

## From 0.3.0

Keep your existing manifests, run records, control bindings and SQLite store. No migration is necessary. If CI requires a pinned inventory, commit the reviewed file. Use a consistent standard scorer or a descriptive custom key. Public drafts now pin parameterized IDs by digest. Previous literal test IDs remain supported. [Classification settings](verification.md#classification-metrics)

Install the release in your project environment if you import `trustlib`.

```sh
python -m pip install --upgrade trust-ai-engineering==0.3.3
trust --version
```

The PyPI distribution is `trust-ai-engineering`. The executable is `trust`.

## From 0.2.9

Keep your manifests, runs, signatures, inventory and SQLite v3 store. There is no bulk rewrite. Run `trust check` with your usual flags. Reserved ratio metrics such as `metrics.accuracy` now require a number between 0 and 1. Review out-of-range producer results and unexpected successes in additional tests. The [diagnostic guide](diagnostics.md) covers the new checks, parameters and report fields.

Existing pytest IDs remain readable. To remove literal parameters from shared baselines, review the scope, refresh each tracked target, then review and regenerate the inventory. Treat old copies and Git history separately. If local and published runs with the same ID differ, select a reviewed copy with `--run-source local` or `--run-source published`.

## From 0.2.8

1. Keep your existing 2.1 manifests, 1.1 or 1.2 results and 1.0 runs. Stop SQLite writers and back up the [ticket store](ticket-runtime.md#upgrading-the-store) before opening it. Re-register legacy claims with the intended signer settings, review pending work and issue new permits. Completed receipts remain available.
2. Run `trust lint --strict` and `trust doctor --strict --privacy`. Declare modules imported by implementation scripts, including scripts invoked by subprocess. Inspect any skipped binary or large files separately. Review invalid count values, extra failed tests and implicit review labels before regenerating evidence.
3. For a tracked project run `trust inventory`. Review the new `tracked` section and commit the result as `.trust/inventory.json`. Version 1.0 still pins components. When tracked targets exist, `check --require-inventory` requires version 1.1. Projects with only manifests keep the original format.
4. Run `trust check --require-inventory` and your required profiles. The default signature check still pins the exact commit. Use [verified inputs](provenance.md#verify-a-record-committed-later) only when the signed commit is available.

### Refresh a tracked target

```sh
trust track model.json --refresh
trust track model.json --refresh --dependency prompt.json
trust check
```

Refresh preserves the runner, test files and dependencies. Additional files extend the scope. Changing runners, removing a file or dropping collected test IDs requires an explicit replacement. For example, after reviewing a pytest migration, run `trust track model.json --refresh --replace-scope --runner pytest --tests tests/test_model.py --dependency prompt.json`. List **all** retained test files and dependencies with this option. The command prints changes and replaces the baseline only after successful collection, execution and input checks. Review the inventory diff separately. A refresh alone never rewrites the inventory.

## From 0.2.7

1. Keep existing manifests and results. Version 0.2.8 reads 2.1 manifests, 1.1 and 1.2 results, and compatible 1.0 runs. No database migration is needed from 0.2.7. Run `trust init` to update stock project schemas with portable patterns. Merge customized schemas manually. The validator now checks `maxLength`, requires calendar dates in `YYYY-MM-DD` form and flags unsupported project schema keywords.
2. Run `trust lint --strict` and `trust doctor --strict --privacy`. Declare every required test module, local helper and applicable pytest configuration. Review standard metric names, batch usage and thresholds. Invalid configurations can now fail before any test or producer starts. Include changed inputs when regenerating evidence.
3. Rerun the bundled offline triage and micrograd profiles if you use them. The published Sol and Astra records still verify unchanged. If policy requires executable controls, rerun profiles with their required test IDs and the current `control-tests.json`. Existing permits tied to stale evidence will be denied. [Policy and signatures](provenance.md)
4. Existing projects can keep using `trust add`. File tracking is optional. `trust init --minimal` creates an empty tracking inventory that fails until you add a target. Run `trust track FILE --tests TEST` on trusted code. Collection imports tests, then every collected test must pass. See the refresh instructions above. The previous baseline survives a failed refresh. A mixed project must pass both tracking and component checks. Pin component inventory for full assurance. When migrating a tracked target to a full manifest, review its removal from `.trust/track.json` and retire that file when empty.

## From 0.2.6

1. Stop SQLite writers, back up the database and review the [store upgrade](ticket-runtime.md#upgrading-the-store). Check the migration events for permits that require reissue.
2. Run `trust lint --strict` and `trust doctor --strict --privacy`. Fix unknown slice keys, out-of-range ratios and invalid cohort membership. Review producer-only metrics and test bindings. The release reads manifest 2.1, evidence 1.1 and 1.2, and compatible 1.0 runs. The original Sol and Astra records still verify offline.
3. For new evaluations, choose [protocol 1.1](verification.md#choose-the-population-for-each-gate). Changing the protocol, policy or declared inputs requires fresh evaluation. Enable the new scoring requirements only after selecting compatible runs. The CLI keeps the existing check defaults.

## From 0.2.5

1. Run `trust doctor --privacy` and `trust lint --strict`. The CLI reads existing 2.1 manifests, 1.1 and 1.2 saved evidence and compatible 1.0 run records. No workspace rewrite is required. A recognized standard 2.0 policy now produces an informational message.
2. Check each [protocol](verification.md#score-a-profile-from-individual-predictions) for misspelled gate options, unknown scorers or conflicting meanings of the same result. A reviewed case suite now requires complete matching predictions. For a custom aggregate, choose `producer` explicitly. Changing a protocol invalidates runs for that profile. The offline triage protocol now states its scorer, so regenerate old offline triage runs against this checkout. The published Sol and Astra files remain unchanged.
3. Run `trust eval preflight MANIFEST --profile NAME` before generating new records. Add missing files to `inputs`. Review control bindings before enabling `--require-explicit-controls`.
4. Stop ticket writers and back up the store. Follow the [ticket migration instructions](ticket-runtime.md#upgrading-the-store) before resuming operations.

## From 0.2.4

Manifest 2.1, results 1.1 and compatible archived runs remain readable. Start with `trust doctor`. Run `trust init` to update an unmodified bundled schema for the new optional fields. Preserve custom specifications and merge changes manually. The loader recognizes standard LF and CRLF policy files. Evidence still fingerprints the actual bytes.

1. Check Python test files cited by enforced controls. Each must map to at least one required suite ID. Use explicit control `test_ids` to narrow the mapping. Use `trust lint --strict` to reject remaining generated text.
2. Review protocol gates. If a profile inherits different thresholds on one result key, declare the intended gate in its protocol. Profile names can contain spaces inside the name. Quote the entire `--require-run` argument in a shell.
3. Review exceptions before reusing archived measurements. An old run with an exception needs a current review. The published Sol and Astra records have no exceptions and remain usable unchanged.
4. Re-evaluate with result format 1.2, review `trust inventory` and enable the two optional CI requirements once ready. Use the [verification guide](verification.md) for the exact commands and formats.
5. SQLite stores migrate when the controller opens them. Stop old writers before updating and reissue outstanding permits after reviewing the current queue. Receipts and completed operations remain available.

## Review the policy and run records

1. Run `trust check` on a clean checkout before migrating. The verifier resolves the exact bundled 2.0 policy in memory. This preserves the original bytes, including those used for the archived Sol and Astra comparisons.
2. Run `trust init` to write policy 2.1 and add `/runs/` to `.trust/.gitignore`. Review the diff. Existing tracked files remain tracked. The new rule covers raw records created inside `.trust/runs/`.
3. A customized policy requires manual review. In the standard policy, remove `authority.independent_approval` from the mode-specific `required_statuses` sections. Add it as `not_applicable` under `required_statuses` for low, medium and high tiers. Keep it required for the critical tier. Preserve any stricter local requirements. Compare with a newly initialized project and resolve conflicts before adopting version 2.1.
4. Regenerate any evidence that fingerprints the changed policy. Every generation profile includes the policy file, so generate new runs and update required IDs after reviewing them. Keep historical records intact. Check API costs before running live profiles.
5. Assign the component owner, resilience owner and risk reviewer. Give each exception a unique control. Use distinct populations and result keys for slices. Duplicate object keys and future evaluation dates now fail. The CLI checks the actual value against the threshold, including exact equality for `==`.

## Update report consumers

Decision JSON 1.1 keys `metrics` by manifest metric ID. Read `result_key` from each metric. Use `actual` for the value read from evidence and `observed` for the manifest declaration. Reports include slices, exception IDs and the effective policy version. Match `check_id` to the SARIF run's `automationDetails.guid` and gate on the current command's exit code. See [evaluation runs](evaluation-runs.md).

If `pipx list` shows a previous T.R.U.S.T. installation from this repository under `trust-ai`, replace that installation so only one package provides the `trust` command.

```sh
pipx uninstall trust-ai
pipx install trust-ai-engineering==0.3.3
trust --version
trust demo
```

For a fresh installation, skip the uninstall step. For a project virtual environment, update the dependency name and regenerate its lockfile. Keep existing project manifests and reviewed policy files. Since 0.2.1, report consumers should resolve relative paths against the checkout and can read the `required_runs` array.

## Review existing unittest manifests

Upgrading the CLI leaves existing manifests untouched. In drafts created through 0.2.2, `implementation.tests` may name several files while `evaluation.suite.command` selects only the first. Check active manifests derived from those drafts too.

1. Compare the declared files with the actual tests run by the suite. For example, to select both `tests/test_labels.py` and `tests/test_ties.py`, use the following command from the project root.

   ```sh
   python3 -m unittest -v tests/test_labels.py tests/test_ties.py
   ```

2. Update the command array and record the full module, class and method names from the verbose output in `evaluation.suite.test_ids`. Explicit file targets use names such as `tests.test_ties.Labels.test_tie`. Review the corresponding metric and slice test IDs. A single top-level file using discovery from `tests/` retains its original shorter module name.
3. Re-run the evaluation, review the new result and its test mappings, and run `trust check`. Regenerate any required profile runs whose manifest changed. A draft with no detected methods may contain a placeholder ID that needs review.

The suite path and SHA-256 identify the primary file. The component fingerprint covers every declared test file. Ensure the project interpreter can import the targeted modules, including nested test packages.

## Migrating from 0.1.0

1. Install the 0.3.3 wheel in the environment running the CLI. From the external project root, run `trust init`. It upgrades the byte-identical 0.1.0 component schema. If the project customized its local specs, reconcile the reported files with the new wheel's `share/trust-ai-engineering/` directory and preserve local policy decisions.
2. Set the component manifest's `schema_version` to `2.1`. Run its declared unittest command with `-v` and use full IDs such as `test_classifier.ClassifierTests.test_classification` throughout the suite, blocking metrics, slices and result mappings. Use the module names from the same discovery root as CI.
3. Review the files listed in `implementation.code` and `implementation.tests`. Add any other inputs to `implementation.dependencies`, including data, helpers, model configuration, prompts, tool schemas or policy files used for this claim. The suite path is included automatically. Store provider IDs and inference settings in versioned configuration files. The fingerprint covers the declared file contents.
4. For each operational setting with a measured basis, keep the policy choice in `value`. Record its observed value, method and result key, and include the corresponding observation in the measurement artifact. See [evidence labels](evidence-labels.md).
5. Rerun the component evaluation. Use result format `1.2`. During evidence production, record the current fingerprint under the component ID. A shared artifact carries a separate entry for each component it evaluates. Use the same entry in separate measured-setting artifacts. The helper returns the SHA-256 of each input and a digest of the sorted path-to-digest map.

   ```python
   from pathlib import Path
   from trustlib.evidence import measurement_contracts, subject_fingerprint

   result["schema_version"] = "1.2"
   result.setdefault("measurements", {})[manifest["component"]] = measurement_contracts(manifest, Path.cwd())
   result.setdefault("subject_fingerprints", {})[manifest["component"]] = (
       subject_fingerprint(manifest, Path.cwd())
   )
   ```

6. Review the observations and thresholds, then run `trust verify path/to/trust.yaml` and `trust check`. Commit the reviewed manifests and saved results together. Verification snapshots the evidence before execution and checks it again after all suite commands finish. Generate new evidence separately from those commands.

The [micrograd evaluation](../case-studies/external/micrograd/overlay/evaluation.py) records measured values and a fingerprint from a fresh evaluation.
