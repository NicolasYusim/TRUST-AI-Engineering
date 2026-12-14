# Evaluation runs and CI reports

Run the repository check once and request both machine formats.

```sh
trust check --json-out trust-report.json --sarif-out trust.sarif
```

JSON format 1.1 records the repository decision, each component's manifest, fingerprint, evidence path, declared metrics and the outcomes of its required tests. Each finding includes a rule ID and message. Findings with a known field or comparison also carry a field path, source location and expected and actual values. SARIF 2.1.0 renders findings from that same decision. Use the exit status to block a change. The reference workflow saves both reports and uploads SARIF to GitHub Code Scanning on pushes and same-repository pull requests. [Workflow](../.github/workflows/ci.yml)

Reports use `.` as the JSON root and relative artifact URIs in SARIF. Runner failures omit raw subprocess output. Review parameterized test names, labels and manifest content before publishing. Keep private raw run records separate from reports.

Each invocation assigns a `check_id`. Optionally pass `--invocation-id ci-42` to correlate `invocation_id` with SARIF `automationDetails.id`. Use a public identifier of up to 80 letters, digits, dots, underscores or hyphens starting with a letter or digit. Avoid strings resembling credentials or phone numbers. The SARIF run carries the same value in `automationDetails.guid`. A configuration error writes a failed decision to valid, writable output paths. Reject any report from an earlier invocation if a command fails to write its outputs. Treat an invalid destination or a missing report as a failed check.

The component report keys `metrics` by manifest ID, including when two metrics share a result key. It lists `slices`, exception IDs and `policy_version`. A metric includes its result key, comparison, threshold, declared `observed` value, evidence `actual` value, required IDs and decision. A value unavailable before verification is null. A metric decision describes that measurement and its tests. Use the top-level decision for the full check.

By default the CLI omits raw producer and runner diagnostics. On a trusted workstation add `--verbose` to `add`, `check`, `verify`, `coverage`, `eval run` or `runtime demo` to inspect subprocess errors. Keep verbose logs private. Producers still control their structured output. Inspect predictions, configurations, protocols and test IDs before sharing any records. `trust init` adds `/runs/` to `.trust/.gitignore`. Git ignore rules have no effect on previously tracked files or on an archive of the entire directory.

The [verification guide](verification.md) covers metric scorers, exception renewals and control outcomes. Both reports are staged before delivery. If delivery fails, the CLI exits with status 2 and attempts to publish a failed decision to each writable report destination. Always check the exit status and shared ID. Separate files cannot be committed atomically as a pair.

## Choose the Python environment

| Task | Command |
| --- | --- |
| Try the demo without a permanent CLI installation | `uvx --from trust-ai-engineering trust demo` |
| Keep the CLI available across projects | `pipx install trust-ai-engineering` |
| Import `trustlib` in an evaluation script | `python -m pip install trust-ai-engineering` in the project environment |
| Use pytest in the same environment | `python -m pip install 'trust-ai-engineering[pytest]'` |

If a script raises `ModuleNotFoundError: No module named 'trustlib'` after a pipx installation, install the distribution with the interpreter that runs the script. Both pipx and uvx isolate their packages. Here is a fresh environment on macOS or Linux.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install trust-ai-engineering
python -c "from trustlib.evidence import subject_fingerprint"
```

For a custom producer, run `trust eval run` with this environment's CLI. The producer uses the CLI interpreter. Test commands use `python3` on PATH, so activate the environment containing your project and test dependencies before checking the repository.

## Require a specific run in CI

| Command | Scope |
| --- | --- |
| `trust check` | Saved component evidence, declared inputs, required tests and project checks |
| `trust verify MANIFEST --run-id ID` | One completed run against its recorded profile |
| `trust check --require-run COMPONENT:PROFILE=ID` | The repository check plus a passing run for the named component and profile |
| `trust compare LEFT RIGHT` | Two compatible current runs on the same protocol and inputs |

Try both archived profiles in a T.R.U.S.T. checkout.

```sh
./trust check \
  --require-run support-ticket-triage:sol=0d989a7b-da5b-45bb-afde-03b55627365a \
  --require-run support-ticket-triage:astra=9a53c912-6583-4880-b6bb-a5ad3ba0d9fc
```

Each requirement is checked independently. A missing, incomplete, failed, corrupted, mismatched or stale record blocks CI. The protocol, its declared inputs, dataset, producer, policy, component manifest and profile configuration must still agree. A prompt used only by a generation profile can change without affecting the ordinary saved evidence. Use this flag to require that profile. Freshness is based on content, with no implicit age limit or selection of the latest run.

Store the run ID in CI configuration outside the manifest, whose digest is itself part of the run. On a clean runner, restore a trusted record to `.trust/runs/ID/run.json` or check in a reviewed record at `case-studies/runs/ID.json`. The local path takes precedence. Every requested record appears under `required_runs` in JSON. A failure also produces a `TRUST.RequiredRun` finding. Its JSON `subject` and SARIF fingerprint distinguish the requested profile. A different run ID for the same profile keeps the same fingerprint for the same finding. Verification reads existing records offline and never launches the producer.

## Collect unittest IDs

```sh
trust add src/router.py --collect-unittest
```

The default unittest draft uses static method names. Opt in to collection if tests use inheritance or `load_tests`. Collection uses the project interpreter and the same unittest loader and paths as the suite. It imports modules and invokes collection hooks, so only enable it in a trusted checkout. It does not run test methods. Collection failures and duplicate IDs block draft creation.

## pytest

Install pytest in the project interpreter used by the suite. The optional package extra is `trust-ai-engineering[pytest]`. From an initialized project, collect a pytest draft with:

```sh
trust add src/router.py --runner pytest
```

Review the collected node IDs in the draft. A case such as `tests/test_router.py::test_route[unknown]` has its own outcome. The adapter observes setup, call and teardown. An absent, skipped or expected-failing test cannot satisfy a required pass. A failure elsewhere in the suite still fails the declared command. Existing unittest manifests retain their original commands.

## Inspect a profile before starting a model

```sh
trust eval preflight components/support-ticket-triage/trust.yaml --profile offline
trust eval preflight components/support-ticket-triage/trust.yaml --profile offline --collect
```

Preflight validates the selected profile, checks the runner, looks for missing local test files and transitive imports of local modules, relative imports and package initializers, and stages the declared inputs in a temporary directory. It creates no run and never starts the producer. Use `--check-imports` to probe top-level external module availability separately in the producer and test interpreters. The producer starts with its script directory on the module path. A helper at the checkout root may be unreachable from a nested script. Static inspection may include conditional imports and cannot resolve custom import hooks, dynamic imports or model access. The optional `--collect` imports project code and runs collection hooks in that copy. Use it only with trusted tests. It checks the required IDs without running test methods.

A normal evaluation also checks for omitted inputs before calling the producer. A single run, comparison or runtime claim resolves the selected profile's external files. Project-wide lint and checks still validate every profile. Editing the shared manifest itself changes its digest for all profiles.

## Protect test parameters

Use neutral `ids=` labels in pytest before collecting real data. `trust add` uses SHA-256 aliases in the draft for recognized private parameters. Pass --public to hash all collected parameter groups. Legacy literal IDs still resolve. `trust doctor --privacy` checks manifests, separate test bindings, saved results, protocols, referenced datasets and cohorts, exception records, published JSON runs and Git visibility of raw runs. It fails on suspected sensitive metadata. It does not scan every source file, inspect Git history or sanitize local runs.

CLI diagnostics, JSON and SARIF mask recognized addresses, phone numbers, home paths and common credentials. Use `--public` on `add`, `check`, `verify`, `eval preflight`, `eval run` or `compare` to pseudonymize pytest parameter groups even without a recognized pattern. Public comparisons omit raw configuration, adapter and disagreement details. This mode disables verbose subprocess output. Parameter groups containing a match get a stable pseudonym. Treat the output as potentially sensitive. Pattern matching misses arbitrary names and secrets, and hashes of predictable values can be guessed. Keep raw runs, verbose logs and unreviewed drafts private.

## Generate and verify

```sh
trust eval run components/support-ticket-triage/trust.yaml
trust verify components/support-ticket-triage/trust.yaml --run-id RUN_ID
```

A component opts in with `evaluation.generation.default` and named `profiles`. Each profile declares a trusted repository-relative Python producer, a JSON protocol and a configuration object. The command reads the reviewed manifest, records its digest, the content hashes of declared inputs, the profile, test IDs and blocking thresholds, then creates a UUID directory under `.trust/runs/`. Each invocation gets a private working directory and a copy of the declared inputs. Both the producer and the test suite use this copy. Include imported project helpers and data files in the declared inputs. [Manifest with offline and Codex profiles](../components/support-ticket-triage/trust.yaml)

The producer reads one JSON request from stdin, including the repository root, run ID, profile, protocol and suite path. It returns a JSON object with finite observations in `values`, keyed by result key. It can include per-case predictions and per-batch accounting. The fresh observations are made available to the declared test command through `TRUST_EVAL_RESULT`. Tests for the Codex protocol independently score every returned case. A protocol can declare a separate suite, required tests and thresholds for a different population. The stored spec identifies exactly which evaluation passed.

A completed run with a missed threshold or failed tests has status `failed`. An interrupted producer, missing required observation or unusable runner report leaves an `incomplete` run. Both produce nonzero exit status. The verifier checks the [completed-run schema](../schema/run.schema.json), timezone-aware start and finish times, and chronological order. It reads complete records offline, validates the digest, recomputes the decision and checks that the contract and inputs still agree. Trusted operators own the producers, reviewed checkout and run storage. A digest detects changes relative to the stored record. Authentication of externally supplied records requires an independently trusted source.

To preserve a reviewed run alongside a case study, copy its `.trust/runs/RUN_ID/run.json` to `case-studies/runs/RUN_ID.json`. Both locations use the same format and verifier. Ordinary `trust check` uses committed evidence and does not launch a generation profile. [Measured comparison](../case-studies/codex-triage.md)
