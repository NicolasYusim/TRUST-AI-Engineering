# Sign and verify evaluation runs

Use this optional check when a reviewer needs to know which trusted evaluator accepted a measurement for a specific Git revision. The ordinary run digest detects changed bytes. An OpenSSH signature also requires a key accepted by the verifier.

## Trust setup

Use Git and an OpenSSH installation with `ssh-keygen -Y sign` and `-Y verify`. Keep a dedicated signing key outside the project, available only to a trusted evaluator. Supply an independently managed allowed signers file with a line of the form `trust-evaluator ssh-ed25519 PUBLIC_KEY_BASE64`. Use the public key body in place of the placeholder. Pin this file outside the change under review. Never pass signing credentials to a pull request, producer or test runner.

## Sign an existing measurement

From the repository root, set `MANIFEST`, `RUN_ID` and `SIGNING_KEY`. Use a clean checkout of the commit containing the measured inputs. Transfer the private measurement separately to the trusted signer. Review the evaluation, then run

```sh
trust eval sign "$MANIFEST" --run-id "$RUN_ID" --key "$SIGNING_KEY" --evaluator-version 1.0
```

The signer rechecks the decision and approvals, compares declared inputs with committed bytes and creates `run.attestation.json` beside the private `run.json`. A published record uses `<id>.attestation.json`. Existing attestations are never overwritten. The signed statement includes the run ID, digest, Git commit, numeric evaluator version, CLI version and, on GitHub Actions, the invocation ID. It omits the workstation, key path, email and raw outputs. The signature identifies a public key. Review that link before sharing it.

## Enforce a signature

Check out the signed commit and restore both files. Set `ALLOWED_SIGNERS` to the trusted file.

```sh
trust verify "$MANIFEST" --run-id "$RUN_ID" --require-signature "$ALLOWED_SIGNERS"
trust check --require-run "$COMPONENT:$PROFILE=$RUN_ID" --require-signature "$ALLOWED_SIGNERS"
```

To enforce verification in the ticket runtime too, add `"required_run_checks": ["dataset", "independent_scoring", "signature"]` to the appropriate tier or authority rule. The two lists combine. Each item is optional. With any rule active, `check` requires a selected run for every affected component. Use `TicketRuntime(database, root, allowed_signers=path)` to require signatures on all claims or supply `TRUST_ALLOWED_SIGNERS` when the policy requests one. The authority rechecks evidence at registration, permit issuance and execution. Run policy applies to consumption. Producing a record alone grants no authority.

A signature attests to the signer's statement. It cannot establish that the producer was honest, that the claimed CI job ran the evaluation, or that a signer is still authorized outside the supplied trust file. The CI ID is a signed assertion. Verify the job independently. The default `exact-commit` mode requires the signed revision at HEAD. Existing unsigned records work under the default policy. Keep private records and keys out of source archives.

## Verify a record committed later

If a second commit adds the reviewed record or documentation, fetch the signed commit into the verifier's local Git history and run

```sh
trust verify "$MANIFEST" --run-id "$RUN_ID" --require-signature "$ALLOWED_SIGNERS" --signature-mode verified-inputs
trust check --require-run "$COMPONENT:$PROFILE=$RUN_ID" --require-signature "$ALLOWED_SIGNERS" --signature-mode verified-inputs
```

This mode requires a trusted signature. The verifier checks the original Git object and compares the bytes of the manifest, every declared input, exception records and approval evidence against the checkout. Missing Git objects or changed bytes fail verification. Unrelated files and commit ancestry are outside this check. The same flags work with `compare` for both runs. The Python runtime accepts `signature_mode="verified-inputs"`.

The JSON decision includes `signature_verified` and `verification_mode` per required run. Successful signature verification adds the signed commit, evaluator and tool versions, attestation digest and optional signed invocation ID. These fields describe the original evaluation. The top-level invocation ID identifies the current check.
