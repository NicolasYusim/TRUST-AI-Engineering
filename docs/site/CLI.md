# Choose the right check

| Goal | Command |
| --- | --- |
| Replay the original experiment | `trust demo` |
| Inspect the new replay | `trust demo --fifth-case --json` |
| Create a complete example in an empty directory | `trust quickstart` |
| Initialize your own workspace | `trust init` |
| Collect a draft with hashed pytest parameters | `trust add src/agent.py --runner pytest --public` |
| Diagnose declarations before execution | `trust doctor --strict --privacy` |
| Inspect affected profiles | `trust explain evals/codex-triage/protocol.json` |
| Verify saved evidence and run required tests | `trust check` |
| Inspect a profile without invoking its producer | `trust eval preflight MANIFEST --profile NAME` |
| Require one exact profile in CI | `trust check --require-run COMPONENT:PROFILE=RUN_ID` |
| Compare archived cases | `trust compare RUN_ID_A RUN_ID_B` |

A new draft blocks the check until reviewed. A producer may call an external service. Check its source and configuration before `trust eval run`. An ordinary check does not automatically select the newest evaluation run.

## Investigate a failure

Start with the changed path. Verify the old and current digests, then check which evaluation declared the input. Choose the relevant record explicitly. When both local and published copies exist, automatic selection rejects conflicting records. Use `--run-source published` or `--run-source local` after review.

```sh
trust check --public --timeout 120 --json-out decision.json --sarif-out decision.sarif
```

Use the exit status for the CI decision. For fields and failure modes, see [diagnostics](https://github.com/NicolasYusim/TRUST-AI-Engineering/blob/v0.3.2/docs/diagnostics.md).
