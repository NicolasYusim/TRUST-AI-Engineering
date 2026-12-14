# Your first check

Use Python 3.10 or newer. The demo runs offline after the package downloads. You can start without a model account.

```sh
uvx --from trust-ai-engineering trust demo --fifth-case
```

## Build a working example

Install the CLI with pipx. Use an empty directory so every file belongs to the example.

```sh
pipx install trust-ai-engineering
mkdir sample-classifier
cd sample-classifier
trust quickstart
trust check
```

[Watch this workflow](https://nicolasyusim.github.io/TRUST-AI-Engineering/media/#workflow). Open `model.json` and change the weights to `[3, -2]` and the bias to `-1`. Run `trust check` again. Inspect the change with `trust explain model.json`. The report still refers to the original model.

## Record a new evaluation

Use a project environment for Python scripts that import `trustlib`. The pipx environment is isolated. Review the change before recording new evidence.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install trust-ai-engineering
python evaluation.py
trust check
```

## Apply this to an existing repository

For a smaller scope, pin one file and its tests. Run these commands only in a project whose tests you trust.

```sh
trust init --minimal
trust track model.json --tests tests/test_model.py
trust check
```

Use the paths to your own file and tests. Review and commit the tracking record. Use `trust track model.json --refresh` after you accept a change. File tracking alone makes no accuracy claim. For evidence and thresholds, start with a reviewed manifest. See the [CLI reference](CLI.md).

For a reviewed dataset, an inventory and an offline run profile in a new directory, follow [the full quickstart](Full.md).
