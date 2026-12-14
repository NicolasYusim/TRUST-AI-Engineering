# T.R.U.S.T.

**Your tests passed. Was this the model you evaluated?**

Catch stale AI evaluations before you merge. T.R.U.S.T. is a Python CLI that checks whether saved AI evaluation results still match the files declared in a component manifest. It runs the required unittest or pytest cases, checks their individual outcomes and returns a CI exit status.

Try the fifth case with [uv](https://docs.astral.sh/uv/guides/tools/).

```sh
uvx --from trust-ai-engineering trust demo --fifth-case
```

[![The saved evaluation describes an earlier model](https://raw.githubusercontent.com/NicolasYusim/TRUST-AI-Engineering/v0.3.3/web/public/social.png)](https://nicolasyusim.github.io/TRUST-AI-Engineering/)

[Try it in the browser](https://nicolasyusim.github.io/TRUST-AI-Engineering/#fifth) · [Explore the experiments](https://nicolasyusim.github.io/TRUST-AI-Engineering/#experiments)

For a persistent CLI installation, use Python 3.10 or later and pipx.

```sh
pipx install trust-ai-engineering
trust demo --fifth-case
```

The `--fifth-case` demo runs four steps locally without API keys.

1. Evaluate the original classifier. All four predictions and both tests pass.
2. Change the weights from `[1, -1]` to `[3, -2]` and the bias from 0 to −1. The same four answers stay correct and both tests pass. T.R.U.S.T. flags the old report with `Changed inputs: model.json`.
3. Evaluate again. The report matches the new model and the check passes.
4. Add the case we supplied, `[-2, -3]`, and evaluate once more. Accuracy drops to 4/5 and only one of two tests passes. The report is current, but the score falls below the threshold.

[Watch a real project check](https://nicolasyusim.github.io/TRUST-AI-Engineering/media/#workflow) or run `trust quickstart` in an empty directory to try it yourself.

If your own Python scripts import `trustlib`, activate the project virtual environment and run `python -m pip install trust-ai-engineering` there. The pipx and uvx environments are isolated from your project.

To track a file and passing tests, run `trust init --minimal`, `trust track model.json --tests tests/test_model.py` and `trust check`. Run `trust explain model.json` when the check fails. Review changes before refreshing the baseline. Check staged text with `trust privacy --staged`. See [diagnostics](https://github.com/NicolasYusim/TRUST-AI-Engineering/blob/v0.3.3/docs/diagnostics.md) for run selection and importing external results.

For a full component, run `trust init`, then `trust add path/to/component.py`. Review the draft and its evidence requirements with `trust check`. A draft blocks CI until an owner resolves the outstanding controls. Test commands run in your project environment.

For case-level scores, bind the profile to a [reviewed dataset](https://github.com/NicolasYusim/TRUST-AI-Engineering/blob/v0.3.3/docs/verification.md#score-a-profile-from-individual-predictions). Run `trust eval preflight MANIFEST --profile NAME` to check the inputs before calling a model. Use `trust doctor --privacy` to check for sensitive test parameters and visible raw runs before sharing a project.

[Getting started](https://github.com/NicolasYusim/TRUST-AI-Engineering#use-in-your-own-repository) · [GitHub Action](https://github.com/NicolasYusim/TRUST-AI-Engineering/blob/main/docs/github-action.md) · [Evaluation profiles](https://github.com/NicolasYusim/TRUST-AI-Engineering/blob/main/docs/evaluation-runs.md) · [Source](https://github.com/NicolasYusim/TRUST-AI-Engineering)
