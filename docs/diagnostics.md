# Diagnose a failed check

## Find the change

Run `trust explain model.json` in a project that tracks that file. From this repository try `./trust explain examples/testability/correct.py`. The command reads saved component evidence and tracked inputs without running tests. It lists each affected component or target, the declaration, the evidence file and the first twelve hex digits of the previous and current SHA-256 hashes.

- `CURRENT` means the file matches that record. Run `trust check` for the full decision.
- `STALE` means the bytes changed. Inspect the diff and reproduce the evaluation. For a reviewed tracking baseline, use `trust track model.json --refresh`.
- `MISSING` means the file is absent or unusable. Restore it or review its removal.
- `UNBOUND` means there is no usable fingerprint in the saved record. Regenerate the evidence.

A profile-only input needs the profile check. Use `trust verify MANIFEST --run-id UUID` or require that run in CI. A complete `trust check` snapshots declared inputs and project membership before and after execution. This catches persistent changes, including a later test changing an earlier target. It cannot detect a temporary edit restored before the second snapshot. Tests execute with your project's permissions.

## Extend a tracked test suite

```sh
trust track model.json --refresh --tests tests/test_second.py
trust inventory
trust coverage --strict
```

The first command keeps previous tests and dependencies. Review the new inventory and update the pin before checking it. Removing test IDs or switching runners still requires explicit tests and `--refresh --replace-scope`. Plain `coverage` identifies the number of tracked targets excluded from component coverage. Strict mode checks their fingerprints, inventory if present, and test results before generating the report. A tracked file contributes no control coverage.

## Keep parameters local

New public drafts, tracking records and generated inventories use SHA-256 aliases for pytest parameter groups. Old IDs remain readable. Hashes can reveal repeated values and may be guessed from a small set. Prefer synthetic IDs in tests. Use `--public` for shared check output and keep verbose diagnostics private.

```sh
trust doctor --privacy
trust privacy config.toml evaluation.ini
trust privacy --staged
```

Without arguments `trust privacy` checks referenced metadata. The staged scan reads added and modified blobs directly from Git's index, including renames and type changes. It cannot check history, ignored files, the hosting account or release archives. A positive match, unreadable input, binary, non-UTF-8 file or file over 16 MiB requires review and returns a nonzero exit status. Quoted credentials are recognized in common config formats. TOML parsing uses the standard library on Python 3.11+, with line-based checks on Python 3.10. Matches are heuristic. Review even clean results before publishing.

## Interpret a CI decision

```sh
trust check --timeout 120 --timings --public --json-out decision.json
```

The per-command limit for test execution and collection defaults to 60 seconds and accepts whole seconds from 1 to 86400. Producer and model request limits remain separate. On timeout the unittest and pytest adapters stop their isolated process group on POSIX. On Windows they request tree termination with `taskkill /T /F` and fall back to stopping the runner. Detached helpers or processes outside that tree can survive. Run only trusted tests. `--timings` writes diagnostic JSON to stderr. The check report includes a `commands` array with a hashed command ID, runner, stage, elapsed milliseconds, timeout and status. `completed` indicates a successful runner invocation. `test_failure` identifies reported test failures, including an unexpected success. `runner_error` and `timeout` distinguish execution problems. Missing required tests can still fail a check after the runner completes.

Required runs report `requested_checks` from the CLI, `policy_checks` from the project and `checks` for their union. `applied_checks` records which checks were attempted, including a failing check. Check the decision separately. Source and digest are retained once the record is verified, even when a later requirement fails.

Reserved accuracy, exact match, review rate, unsafe route rate, precision, recall and F1 metrics use fractions from zero to one, including producer scores. Token counts are nonnegative integers. Use distinct names for custom quantities and declare units. Additional failing tests and unexpected successes block both saved and fresh evaluations.

## Select and compare runs

The default `--run-source auto` compares the parsed records if a run ID exists under both `.trust/runs` and `case-studies/runs`. Different records block automatic selection. Review the copies, then specify `--run-source local` or `--run-source published` on `check`, `verify`, `compare`, `eval sign` or `eval review`. The choice applies to the whole command.

```sh
trust compare 0d989a7b-da5b-45bb-afde-03b55627365a 9a53c912-6583-4880-b6bb-a5ad3ba0d9fc --run-source published --align-by-id
```

By default, the case order, labels and batch assignments must agree. ID alignment requires the same unique IDs and expected labels under comparable protocols. A change in batch assignments disables paired latency reporting. Costs and accuracy still describe the recorded inputs only.

## Import an external evaluation

```sh
trust import promptfoo results.json
trust import deepeval test-run.json
```

The offline reader accepts a Promptfoo JSON results array, a nested `results.results` export or JSONL case rows with boolean `success` or `gradingResult.pass`. DeepEval supports non-conversational `testCases`, `test_cases`, `test_results` or arrays with case success or boolean metric outcomes. Inconsistent or missing decisions and unsupported layouts return an error. Check that the export covers the intended population.

The output gives the provider, SHA-256 of the exact export, passed, failed and error counts, and `metrics.external_pass_rate`. Errors stay in the denominator. The CLI omits raw prompts and responses. It labels the summary `producer_reported` and `unverified`. A successful import only means that the file was readable. Use a reviewed dataset, declared inputs and required tests to establish an independent decision.
