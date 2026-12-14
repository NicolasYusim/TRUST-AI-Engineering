# The Fifth Case launch copy

## LinkedIn · Wednesday · Feed, 21 seconds

Would you merge this change? Four predictions are correct. Both tests pass. The evaluation report belongs to a different model.

We changed a classifier’s weights and bias. T.R.U.S.T. caught the stale report. Running the evaluation again brought us back to green. Then we added one input the original dataset missed. Accuracy fell to 4/5.

Catch stale AI evaluations before you merge. Replay all four steps locally with this Python CLI.

uvx --from trust-ai-engineering trust demo --fifth-case

https://nicolasyusim.github.io/TRUST-AI-Engineering/#fifth

## LinkedIn · Friday · Terminal workflow, 32 seconds

One line changed in model.json. Which saved report needs a second look?

In this small Python project, trust check named the file. Running trust explain model.json showed the previous and current fingerprints. After reviewing the change, we ran the evaluation again. The next check passed.

Try it in an empty directory with the CLI installed.

trust quickstart
trust check

https://nicolasyusim.github.io/TRUST-AI-Engineering/docs/quickstart/

What would stop you from keeping this check in CI? A short description is enough. Please leave out private code, logs and data.

## X

4/4 correct. 2/2 tests passed. Wrong model in the report.

We reran the evaluation and added a fifth case. The new model missed it.

Replay the experiment locally with `uvx --from trust-ai-engineering trust demo --fifth-case`.

## Reddit

**How do you keep saved AI evaluations in sync with a changing model?**

I maintain T.R.U.S.T., an open-source Python CLI. I built a tiny classifier example where a changed model passes all four original cases. The CLI flags a stale report, then a fifth case I supplied exposes a regression. I would like feedback on how teams decide which inputs to fingerprint and when to refresh them.

https://github.com/NicolasYusim/TRUST-AI-Engineering

## Hacker News

**Show HN: T.R.U.S.T. – Catch stale AI evaluation results in CI**

https://github.com/NicolasYusim/TRUST-AI-Engineering

The CLI runs locally and needs no model key for its demo. The fifth case shows the limit of checking file identity. A reviewed report can still omit a decisive example.

## Product Hunt

**T.R.U.S.T.** — Catch stale AI evaluations before you merge.

Run required Python tests, bind reports to the model files they evaluated, and check selected runs in GitHub Actions. Try a four-step offline demo or explore the replay in your browser.
