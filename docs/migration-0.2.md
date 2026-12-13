# Upgrade an existing project to 0.2.2

The PyPI distribution is `trust-ai-engineering`. The executable is still `trust`. Versions 0.2.0 and 0.2.1 use the same manifest 2.1 and result 1.1 formats as 0.2.2.

If `pipx list` shows a previous T.R.U.S.T. installation from this repository under `trust-ai`, replace that installation so only one package provides the `trust` command.

```sh
pipx uninstall trust-ai
pipx install trust-ai-engineering
trust --version
trust demo
```

For a fresh installation, skip the uninstall step. For a project virtual environment, update the dependency name and regenerate its lockfile. Keep existing project manifests and reviewed policy files. Since 0.2.1, report consumers should resolve relative paths against the checkout and can read the `required_runs` array.

## Migrating from 0.1.0

1. Install the 0.2.2 wheel in the environment running the CLI. From the external project root, run `trust init`. It upgrades the byte-identical 0.1.0 component schema. If the project customized its local specs, reconcile the reported files with the new wheel's `share/trust-ai-engineering/` directory and preserve local policy decisions.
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
