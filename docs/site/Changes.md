# T.R.U.S.T. 0.3.3

## Run your first check

The [one-file setup](Quickstart.md) copies three separate shell commands. Watch the [terminal workflow](Media.md) to see how a changed file invalidates a saved report. The [fifth case](Boundary.md) shows why a current report can still miss an important example.

## Stop timed-out helpers

On POSIX, a timeout now ends the test runner’s process group, including helpers that hold the output pipes open. Windows uses best-effort process tree cleanup. The CLI, manifests, result formats and SQLite schema stay compatible.

## Interpret a passing score

[Check support](Metrics.md) before relying on a class score. The new example sets `min_support` explicitly and distinguishes the size of a sample from the denominator of precision.

[Previous versions](https://github.com/NicolasYusim/TRUST-AI-Engineering/blob/v0.3.3/CHANGELOG.md) · [Upgrade notes](Privacy.md)
