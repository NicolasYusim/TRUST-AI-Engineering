# T.R.U.S.T. · Your tests passed. Was this the model you evaluated?

Catch stale AI evaluations before you merge. T.R.U.S.T. is a Python CLI that checks the files behind a saved result, runs the required tests and applies your thresholds in CI.

```sh
uvx --from trust-ai-engineering trust demo --fifth-case
```

[![Four correct predictions, two passing tests and a report for a different model. Replay the fifth case.](assets/fifth-case.webp)](https://nicolasyusim.github.io/TRUST-AI-Engineering/#fifth)

[Try it in the browser](https://nicolasyusim.github.io/TRUST-AI-Engineering/) · [Watch the 25-second film](https://nicolasyusim.github.io/TRUST-AI-Engineering/media/#trailer) · [Docs](https://nicolasyusim.github.io/TRUST-AI-Engineering/docs/) · [Wiki](https://github.com/NicolasYusim/TRUST-AI-Engineering/wiki) · [Media](https://nicolasyusim.github.io/TRUST-AI-Engineering/media/)

## A passing score can still fail the check

We changed a classifier's weights and bias. Four labels stayed correct. Its evaluation still described the old model.

| Step | Accuracy | Tests | Gate |
| --- | --- | --- | --- |
| Evaluate the original | 4/4 | 2/2 | Pass |
| Change the model | 4/4 | 2/2 | **Stale report** |
| Evaluate again | 4/4 | 2/2 | Pass |
| Add a fifth case | 4/5 | 1/2 | **Below threshold** |

We supplied the missing input, `[-2, -3]`. The original model scores it +1 and the new model scores it −1. A report can match the model and still miss a boundary case. [See the math](docs/fifth-case.md) or [explore six experiments](https://nicolasyusim.github.io/TRUST-AI-Engineering/#experiments).

## Quick start

The demo runs offline after download with [uv](https://docs.astral.sh/uv/guides/tools/). For a persistent CLI, use Python 3.10+ and pipx. Start in an empty directory.

```sh
pipx install trust-ai-engineering
trust quickstart
trust check
```

For an offline profile and inventory, use [`trust quickstart --full`](docs/site/Full.md) in a fresh directory. [Watch the 32-second terminal session](https://nicolasyusim.github.io/TRUST-AI-Engineering/media/#workflow).

Edit `model.json` and repeat the check. Run `trust explain model.json` to compare fingerprints. The original `trust demo` still reproduces the three-step weight change. Our separate [micrograd experiment](case-studies/external/micrograd/README.md) uses synthetic fixtures and has no affiliation with the upstream project.

### Write your own evaluation scripts

Install `trust-ai-engineering` in the project's virtual environment for scripts importing `trustlib`. pipx keeps the CLI isolated. [Step-by-step example](docs/site/Quickstart.md)

## Use in your own repository

### Track one file and its tests

Use your own file and test paths. Run this from a repository you trust with the CLI and test dependencies installed.

```sh
trust init --minimal
trust track model.json --tests tests/test_model.py
trust check
```

Review and commit `.trust/track.json`. Update the baseline with `trust track model.json --refresh` only after reviewing the change. Tracking checks file identity and passing tests.

### Declare controls and measurements

Use `trust init` and `trust add src/agent.py --runner pytest --public` to start a full component. The draft blocks CI until you review its claims and bind them to evidence. [Migration and setup](docs/migration-0.2.md)

## Check a pull request

```yaml
- uses: NicolasYusim/TRUST-AI-Engineering@v0.3.3
  with:
    public: 'true'
    sarif: 'true'
    timeout: '120'
```

Install your project and test dependencies first. [Complete workflow](docs/github-action.md)

## What the gate checks

### Reports, fresh evaluations and runtime permits

`trust check` verifies saved evidence. To require a specific profile, add `--require-run COMPONENT:PROFILE=RUN_ID`. Before sharing reports, run `trust doctor --privacy` and `trust privacy --staged`. [Run records](docs/evaluation-runs.md) · [SQLite action permits](docs/ticket-runtime.md)

### When a control has an exception

An expired or unapproved exception can block an otherwise passing check. [Review rules](docs/decisions-and-exceptions.md)

## Check the cases behind a score

For selected runs, combine `--require-dataset` and `--require-independent-scoring` to check coverage and recompute results against reviewed labels. [Precision, recall and F1](docs/verification.md#classification-metrics) · [External exports](docs/site/Integrations.md)

## Reading a component contract

Follow [support ticket triage](components/support-ticket-triage/trust.yaml) from implementation files to tests, thresholds and exception records.

## The five principles

T.R.U.S.T. stands for Traceability, Resilience, Utility, Scope and Testability. The project keeps the definitions and review questions in this README in sync with its [machine-readable principles](framework/principles.yaml). The [review checklists](code-review/README.md) apply them during code review.

<details>
<summary>Read the canonical definitions and review questions</summary>

**T1 · Traceability & Attribution**

Significant AI results are linked to the versions of their instructions and models, the relevant inputs and sources, and the tool calls that produced them. Traceability supports attribution, audit, and replay; it does not prove truth or guarantee identical reproduction.

*Can we establish what evidence, configuration, and actions produced this result?*

**R · Resilience & Ownership**

Every AI dependency has explicit failure semantics, bounded recovery behavior, an observable service objective, and a named owner. The system fails closed or degrades deliberately according to consequence.

*How does this component fail or degrade, and who owns the outcome?*

**U · Utility & Bounds**

Every AI call has an expected user or business benefit and explicit cost, latency, and resource bounds. Choose the lowest-cost path that meets measured quality and safety requirements.

*Is this the cheapest and fastest path that meets the required quality and safety?*

**S · Scope & Structure**

Model output and tool requests are untrusted. Authoritative state, authorization, and side effects remain under a deterministic control plane that enforces schemas, least privilege, and action boundaries before execution.

*What may the model decide or do, and which code-enforced controls apply before execution?*

**T2 · Testability & Oversight**

AI changes are evaluated on versioned evidence with metrics and oversight proportional to consequence. Uncertainty is calibrated independently; high-risk actions require abstention, review, or another effective control.

*What evidence shows this change meets its quality and risk thresholds?*

</details>

## What the reference cases establish

The [case studies](case-studies/README.md) document their inputs and limitations. A passing check covers the declared repository evidence. Production safety and compliance require separate assessment.

## Development

From the framework checkout, run the reference check and the offline test suite. The reference check covers eight component manifests. Install pytest in the project interpreter to include the optional adapter test.

```sh
./trust check
python3 -m unittest discover -s tests -v
```

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT licence](LICENSE)
