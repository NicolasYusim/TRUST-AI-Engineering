# Check a pull request with GitHub Actions

Save this workflow in `.github/workflows/trust.yml`. Use a Linux runner and Python 3.10 or later. Install your project's dependencies, including pytest if needed, before the check. The action runs the CLI from the selected T.R.U.S.T. revision, so it needs no package download.

```yaml
name: Check AI evidence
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
      # Install your project and test dependencies here.
      - uses: NicolasYusim/TRUST-AI-Engineering@v0.3.2
        id: trust
        with:
          sarif: 'true'
          timeout: '120'
          run-source: 'auto'
      - uses: actions/upload-artifact@v4
        if: ${{ !cancelled() && steps.trust.outputs.json-path != '' }}
        with:
          name: trust-decision
          path: |
            ${{ steps.trust.outputs.json-path }}
            ${{ steps.trust.outputs.sarif-path }}
```

The timeout applies to each test or collection command and defaults to 60 seconds (1–86400). Use `run-source` to choose `auto`, `published` or `local` for required runs.

The action runs `trust check` at the checkout root. It returns the CLI exit status and adds counts to the job summary. JSON is always requested. Setting `sarif` to `'true'` also produces a SARIF file. The last step above saves both files, including failed decisions. Remove that step to keep reports on the runner. Uploading alerts to Code Scanning is a separate step with its own permissions. See the [reference workflow](../.github/workflows/ci.yml).

To verify [signed records](provenance.md), set `require-signature` to an independently provisioned OpenSSH allowed signers file on the runner. Supply `require-run` and check out the signed commit. The Action never needs a private key.

## Pin components and measurement contracts

After [migrating the results and reviewing the inventory](verification.md), set `require-inventory: 'true'` and `require-measurements: 'true'` under `with`. Both inputs default to `'false'`. The first requires the inventory file even if a change removes it. The second rejects legacy results missing measurement contracts.

Set `require-explicit-controls: 'true'` to require explicit test IDs for executable controls on high and critical risk components. This option defaults to `'false'`.

## Require specific evaluation records

The optional `require-run` input accepts one `component:profile=run-id` per line. This example uses the two reviewed records in the T.R.U.S.T. checkout. Substitute your own component, profiles and records in another repository.

```yaml
with:
  public: 'true'
  require-dataset: 'true'
  require-independent-scoring: 'true'
  require-run: |
    support-ticket-triage:sol=0d989a7b-da5b-45bb-afde-03b55627365a
    support-ticket-triage:astra=9a53c912-6583-4880-b6bb-a5ad3ba0d9fc
```

All three switches default to `false`. Use `public` for pseudonymous pytest parameters. The two scoring options require at least one selected run. Together they require reviewed case coverage and independent calculation of every gate. The action writes `gh-RUN_ID-ATTEMPT` to the JSON invocation ID and SARIF automation ID. Each check also has a distinct UUID.

Supply each [record](evaluation-runs.md#require-a-specific-run-in-ci) in the checkout before this step. Every requested run must match its profile and pass. The action never generates a new evaluation.

## Review the trust boundary

The checked-out project controls its test code. Run fork pull requests with read-only permissions and without secrets on disposable runners. Avoid privileged pull request workflows that execute the contributor's code. Protect your required checks and reviewed records separately. For immutable action selection, pin the full commit SHA of the reviewed release. Review report contents before sharing them, especially parameterized test IDs and data supplied by manifests.

## Signed records and report freshness

Set `require-signature` to the runner path of an independently provisioned allowed signers file. The default `signature-mode` is `exact-commit`. For `verified-inputs`, fetch the original signed commit too, for example with `fetch-depth: 0` on checkout. See [verification modes](provenance.md#verify-a-record-committed-later).

The action uses a new report directory for each call and checks the invocation ID, exit decision and matching SARIF UUID before rendering the summary. For custom workflows use a fresh directory, check the exit status and compare the invocation ID. A protected input or unwritable destination cannot be replaced by a failure report.
