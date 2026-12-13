# Where the local classifier misses

From the repository root, run `python3 case-studies/stratified/replay.py --check`. It uses temporary local profiles, the two [reference classifiers](../../examples/testability/correct.py) and a [fixed protocol](protocol.json). No account or external model is involved.

Each of the three strata contains eight tickets per destination, including manual review. Two phrasings per destination appear in four sentence frames. The [120 cases](cases.json) share templates and vocabulary. They exercise routing rules and abstentions. They provide no estimate of production performance.

| Correct predictions | Baseline | Candidate |
| --- | ---: | ---: |
| Direct requests | 24/40 | 40/40 |
| Mixed signals | 16/40 | 40/40 |
| Indirect wording | 8/40 | 8/40 |
| Total | 48/120 | 88/120 |
| Required reviews routed automatically | 8/24 | 0/24 |

Both fail the minimum accuracy of 80%. Only the candidate clears the maximum unsafe routing rate of 5%. It recognizes the added keywords, yet it sends all indirect requests to review, including 32 tickets with a specific destination.

The [summary](summary.json) includes paired disagreements and 95% Wilson intervals. The intervals illustrate binomial uncertainty under an independence assumption that repeated templates violate. Even under that assumption, zero unsafe routes among 24 review cases gives an upper limit near 14%. The replay checks the saved numbers and decisions, excluding variable IDs and timings. A successful replay reproduces both failed quality decisions.
