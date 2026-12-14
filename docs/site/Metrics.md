# Choose a metric that answers the question

Accuracy counts matching labels. Precision asks how many positive predictions were right. Recall asks how many expected positives were found. F1 combines precision and recall. Case scores are ratios in [0, 1]. A scorer for labels cannot measure dollars, milliseconds or tokens. Use a measured producer aggregate for those quantities. A producer aggregate does not satisfy independent scoring.

## Empty classes

Four correct negatives can give perfect accuracy while providing no evidence about positive cases. In binary scoring, support counts expected positives. In multiclass scoring, the minimum applies to each observed or declared class in the selected dataset or cohort. The historical averaging rule still uses the observed classes.

```json
{
  "metrics.recall": {
    "scope": "dataset",
    "comparator": ">=",
    "threshold": 0.95,
    "scorer": "recall",
    "average": "binary",
    "positive_label": "review",
    "zero_division": "error",
    "min_support": 10
  }
}
```

For example, if a dataset has 100 cases and the model predicts 8 positives, `case_count` is 100 and the positive class precision denominator is 8. Its support is the number of expected positives. With `zero_division` set to 1, an absent class can score 1 when its denominator is zero. A minimum support blocks that empty class.

Omit `min_support` to retain the previous behavior. A zero denominator uses the declared 0, 1 or error policy. Review warnings even for a passing gate. The required-run JSON includes the averaging rule and per-class support, denominator, TP, FP, FN and TN. The public report hides label text.

[Connect a reviewed dataset](Integrations.md) · [Investigate a failure](Troubleshooting.md)
