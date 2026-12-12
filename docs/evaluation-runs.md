# Evaluation runs and CI reports

Run the repository check once and request both machine formats.

```sh
trust check --json-out trust-report.json --sarif-out trust.sarif
```

JSON format 1.0 records the repository decision, each component's manifest, fingerprint, evidence path, declared metrics and the outcomes of its required tests. Each finding includes a rule ID and message. Findings with a known field or comparison also carry a field path, source location and expected and actual values. SARIF 2.1.0 renders findings from that same decision. Use the exit status to block a change. The reference workflow saves both reports and uploads SARIF to GitHub Code Scanning on pushes and same-repository pull requests. [Workflow](../.github/workflows/ci.yml)

## pytest

Install pytest in the project interpreter used by the suite. The optional package extra is `trust-ai[pytest]`. From an initialized project, collect a pytest draft with:

```sh
trust add src/router.py --runner pytest
```

Review the collected node IDs in the draft. A case such as `tests/test_router.py::test_route[unknown]` has its own outcome. The adapter observes setup, call and teardown. An absent, skipped or expected-failing test cannot satisfy a required pass. A failure elsewhere in the suite still fails the declared command. Existing unittest manifests retain their original commands.

## Generate and verify

```sh
trust eval run components/support-ticket-triage/trust.yaml
trust verify components/support-ticket-triage/trust.yaml --run-id RUN_ID
```

A component opts in with `evaluation.generation.default` and named `profiles`. Each profile declares a trusted repository-relative Python producer, a JSON protocol and a configuration object. The command reads the reviewed manifest, records its digest, the content hashes of declared inputs, the profile, test IDs and blocking thresholds, then creates a UUID directory under `.trust/runs/`. Each invocation gets a private working directory and a copy of the declared inputs. Both the producer and the test suite use this copy. Include imported project helpers and data files in the declared inputs. [Manifest with offline and Codex profiles](../components/support-ticket-triage/trust.yaml)

The producer reads one JSON request from stdin, including the repository root, run ID, profile, protocol and suite path. It returns a JSON object with finite observations in `values`, keyed by result key. It can include per-case predictions and per-batch accounting. The fresh observations are made available to the declared test command through `TRUST_EVAL_RESULT`. Tests for the Codex protocol independently score every returned case. A protocol can declare a separate suite, required tests and thresholds for a different population. The stored spec identifies exactly which evaluation passed.

A completed run with a missed threshold or failed tests has status `failed`. An interrupted producer, missing required observation or unusable runner report leaves an `incomplete` run. Both produce nonzero exit status. The verifier reads complete records offline, validates the digest, recomputes the decision and checks that the contract and inputs still agree. Trusted operators own the producers, reviewed checkout and run storage. A digest detects changes relative to the stored record. Authentication of externally supplied records requires an independently trusted source.

To preserve a reviewed run alongside a case study, copy its `.trust/runs/RUN_ID/run.json` to `case-studies/runs/RUN_ID.json`. Both locations use the same format and verifier. Ordinary `trust check` uses committed evidence and does not launch a generation profile. [Measured comparison](../case-studies/codex-triage.md)
