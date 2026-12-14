# Bring your existing evaluations

```sh
trust import promptfoo results.json
trust import deepeval test-run.json
```

The import reports counts and a hash of the source. Errors count against the pass rate. Treat the summary as a producer claim. Independent verification needs the reviewed labels and individual predictions.

Promptfoo accepts supported JSON exports and JSONL, including a single result row. DeepEval requires a single population with consistent boolean outcomes. Ambiguous fields, conflicting outcomes and conversational populations are unsupported.

## Score a classifier

Use a gate like this inside a protocol with a reviewed dataset. Choose a positive label in that dataset's vocabulary.

```json
{
  "metrics.f1": {
    "comparator": ">=",
    "threshold": 0.9,
    "scope": "dataset",
    "scorer": "f1",
    "average": "binary",
    "positive_label": "approved",
    "zero_division": "error",
    "min_support": 10
  }
}
```

This example requires ten expected `approved` cases in scope. Set a minimum appropriate to the dataset. For multiple classes, choose `micro`, `macro` or `weighted` and omit `positive_label`. Set `zero_division` to 0, 1 or `"error"`. The verifier recomputes the score and checks the producer's number. [Review the arithmetic](https://github.com/NicolasYusim/TRUST-AI-Engineering/blob/v0.3.3/docs/verification.md#classification-metrics).

## Check export structure

Use `trust import promptfoo results.json --strict` or `trust import deepeval results.json --strict`. Strict mode rejects malformed grading fields, conflicting populations and ambiguous metric aliases. Provide boolean outcomes in a supported shape. An import remains unverified. [Choose a metric and a minimum support](Metrics.md).
