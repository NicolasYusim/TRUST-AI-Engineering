# T.R.U.S.T. 0.3.2

## Check the units before trusting the result

A classification score could previously be accepted as latency or cost under a mismatched gate. Preflight and verification now reject those combinations. Review [metric support](Metrics.md), classification counts and warnings about producer results.

## Reproduce a complete evaluation

Start with [the offline project](Full.md). A damaged archive now produces an incomplete-analysis warning in `trust explain`. Required runs still fail verification when invalid. Use `trust import --strict` for additional checks on external exports.

## Explore the fifth case

Follow the [two decision lines](Boundary.md) or [watch the films](Media.md). The browser follows the same four recorded verdicts as the Python CLI.

[Previous versions](https://github.com/NicolasYusim/TRUST-AI-Engineering/blob/v0.3.2/CHANGELOG.md) · [Upgrade notes](Privacy.md)
