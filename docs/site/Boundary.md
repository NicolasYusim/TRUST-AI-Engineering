# Read the two decision lines

[Open the fifth case](https://nicolasyusim.github.io/TRUST-AI-Engineering/#boundary)

The pale line marks x − y = 0. The amber line marks 3x − 2y − 1 = 0. A zero score goes to review. A positive score predicts positive. The four original points keep their labels.

| Pair | Original | Changed |
| --- | ---: | ---: |
| [2, 1] | 1 | 3 |
| [0, 3] | −3 | −7 |
| [1, 1] | 0 | 0 |
| [−2, −4] | 2 | 1 |
| [−2, −3] | 1 | −1 |

We supplied the coral point. The model makes one mistake on five examples. The saved evaluation can be current and the accuracy gate can still fail. Run `trust demo --fifth-case --json` to reproduce all four states. The browser replays recorded Python outcomes.

[Try doubling the weights instead](https://nicolasyusim.github.io/TRUST-AI-Engineering/#demo)
