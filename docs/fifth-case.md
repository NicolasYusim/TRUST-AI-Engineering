# Four cases passed. Then came the fifth.

Run a small linear classifier against four fixed inputs. The rule is simple. If the first number is larger, return positive. If the second is larger, return negative. Send ties to review.

```sh
uvx --from trust-ai-engineering trust demo --fifth-case
```

| Input | Original score | Changed score | Expected |
| --- | ---: | ---: | --- |
| [2, 1] | 1 | 3 | positive |
| [0, 3] | −3 | −7 | negative |
| [1, 1] | 0 | 0 | review |
| [−2, −4] | 2 | 1 | positive |
| **[−2, −3]** | **1** | **−1** | **positive** |

## Two separate failures

1. Change the weights from `[1, -1]` to `[3, -2]` and the bias from 0 to −1. The original four labels and both tests still pass. The bytes of `model.json` changed. The old report no longer matches its input.
2. Evaluate the changed classifier on the same four inputs. The report now matches and the gate passes.
3. We add a fifth input and repeat the evaluation. Its expected label is positive. The changed model computes −6 + 6 − 1 and returns negative. With accuracy at 4/5, the required 100% threshold and one unit test fail.

The author supplied the fifth example. The verifier checks declared inputs and thresholds. It cannot discover a case that nobody supplied.

Use `trust demo --fifth-case --json` to inspect the recorded decisions, hashes and test counts used by the website. The original `trust demo` still doubles the weights and leaves the decision boundary intact. Both demos use the packaged Python classifier. The separate [micrograd reproduction](../case-studies/external/micrograd/README.md) uses an independent upstream checkout.
