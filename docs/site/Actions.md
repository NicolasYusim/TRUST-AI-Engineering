# Check each pull request

In a project with a working local check, add this workflow under `.github/workflows/`. Install your project's test dependencies before the final step.

```yaml
name: AI evidence
on: pull_request
permissions:
  contents: read
jobs:
  evidence:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - uses: actions/setup-python@v5
        with:
          python-version: '3.13'
      - uses: NicolasYusim/TRUST-AI-Engineering@v0.3.3
        with:
          public: 'true'
          timeout: '120'
          run-source: 'auto'
          sarif: 'true'
```

## Select the evidence

Use `require-run` for a particular component, profile and run ID. Select `published` to read only reviewed records under `case-studies/runs`. For independently scored results enable both `require-dataset` and `require-independent-scoring` with that run.

Generate a pin with `trust inventory`, review it, commit it at `.trust/inventory.json`, then enable `require-inventory`. In a Git checkout the file has to match the committed contents.

The check executes project tests. Keep credentials out of untrusted pull requests. Read the [full Action guide](https://github.com/NicolasYusim/TRUST-AI-Engineering/blob/v0.3.3/docs/github-action.md) before uploading reports.
