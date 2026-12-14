# Six ways to test a claim

Run these examples from the [0.3.3 source checkout](https://github.com/NicolasYusim/TRUST-AI-Engineering/tree/v0.3.3) with the package installed. They use synthetic cases.

| Question | Reproduction |
| --- | --- |
| Can model bytes change without changing four labels? | `trust demo` |
| Does adding an input expose a regression? | `trust demo --fifth-case` |
| Does better routing clear an 80% threshold? | `python case-studies/stratified/replay.py --check` |
| Can the same ticket operation run twice? | `trust runtime demo components/support-ticket-triage/trust.yaml` |
| What happens when an exception expires? | `python -m unittest discover -s tests -p test_framework.py -k exception_expiry` |
| Do two archived configurations disagree? | Run the comparison below. |

```sh
trust compare 0d989a7b-da5b-45bb-afde-03b55627365a 9a53c912-6583-4880-b6bb-a5ad3ba0d9fc
```

The two archived profiles agree on 16 tickets. These examples do not establish a ranking on future requests. [Explore the interactive replay](https://nicolasyusim.github.io/TRUST-AI-Engineering/#experiments) or [read the fifth case](https://github.com/NicolasYusim/TRUST-AI-Engineering/blob/v0.3.3/docs/fifth-case.md).
