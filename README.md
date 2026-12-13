# T.R.U.S.T.

**Your tests passed. Was this the model you evaluated?**

T.R.U.S.T. is a Python CLI that checks whether saved evaluations still match the code, model files and tests declared in your repository. Run it in CI to catch stale results before merging a change.

Try the demo with [uv](https://docs.astral.sh/uv/guides/tools/). It runs offline after the package downloads.

```sh
uvx --from trust-ai-engineering trust demo
```

[![Double the weights. All four labels stay correct, both tests pass and the old evaluation fails. Re-evaluation restores the match.](assets/demo.gif)](https://nicolasyusim.github.io/TRUST-AI-Engineering/)

[Try the interactive replay](https://nicolasyusim.github.io/TRUST-AI-Engineering/#demo) · [Compare three experiments](https://nicolasyusim.github.io/TRUST-AI-Engineering/#experiments) · [Watch the 20-second demo](https://github.com/NicolasYusim/TRUST-AI-Engineering/releases/download/v0.3.0/trust-0.3.0.mp4)

In our [micrograd experiment](case-studies/external/micrograd/README.md), we doubled a classifier's weights from `[1, -1]` to `[2, -2]`. All four labels stayed the same. Both tests passed. The saved result still described the original model.

| Check | Original weights | Doubled weights | After re-evaluation |
| --- | --- | --- | --- |
| Correct predictions | 4/4 | 4/4 | 4/4 |
| Unit tests | 2/2 | 2/2 | 2/2 |
| T.R.U.S.T. | Pass | **Fail** | Pass |

```text
Changed inputs: model.json
```

We wrote the classifier and synthetic cases for this experiment using [Andrej Karpathy's micrograd](https://github.com/karpathy/micrograd). The upstream maintainers had no role in the experiment.

For a harder example, [compare two local classifiers on 120 synthetic tickets](case-studies/stratified/README.md). The candidate gets 88 right and misses the 80% threshold.

## Quick start

To keep the `trust` command on your PATH, install [trust-ai-engineering from PyPI](https://pypi.org/project/trust-ai-engineering/) with Python 3.10 or later and pipx.

```sh
pipx install trust-ai-engineering
trust demo
```

The offline demo uses a small linear classifier and the same four cases and two tests as the micrograd experiment. It creates a temporary project, changes the weights, checks the old evidence and evaluates again. The middle failure is expected. The demo exits successfully only when the whole sequence works. No API keys are needed.

To install this GitHub release directly, use the tagged source.

```sh
pipx install 'git+https://github.com/NicolasYusim/TRUST-AI-Engineering.git@v0.3.0'
trust --version
```

### Write your own evaluation scripts

`pipx` and `uvx` isolate the CLI. If your code imports `trustlib`, install the package in the Python environment that runs that code. With your project virtual environment activated, run

```sh
python -m pip install trust-ai-engineering
python -c "from trustlib.evidence import subject_fingerprint"
```

This installation also provides `trust`. See [interpreter selection](docs/evaluation-runs.md#choose-the-python-environment) for pytest and custom producers.

Upgrading from an earlier version? Review the [policy and report changes](docs/migration-0.2.md) before running `trust init` again. From a checkout, run `./trust demo` directly. The full [micrograd replay](case-studies/external/micrograd/README.md) uses a pinned upstream checkout.

## Use in your own repository

### Track one file and its tests

If you already have a model and a test file, start with a small baseline.

```sh
trust init --minimal
trust track model.json --tests tests/test_model.py
trust check
```

Run `trust explain model.json` to see the previous and current hashes and the evidence they affect. Check staged text with `trust privacy --staged` before publishing. See [diagnostics and external results](docs/diagnostics.md) for timeouts, run selection and imports from Promptfoo and DeepEval.

Review and commit `.trust/track.json`. Changing a file breaks the check even if its tests still pass. To accept a reviewed change, run `trust track model.json --refresh`. This keeps the runner, dependencies and required tests. Pin the scope with `trust inventory` and `trust check --require-inventory`. Include local helpers and configuration with repeatable `--dependency FILE`. Use `--runner pytest` for pytest. Tracking records hashes and passing test IDs. It makes no claims about accuracy, controls or approvals. [Tracking and upgrades](docs/migration-0.2.md#from-028)

### Declare controls and measurements

Choose a Python component. If its predictions depend on a model file, include it when creating the draft.

```sh
trust init
trust add classifier.py --owner model-team --dependency model.json
trust check
```

For inherited unittest methods or a custom `load_tests` hook, include `--collect-unittest` on the initial `trust add` command. This imports the project's test code. The default inspects source files without importing them.

A draft blocks CI. The first check points to the manifest and the first control to review. Use `trust check --details` for the full list.

1. Review the team, risk, data scope, authority and detected tests. When several unittest files match, the draft names each file in the command and lists the detected methods from each. Repeat `--dependency` for additional inputs such as prompts or datasets, or edit `implementation.dependencies` directly.
2. Link evidence to each control, explain a permitted exemption or reference an approved exception. Define the blocking metrics and required test IDs.
3. Run your evaluation and save the measurements and [input fingerprint](docs/migration-0.2.md). Review the result, set `lifecycle` to `active` and rerun `trust check`.

See a [completed manifest](case-studies/external/micrograd/trust.yaml) and the [evaluation code that records its results](case-studies/external/micrograd/overlay/evaluation.py). For pytest projects use `trust add classifier.py --runner pytest` with pytest installed in the project interpreter.

If automatic discovery misses tests behind a public API, supply one `--tests FILE` per file. Run `trust doctor --privacy` to inspect coverage, evidence formats, sensitive test IDs and Git ignore rules without executing project tests. [Bind controls to tests and verify measurement contracts](docs/verification.md)

## Check a pull request

Add the [GitHub Action](docs/github-action.md) after checkout, Python setup and project dependency installation.

```yaml
- uses: NicolasYusim/TRUST-AI-Engineering@v0.3.0
  with:
    sarif: 'true'
    public: 'true'
```

By default, `trust check` validates saved component evidence and runs the declared tests. To require an evaluation of a particular profile as well, supply an explicit run ID. Try the following in the T.R.U.S.T. checkout.

```sh
./trust check --require-run support-ticket-triage:sol=0d989a7b-da5b-45bb-afde-03b55627365a
```

Add `--require-dataset --require-independent-scoring` to require complete case coverage and recompute every gate from the predictions. The [scoring guide](docs/verification.md#score-a-profile-from-individual-predictions) explains cohort selection and the provenance of each score.

Changing the profile's prompt invalidates this record even if the component's ordinary test suite still passes. The check reads the [saved run](docs/evaluation-runs.md#require-a-specific-run-in-ci) offline.

## What the gate checks

`trust lint` checks the shape of each declaration and applies the risk policy. A component’s consequence tier matters, as does its authority. A classifier that suggests a support queue can leave the decision to a person. A router that writes to a ticket needs evidence that approval covers the proposed action and that retrying it will preserve the intended result. [Risk policy and migration](docs/risk-tiers.md) · [Ticket router manifest](components/support-ticket-router/trust.yaml)

`trust verify` follows the evidence. For a blocking metric, it checks the suite SHA-256 digest, resolves the result key and applies the declared threshold. Result format 1.2 also binds the unit, population, method and test IDs. A slice includes the size and digest of its cohort. It also checks which tests the result file credits for that metric. The selected unittest or pytest runner records the outcome of each fully qualified test ID. Every required test must pass. The verifier compares the component fingerprint with the saved result and checks the evidence, manifests, project settings, exceptions and component inventory again after the final suite finishes. [Verification code](trustlib/framework.py)

`trust coverage` runs verification before producing a report. The committed snapshot covers eight components with executable evaluation gates and no open control exceptions. In the framework checkout, `./trust check` also catches a snapshot that has fallen behind the verified state. [Coverage report](reports/coverage.md)

### Reports, fresh evaluations and runtime permits

Use `trust check --json-out report.json --sarif-out results.sarif` for a machine-readable CI decision and source annotations. `trust eval run` records an evaluation under its own run ID. `trust compare` compares two completed runs on the same protocol and inputs. The SQLite ticket adapter can bind a single local action to a verified run and revoke that authority before execution. [Signed runs](docs/provenance.md) · [Evaluation commands](docs/evaluation-runs.md) · [Measured Codex comparison](case-studies/codex-triage.md) · [Ticket runtime](docs/ticket-runtime.md)

### When a control has an exception

An `enforced` control needs evidence the verifier can resolve. A team marking a control `not_applicable` must explain why, and the policy must allow it. Each temporary `exception` needs its own record tied to a single component and control, with an independent approver and an expiry date.

The router’s exception test shows the distinction in practice. It exercises a record that expired yesterday and names the same person as owner and approver. The verifier reports both problems. A second record with independent approval and valid dates passes that check. [Exception test](tests/test_framework.py#L277-L336) · [Exception rules](docs/decisions-and-exceptions.md)

## Check the cases behind a score

A producer that returns one correct prediction out of four requested cases can report 100% accuracy. With a [reviewed dataset](docs/verification.md#score-a-profile-from-individual-predictions), T.R.U.S.T. rejects the three missing cases before accepting that score. It checks case IDs and expected labels, then scores the predictions. The JSON report shows how many cases arrived and how many were missing.

Try the archived Sol profile offline. The first command checks the declared inputs and collects tests. The second verifies the saved predictions for all 16 tickets. Neither command calls a model.

```sh
./trust eval preflight components/support-ticket-triage/trust.yaml --profile sol --collect
./trust verify components/support-ticket-triage/trust.yaml --run-id 0d989a7b-da5b-45bb-afde-03b55627365a
```

## A passing score can still fail the check

The support-triage example has ten synthetic tickets. The baseline classifier gets six right. The candidate gets all ten right, including two that should go to manual review. The manifest sets a passing threshold of 90% for this fixture. The test runs both classifiers and checks their accuracy against the results committed with the dataset. [The ten tickets](evals/support-triage-v1.jsonl) · [The test](tests/test_examples.py#L491-L513)

The [component manifest](components/support-ticket-triage/trust.yaml) records the candidate’s accuracy as `1.0`. It names the test and points to `metrics.candidate.accuracy` in the [result file](case-studies/results/support-triage.json). Change just the manifest’s observed value to `0.95` in a spare checkout and run the verifier. It reports the mismatch in the `observed` field.

> `declares 0.95, evidence contains 1.0`

Both values clear the threshold. The check fails because the figure under review no longer matches the result its author cited. A passing run supports the claim for those ten tickets. Accuracy on live support traffic would take a separate evaluation.

## Reading a component contract

A Schema 2.1 manifest links a component to its owner and records the reasoning behind its risk classification. It sets the authority mode and names the tools and resources the component may use. The remaining sections describe its data handling and the evidence behind its operational controls. The `.yaml` files follow a JSON-compatible subset of YAML. [Manifest schema](schema/trust.schema.json) · [Complete support-answer contract](components/support-answer-generator/trust.yaml)

Operational numbers carry an evidence label. A blocking metric must be `measured` on a named population with dated evidence. A sample timeout can be `illustrative`. A `recommended_default` has an owner and a condition for review, while an `externally_sourced` figure points to a dated source. These distinctions matter when someone copies a reference manifest into a real service. [Evidence labels](docs/evidence-labels.md)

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

- **Support triage.** The candidate clears its predeclared accuracy threshold on the committed ticket set. The case study records both classifier versions’ results and which inputs require manual review. [Triage case study](case-studies/support-triage.md)
- **FAQ routing.** On ten synthetic requests, the baseline calls the generator ten times. The reference router calls it twice. Published FAQ entries can be reused, and generated answers stay out of the reusable cache. The result measures generator calls for this sequence. Estimating a cost saving would also require production traffic and prices. [FAQ case study](case-studies/faq-routing.md)
- **Ticket actions.** The in-memory router accepts a valid plan and records no duplicate effects when it is replayed. Four invalid plans are blocked before any effects occur. Production adapters need their own evidence for transaction or compensation behaviour. [Action-control case study](case-studies/agentic-control.md)

The [security and privacy overlay](docs/security-privacy-overlay.md) records requirements that cut across the five principles. A separate [standards crosswalk](docs/crosswalk.md) maps related controls for reference. The scope of a green CI check is the evidence in that checkout. Production effectiveness and certification require their own assessments.

## Development

From the framework checkout, run the reference check and the offline test suite. The eight component manifests share one evaluation command. Install pytest in the project interpreter to include the optional adapter test.

```sh
./trust check
python3 -m unittest discover -s tests -v
```

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT licence](LICENSE)
