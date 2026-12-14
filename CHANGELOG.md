# Changelog

## Unreleased

## [0.3.3] - 2026-12-14

- Stop the test process group on POSIX timeouts and request tree cleanup on Windows. Exercise both a running parent and a helper holding the output pipes after its parent exits.
- Copy the three tracking commands on separate lines. Describe all four demo states on PyPI and link to the next step in a real project.
- Distinguish scoring population, class support and metric denominator. Include `min_support` in the classification example.
- Add a terminal walkthrough, refresh the five films and give each documentation page a dedicated link preview. Publish the films individually with checksums.
- Existing commands, manifests, stored results and SQLite databases require no migration.

## [0.3.2] - 2026-12-14

- Reject incompatible case scorers for measured quantities before production and when verifying records. Report per-class confusion counts and undefined denominators. Set an optional `min_support` to block underrepresented classes.
- Add `trust quickstart --full`, strict export checks, additional private endpoint detection and isolated diagnostics for damaged published records.
- Replay the fifth case with an automatic 3D scene, accessible static views, five captioned films and the actual decision lines. Share the same guides across Pages and the Wiki.
- Valid manifests, existing CLI commands, historical results and SQLite stores retain their existing formats. Correct invalid measurement gates before creating fresh records.

## [0.3.1] - 2026-12-14

Change a model, check its old report, then supply a case that distinguishes the two versions. Try `trust demo --fifth-case`. Use `trust quickstart` in an empty directory to inspect a working single-component project.

### Verification and privacy

- Recompute precision, recall and F1 with explicit averaging and undefined-value rules. Reject incompatible standard scorer names.
- Validate external result fields, explain profile inputs and preserve the identity of a stale record in failed decisions.
- Pin pytest parameters in public drafts. Scan staged text for additional credentials and distinguish skipped files.
- Check the committed inventory when required. Reuse file hashes within a verification phase and read files again after execution.
- Set per-command timeouts and choose the run source in the GitHub Action.
- Explore [The Fifth Case](docs/fifth-case.md), the interactive site, nine documentation pages and the [press kit](media/README.md).

## [0.3.0] - 2026-12-14

- Check reserved metric ranges, additional test outcomes and project inputs across the whole check. Add [run selection, decision details and command timing](docs/diagnostics.md).
- Extend tracked unittest suites without replacing their scope. Fingerprint pytest parameters in new tracking records and inventories. Scan staged text with `trust privacy --staged`.
- Explain a changed file, check tracked targets with `trust coverage --strict` and optionally align paired cases by ID. Summarize Promptfoo and DeepEval exports with explicit provenance.
- Replay the [model change](https://nicolasyusim.github.io/TRUST-AI-Engineering/) in the browser and explore three reproducible experiments. See the [upgrade notes](docs/migration-0.2.md#from-029).

## [0.2.9] - 2026-12-13

- Keep malformed observations out of diagnostics. Check tracked data for privacy and identify inputs that need manual review.
- Persist signature requirements across runtime restarts. Add [verification against signed inputs](docs/provenance.md#verify-a-record-committed-later) for evidence committed later. Review the [SQLite upgrade](docs/ticket-runtime.md#upgrading-the-store) before opening an existing store.
- Follow imports from implementation scripts. Preserve tracked scope on refresh, pin it with inventory 1.1 and report failures separately for each target. Replace stale success reports on malformed tracking data and verify Action report IDs.
- Check operational units and additional test failures. Flag ambiguous review labels, align JSON equality with Draft 2020-12 and load only the selected reference examples.
- See the [upgrade guide](docs/migration-0.2.md#from-028) for compatibility and migration steps.

## [0.2.8] - 2026-12-13

- Bind standard metrics to matching scorers and validate implicit thresholds. Accept explicit reporting precision while comparing full scores. Validate batch telemetry across the run lifecycle.
- Require fingerprinted test sources and local imports. Check pytest configuration, fixtures and policy-required control tests. Isolate the eight reference commands and report additional failures.
- Enforce selected run requirements in CI and the ticket runtime. Add optional [OpenSSH run signatures](docs/provenance.md).
- Keep private policy settings out of diagnostics. Validate portable schema patterns in CI and check custom constraints and calendar dates consistently.
- Track a file and passing tests with `trust init --minimal` and `trust track`. Run strict offline and micrograd profiles. Reproduce the [120-ticket comparison](case-studies/stratified/README.md).
- Require successful main CI for the tagged SHA before publishing. See the [upgrade guide](docs/migration-0.2.md#from-027).

## [0.2.7] - 2026-12-13

- Bind protocol 1.1 gates to the dataset or a named cohort. Check saved cohort IDs and metric ranges, support custom review labels and report score provenance and denominators.
- Add optional dataset and scoring requirements to the CLI and Action. Policy rules can require explicit executable controls. Coverage now counts distinct test IDs.
- Follow transitive local imports before evaluation. Probe interpreter dependencies with `--check-imports`. Warn about likely model inputs outside the saved fingerprint.
- Expand privacy checks, add `--public` and refresh writable reports on invalid check arguments. Correlate reports with a CI invocation ID.
- Exercise graph traversal order, source attribution, cache separation, validation and transaction failures in the reference suite.
- Retire ambiguous permits from multi-step SQLite upgrades and apply revocations across path aliases. Read the [migration guide](docs/migration-0.2.md) before opening a store.

## [0.2.6] - 2026-12-13

- Verify case coverage, labels and slice membership against reviewed datasets. Report missing and extra cases in CI and show coverage in comparisons.
- Ship the [protocol 1.0 schema](schema/protocol.schema.json). Reject misspelled gate options, unknown scorers and inconsistent definitions for shared measurements.
- Add `trust eval preflight` and optional isolated test collection. Resolve only the selected profile's external files when verifying a run.
- Report explicit, inferred and artifact-only control bindings. Add `--require-explicit-controls` for high and critical consequence tiers.
- Add `trust doctor --privacy`, mask recognized private test parameters in reports and correct strict checks for generated prose.
- Retire outstanding SQLite permits without a stored revision and preserve operation receipts. Read the [upgrade guide](docs/migration-0.2.md) before opening older stores.

## [0.2.5] - 2026-12-13

- Bind result 1.2 to metric definitions and slice membership. Older 1.1 evidence remains readable. Use `--require-measurements` to require the new format.
- Recompute classification and review scores from case rows. Include verified scores in comparisons and required-run reports.
- Link executable controls to required test outcomes. Select test files with repeatable `trust add --tests`.
- Inspect projects with `trust doctor`, pin component IDs with `trust inventory` and enforce the inventory in CI. Check profiles during lint and recognize CRLF copies of the standard policy.
- Stage JSON and SARIF before announcing success. Preserve measurements and thresholds when a gate fails.
- Track exception approvals separately and support explicit offline review. Warn before writing raw runs that may be visible to Git.
- Reject stale SQLite permits when another transfer has changed the ticket. See the [upgrade guide](docs/migration-0.2.md).

## [0.2.4] - 2026-12-13

- Reject shared exception IDs, placeholder owners and reviewers, duplicate JSON keys, future evaluations and repeated slice populations or result keys. Compare each measured result directly with its threshold.
- Resolve independent approval by consequence tier and validate policy combinations before execution. See the [policy migration guide](docs/migration-0.2.md) before updating an existing workspace.
- Recheck the component inventory, manifests, schemas, policy, configuration, exceptions and their evidence after the final suite.
- Validate completed runs against a versioned schema and check their timestamps. Existing compatible 1.0 records remain readable.
- Emit failed reports for configuration errors. JSON 1.1 keeps distinct metric IDs, actual results, slices, exceptions and policy versions. SARIF identifies individual missing fields and carries the same check ID as JSON.
- Add `trust add --collect-unittest` for inherited tests and custom loaders. `trust init` ignores raw runs. Subprocess diagnostics require an explicit `--verbose`.

## [0.2.3] - 2026-12-13

- Include all matching unittest files and their detected method IDs in new component drafts. [Review existing manifests](docs/migration-0.2.md#review-existing-unittest-manifests) if an earlier draft selected just the first file.
- Distinguish required evaluation profiles in SARIF fingerprints. Changing only the run ID keeps the fingerprint stable.
- Try the demo with `uvx --from trust-ai-engineering trust demo`. The [installation guide](docs/evaluation-runs.md#choose-the-python-environment) covers isolated CLI installs and project scripts that import `trustlib`.

## [0.2.2] - 2026-12-13

- Install T.R.U.S.T. from PyPI with `pipx install trust-ai-engineering`. The executable remains `trust`. [Upgrade an existing installation](docs/migration-0.2.md)
- Bundle the schemas, risk policy and offline demo under the new distribution name. Check the wheel and source metadata before upload.
- Existing manifests and saved results need no migration from 0.2.1.

## [0.2.1] - 2026-12-13

- Run `trust demo` offline to see two passing tests, a changed model and a stale evaluation, then record the new result in a temporary project.
- Include model files, prompts and other inputs with repeatable `trust add --dependency FILE`. Review draft blockers with `trust check --details`.
- Require a specific passing profile and run ID with [`trust check --require-run`](docs/evaluation-runs.md#require-a-specific-run-in-ci). The default check retains its existing scope.
- Use the [GitHub Action](docs/github-action.md) for a job summary, a JSON decision and optional SARIF.
- Emit relative report paths, omit raw test runner output from findings and remove file owner and group metadata from source archives.
- Add a [manual PyPI workflow](docs/publishing.md) for tagged releases. Existing 0.2.0 manifests and results remain valid.

## [0.2.0] - 2026-12-11

- Require a passing unittest outcome for each fully qualified required ID. Shared suite commands run once across external components.
- Check the saved evidence and declared inputs again after all suite commands finish. Report affected components and changed files in the same invocation.
- Bind measured operational settings to typed observations, units, methods, populations and dates.
- Bind each result to the SHA-256 fingerprints of its component code, tests, suite and declared dependencies.
- Upgrade the bundled manifest schema to 2.1 and the evaluation artifact to 1.1. [Migration guide](docs/migration-0.2.md)
- Run repository checks and an installed-wheel replay on Python 3.10 and 3.13 in CI. [Pinned micrograd example](case-studies/external/micrograd/README.md)

- Add optional pytest collection and per-phase outcome verification, versioned JSON decisions and SARIF 2.1.0 output.
- Add isolated evaluation runs, offline verification by run ID and paired model comparisons. Two archived Codex runs cover 16 held-out triage cases.
- Add a transactional SQLite ticket adapter with revocable claim revisions, scoped permits, idempotency and receipt reconciliation.

## [0.1.0] - 2026-08-09

### Product positioning and adoption path

- Reframed T.R.U.S.T. as CI-enforced assurance and policy-as-code for AI
  engineering evidence.
- Moved the concrete pull-request payoff and executable checks ahead of
  governance and standards vocabulary in the README.
- Made the onboarding limitation explicit before adding the locally installable
  existing-repository flow; PyPI publication remains pending.
- Added a public, acceptance-criteria-driven roadmap for `trust init`,
  `trust add`, the GitHub Action, SARIF, editor support, framework examples, OPA
  interoperability, discovery, and reproducible external adoption evidence.

### Existing-repository CLI

- Added the `trust-ai` Python package and `trust` console entry point.
- Added `trust init`, which creates self-contained `.trust/` schema and policy
  files without overwriting local changes.
- Added `trust add <path>`, which detects Python source and matching tests and
  creates a schema-valid draft without fabricating enforced controls.
- Added explicit `draft` lifecycle and `unsupported` control states; active
  manifests still require measured blocking metrics and current evidence.
- Made `trust check` run from an initialized external project root with
  component-level results and remediation for unsupported controls, missing
  evidence, stale hashes, failed evaluations, metric drift, and expired
  exceptions.
- Added external-project end-to-end tests and validated the console entry point
  with a clean wheel-install smoke test.

### Schema 2.0 assurance hardening

- Split declaration and policy validation (`trust lint`) from repository
  evidence verification and executable evaluation (`trust verify`).
- Replaced boolean and prose-only assurance claims with explicit `enforced`,
  `not_applicable`, and `exception` control states.
- Replaced scalar `risk_tier` with reviewed consequence, likelihood, exposure,
  and detectability fields.
- Added suite hashes, shell-free commands, populations, dates, comparators,
  observed values, units, result keys, producing test IDs, and high-risk slice
  requirements.
- Added structured confirmation, payload-bound idempotency,
  transaction/compensation, independent approval, audit, and exception controls.
- Replaced declaration-count coverage with verified control-status coverage.
- Added negative mutation tests and corrected evidence, fallback, total-timeout,
  reference-token, idempotency, and support-answer examples.
- Added a component-scoped threat model and executable metadata-only audit/alert
  sink; undeployed references now declare alerts `not_applicable`.

### Framework

- Repositioned T.R.U.S.T. as a lightweight engineering control framework.
- Replaced immutable-axiom language with durable, change-controlled principles.
- Canonicalized T1, R, U, S, and T2 in `framework/principles.yaml`.
- Replaced product-stage maturity with consequence tiers and authority modes.
- Added the mandatory security, privacy, and compliance overlay.

### Engineering controls

- Added `trust.yaml`, its JSON Schema, risk-tier policy, and dependency-free
  `trust lint`.
- Added coverage reporting, documentation synchronization, link checking, model
  registry validation, a PR template, and GitHub Actions workflow.
- Added evidence labels for operational numeric claims.

### Examples and evidence

- Replaced provider-coupled positive examples with offline executable references.
- Replaced medical triage with support-ticket triage.
- Added deterministic tests, reproducible repository case studies, and explicit
  guarantee/non-guarantee statements.

### Documentation

- Removed duplicate root documentation and stale Q2/2025 links.
- Added a versioned crosswalk to NIST AI RMF, OWASP GenAI, Google SAIF, and
  ISO/IEC 42001 themes.
- Added decision and exception processes.
