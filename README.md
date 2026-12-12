# ![T.R.U.S.T.](assets/trust-ai-engineering.png)

T.R.U.S.T. is a Python CLI for teams that review changes to AI components. Each component has a `trust.yaml` where its owner declares what the component may do and what evidence supports its safeguards. Run `trust check` in CI and a pull request can fail when those claims fall out of date, even if the test command still exits successfully.

[Quick start](#quick-start) · [Use in your own repository](#use-in-your-own-repository) · [What the gate checks](#what-the-gate-checks)

## A passing score can still fail the check

The support-triage example has ten synthetic tickets. The baseline classifier gets six right. The candidate gets all ten right, including two that should go to manual review. The manifest sets a passing threshold of 90% for this fixture. The test runs both classifiers and checks their accuracy against the results committed with the dataset. [The ten tickets](evals/support-triage-v1.jsonl) · [The test](tests/test_examples.py#L491-L513)

The [component manifest](components/support-ticket-triage/trust.yaml) records the candidate’s accuracy as `1.0`. It names the test and points to `metrics.candidate.accuracy` in the [result file](case-studies/results/support-triage.json). Change just the manifest’s observed value to `0.95` in a spare checkout and run the verifier. It reports the mismatch in the `observed` field.

> `declares 0.95, evidence contains 1.0`

Both values clear the threshold. The check fails because the figure under review no longer matches the result its author cited. A passing run supports the claim for those ten tickets. Accuracy on live support traffic would take a separate evaluation.

## Quick start

The CLI runs on Python 3.10 or later and uses the standard library. From a terminal, clone the repository and run its reference checks.

```sh
git clone https://github.com/NicolasYusim/TRUST-AI-Engineering.git
cd TRUST-AI-Engineering
./trust check
```

The checkout contains eight component manifests. They share an evaluation command, so the reference check runs that command once and checks the named tests for all eight contracts. It also checks the model registry, canonical documentation and the committed coverage report. [Verified coverage](reports/coverage.md)

You can also verify the triage example on its own.

```sh
./trust verify components/support-ticket-triage/trust.yaml
```

## What the gate checks

`trust lint` checks the shape of each declaration and applies the risk policy. A component’s consequence tier matters, as does its authority. A classifier that suggests a support queue can leave the decision to a person. A router that writes to a ticket needs evidence that approval covers the proposed action and that retrying it will preserve the intended result. [Risk policy](policies/risk-tiers.yaml) · [Ticket router manifest](components/support-ticket-router/trust.yaml)

`trust verify` follows the evidence. For a blocking metric, it compares the evaluation file’s SHA-256 digest with the recorded digest, resolves the result key and applies the declared threshold. It also checks which tests the result file credits for that metric. The selected unittest or pytest runner records the outcome of each fully qualified test ID. Every required test must pass. The verifier compares the component fingerprint with the saved result and checks for changes to the evidence after the final suite finishes. [Verification code](trustlib/framework.py)

`trust coverage` runs verification before producing a report. The committed snapshot covers eight components with executable evaluation gates and no open control exceptions. In the framework checkout, `./trust check` also catches a snapshot that has fallen behind the verified state. [Coverage report](reports/coverage.md)

### Reports, fresh evaluations and runtime permits

Use `trust check --json-out report.json --sarif-out results.sarif` for a machine-readable CI decision and source annotations. `trust eval run` records an evaluation under its own run ID. `trust compare` compares two completed runs on the same protocol and inputs. The SQLite ticket adapter can bind a single local action to a verified run and revoke that authority before execution. [Evaluation commands](docs/evaluation-runs.md) · [Measured Codex comparison](case-studies/codex-triage.md) · [Ticket runtime](docs/ticket-runtime.md)

### When a control has an exception

An `enforced` control needs evidence the verifier can resolve. A team marking a control `not_applicable` must explain why, and the policy must allow it. A temporary `exception` needs a record tied to the component and control, with an independent approver and an expiry date.

The router’s exception test shows the distinction in practice. It exercises a record that expired yesterday and names the same person as owner and approver. The verifier reports both problems. A second record with independent approval and valid dates passes that check. [Exception test](tests/test_framework.py#L277-L336) · [Exception rules](docs/decisions-and-exceptions.md)

## Use in your own repository

Install the CLI from the cloned T.R.U.S.T. checkout.

```sh
pipx install .
```

From the root of your own project, run the following commands. Replace `src/agent/` with a Python file or directory in that project.

```sh
trust init
trust add src/agent/
trust check
```

`trust init` adds the policy and schemas under `.trust/`. `trust add` looks for Python source and matching tests, then writes a draft under `.trust/components/`. Unresolved controls are marked `unsupported`, which makes the first check fail. Review the draft against the component’s actual authority. Add the evidence for each control, justify a permitted exemption or link an approved exception. Once the evaluation evidence is in place, set the lifecycle to `active` and rerun the check.

Use the exit status of `trust check` as the result of your CI step. The [roadmap](ROADMAP.md) tracks the packaged GitHub Action and PyPI distribution. The installation above uses the version in your checkout. [Upgrade an existing project to 0.2.0](docs/migration-0.2.md) · [Try the wheel on micrograd](case-studies/external/micrograd/README.md)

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

From the framework checkout, run the repository check and the full offline test suite.

```sh
./trust check
python3 -m unittest discover -s tests -v
```

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT licence](LICENSE)
