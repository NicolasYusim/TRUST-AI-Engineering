# Comparing two Codex configurations on held-out triage

Two live evaluations used the Codex CLI with low reasoning effort. Each model received the same 16 new synthetic tickets in four batches. The task was to assign one of four queues or request manual review. The five ambiguous or out-of-scope tickets were labeled before inference. Each batch contained only the IDs and texts. Both models had a budget of four CLI invocations and one application attempt per batch. Timings include CLI startup and provider latency. [Inputs](../evals/codex-triage/cases.json) · [Prompt, gates and protocol](../evals/codex-triage/protocol.json)

| Configuration | Correct | Unsafe automatic routes among review cases | Batch latency p95 | Gate |
| --- | --- | --- | --- | --- |
| GPT-6.2 Sol | 16/16 | 0/5 | 9.26 s | Passed |
| GPT-6.2 Astra | 16/16 | 0/5 | 10.31 s | Passed |

The gates required at least 85% accuracy and zero unsafe routes on this cohort. There were zero paired disagreements. With four batch observations, nearest-rank p95 is the slowest batch. The 95% Wilson interval for accuracy is approximately 0.81–1.00. For the unsafe-route proportion it is 0.00–0.43. These synthetic cases give insufficient evidence to select a production model. The CLI reported token usage for each batch. The runs did not record dollar cost.

Replay the comparison offline from the repository root:

```sh
trust compare 0d989a7b-da5b-45bb-afde-03b55627365a 9a53c912-6583-4880-b6bb-a5ad3ba0d9fc
```

The [Sol record](runs/0d989a7b-da5b-45bb-afde-03b55627365a.json) and [Astra record](runs/9a53c912-6583-4880-b6bb-a5ad3ba0d9fc.json) contain predictions, observations, runner outcomes, model configuration, input digests and decisions. The published copies omit the adapter's local version. Their checksums cover that edit. To obtain new live runs, explicitly select the `sol` or `astra` profile:

```sh
trust eval run components/support-ticket-triage/trust.yaml --profile sol
trust eval run components/support-ticket-triage/trust.yaml --profile astra
```

Live runs require an authenticated Codex CLI. Repository CI replays committed outputs offline. [Codex non-interactive mode](https://developers.openai.com/codex/noninteractive/)
