# From an empty directory to an offline CI check

Use Python 3.10+ and start in an empty directory. Keep the CLI and your evaluation scripts in the same virtual environment when those scripts import trustlib.

```sh
trust quickstart --full
trust check
trust doctor --strict --privacy
manifest=.trust/components/classifier/trust.yaml
trust eval preflight "$manifest" --profile offline --collect
trust eval run "$manifest" --profile offline
```

Review the labels in `cases.json`, the gates in `run-protocol.json` and the component list in `.trust/inventory.json`. The example uses a single local classifier and two Python tests. Replace RUN_ID below with the first field printed by the evaluation.

```sh
trust check --require-run classifier:offline=RUN_ID --require-dataset --require-independent-scoring --public
```

A fresh CI runner needs a fresh run or a reviewed published record. Keep raw local runs private. In a Git project, review and commit the inventory before adding `--require-inventory`. Do not regenerate the pin automatically in CI. [Add the repository check](Actions.md).

For an import probe, install the distribution in the relevant Python environments before using `--check-imports`. The probe checks static imports, including the optional recording function.
