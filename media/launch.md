# The Fifth Case launch copy

## LinkedIn

We changed a classifier's weights and bias. Four predictions stayed correct. Both unit tests passed. Would you merge it?

The saved report still described the previous model. After we ran the evaluation again, the check passed. Then we supplied one more input. The new model flipped its answer and accuracy fell to 4/5.

Try the experiment locally with `uvx --from trust-ai-engineering trust demo --fifth-case`. What boundary case would you add to your own evaluation?

https://nicolasyusim.github.io/TRUST-AI-Engineering/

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
