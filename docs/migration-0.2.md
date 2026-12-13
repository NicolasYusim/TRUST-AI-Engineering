# Upgrade an existing project to 0.2.4

Install the tagged release in your project environment if you import `trustlib`.

```sh
python -m pip install --upgrade 'git+https://github.com/NicolasYusim/TRUST-AI-Engineering.git@v0.2.4'
trust --version
```

The PyPI distribution is `trust-ai-engineering`. The executable is `trust`.
Versions 0.2.0 through 0.2.4 share manifest format 2.1 and result format 1.1.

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
pipx install 'git+https://github.com/NicolasYusim/TRUST-AI-Engineering.git@v0.2.4'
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

1. Install the 0.2.4 wheel in the environment running the CLI. From the external project root, run `trust init`. It upgrades the byte-identical 0.1.0 component schema. If the project customized its local specs, reconcile the reported files with the new wheel's `share/trust-ai-engineering/` directory and preserve local policy decisions.
2. Set the component manifest's `schema_version` to `2.1`. Run its declared unittest command with `-v` and use full IDs such as `test_classifier.ClassifierTests.test_classification` throughout the suite, blocking metrics, slices and result mappings. Use the module names from the same discovery root as CI.
3. Review the files listed in `implementation.code` and `implementation.tests`. Add any other inputs to `implementation.dependencies`, including data, helpers, model configuration, prompts, tool schemas or policy files used for this claim. The suite path is included automatically. Store provider IDs and inference settings in versioned configuration files. The fingerprint covers the declared file contents.
4. For each operational setting with a measured basis, keep the policy choice in `value`. Record its observed value, method and result key, and include the corresponding observation in the measurement artifact. See [evidence labels](evidence-labels.md).
5. Rerun the component evaluation. The result format is `1.1`. During evidence production, record the current fingerprint under the component ID. A shared artifact carries a separate entry for each component it evaluates. Use the same entry in separate measured-setting artifacts. The helper returns the SHA-256 of each input and a digest of the sorted path-to-digest map.

   ```python
   from pathlib import Path
   from trustlib.evidence import subject_fingerprint

   result.setdefault("subject_fingerprints", {})[manifest["component"]] = (
       subject_fingerprint(manifest, Path.cwd())
   )
   ```

6. Review the observations and thresholds, then run `trust verify path/to/trust.yaml` and `trust check`. Commit the reviewed manifests and saved results together. Verification snapshots the evidence before execution and checks it again after all suite commands finish. Generate new evidence separately from those commands.

The [micrograd evaluation](../case-studies/external/micrograd/overlay/evaluation.py) records measured values and a fingerprint from a fresh evaluation.
