# Check the model behind a passing test

Catch stale AI evaluations before you merge. T.R.U.S.T. is a Python CLI that checks whether your saved AI evaluations match the files in a pull request. It runs the required tests and checks the declared results against your thresholds.

```sh
uvx --from trust-ai-engineering trust demo --fifth-case
```

## Choose a starting point

- [Quick start](Quickstart.md) walks through the first failing check and a reviewed refresh.
- [CLI reference](CLI.md) helps you choose between checking a saved result and verifying a specific run.
- [GitHub Actions](Actions.md) adds the same decision to a pull request.
- [Evaluation integrations](Integrations.md) covers external exports and classification scores.
- [Experiments](Experiments.md) explains which conclusions are supported by the synthetic fixtures.
- [Privacy and upgrades](Privacy.md) covers test IDs, old evidence and SQLite.
- [Films](Media.md) shows a real terminal session and the fifth case.
- [Release notes](Changes.md) lists what changed in 0.3.3.

For a complete example, open the [component contract](https://github.com/NicolasYusim/TRUST-AI-Engineering/blob/v0.3.3/components/support-ticket-triage/trust.yaml) alongside its [verification guide](https://github.com/NicolasYusim/TRUST-AI-Engineering/blob/v0.3.3/docs/verification.md).

## Go further

- [Run an offline profile](Full.md)
- [Read the decision lines](Boundary.md)
- [Choose metrics and handle empty classes](Metrics.md)
- [Troubleshoot a failed check](Troubleshooting.md)
