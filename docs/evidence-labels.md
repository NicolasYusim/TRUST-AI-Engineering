# Evidence labels for operational numbers

Every operational numeric claim or setting must declare a basis. This includes
thresholds, timeouts, rates, budgets, sample sizes, cost claims, and claimed
improvements.

| Label | Meaning | Required metadata |
|---|---|---|
| `measured` | Reproduced on a declared suite or observed population | Evidence path and result key, population, date, observed value and unit. Operational settings also name the measurement method. |
| `illustrative` | Demonstrates mechanics only | Rationale that it is not a recommendation |
| `recommended_default` | Starting value pending local calibration | Rationale, owner, review condition |
| `externally_sourced` | Taken from a dated primary source | Source URL and verification date |

## Manifest representation

```json
{
  "value": 2500,
  "unit": "ms",
  "basis": "recommended_default",
  "rationale": "Starting SLO for the reference component.",
  "owner": "support-platform",
  "review_condition": "Review after the first traffic measurement."
}
```

A blocking metric uses the same convention:

```json
{
  "comparator": ">=",
  "threshold": 0.92,
  "observed": 0.94,
  "unit": "ratio",
  "basis": "measured",
  "evidence": "case-studies/results/support-answer-generator.json",
  "result_key": "metrics.groundedness",
  "test_ids": ["test_answers.AnswerTests.test_groundedness_gate"]
}
```

For a blocking metric, the verifier resolves the named result, compares it with
`observed`, checks the threshold and requires a passing outcome for each
declared test. Each result artifact records a per-component fingerprint.

For an operational setting with `basis: measured`, `value` is the selected
limit and `observed` is the measured number that informed it. For example, a
200 ms target can cite an observed p95 of 160 ms. The manifest gives the path
in `evidence` and a dotted `result_key`. At that key the JSON artifact contains
an object such as the following.

```json
{"value": 160, "unit": "ms", "method": "95th percentile", "population": "Synthetic checkout requests", "evaluated_at": "2026-12-11"}
```

The verifier compares the finite numeric value and all four metadata fields.
The rationale explains how the owner chose the limit. A runnable example
measures forward calls per input. [Classifier contract](../case-studies/external/micrograd/trust.yaml)

## Scope

Evidence labels apply to operational recommendations and performance claims.
They are not required for dates, versions, identifiers, list numbering, or
literal fixture values that are not presented as transferable claims.
