# Ticket routing with revocable evidence

The SQLite adapter controls one effect, changing a local ticket's queue. Embed `trustlib.runtime.TicketRuntime` in a trusted application. The host authenticates the actor and protects the database, deployment checkout and run archive. Keep the reviewed files fixed for the duration of an operation. Policy and revocation updates go through the controller. Its SQLite transaction serializes those updates with the local ticket write.

```sh
trust runtime demo components/support-ticket-triage/trust.yaml
```

The demo generates two offline evaluations, creates a temporary database, revokes the first claim before execution and verifies that the ticket stays in intake. It issues a permit from the second run, commits the transfer, drops the caller's reply and opens a fresh connection. Reconciliation reads the original receipt. Repeating the operation returns that receipt. The log contains one effect.

## Integration

```python
from pathlib import Path
from trustlib.runtime import TicketRuntime

controller = TicketRuntime(Path("tickets.sqlite3"), Path.cwd())
manifest = "components/support-ticket-triage/trust.yaml"
try:
    # Operator actions
    controller.add_ticket("demo", "T1", "intake")
    controller.grant("router", "demo", "billing", manifest, "offline")
    revision = controller.register(manifest, verified_run_id)
    permit = controller.permit(revision, "router", "demo", "T1", "billing")

    # The host supplies the authenticated identity.
    receipt = controller.execute(permit, "router", "demo", "T1", "billing", "request-42")
finally:
    controller.close()
```

A claim keeps the verified revision, run digest and complete evaluation configuration digest. Revocation retains this history and records an operator reason. Re-registering the same run returns the same revision. A superseding evaluation gets its own revision and permit.

At execution, the controller checks the current grant version, tenant, actor, resource, parameters, expiry and claim applicability in a write transaction. It commits the queue change, permit consumption, receipt and audit event together. Reissuing an operator grant invalidates permits tied to its previous version. The operation key is scoped to actor and tenant and bound to its permit and payload.

Following a lost reply, `reconcile(actor, tenant, key)` returns `confirmed` with the receipt, `absent` after a successful read with no row, or `outcome_unknown` if the store cannot be read. An unknown outcome calls for another reconciliation. Remote services would need an adapter with their own idempotency and reconciliation mechanisms.

Each permit also records the ticket revision. A successful transfer increments that revision in the same transaction. Any other permit issued for the previous state is stale, even if the queue later changes back. A retry with the original operation key can still recover the receipt.

## Upgrading the store

Stop older writers and back up the dedicated SQLite store before opening it with 0.2.9. The controller upgrades store versions 0 through 2 to `PRAGMA user_version=3` in one transaction. Keep older binaries away from an upgraded store.

Version 2 could not distinguish a signed registration from an unsigned one. Migration retires its outstanding permits. All legacy claims need explicit re-registration under the intended trust settings before new work. Registering a legacy claim retires any remaining permits for it. Receipts, revocations and events survive the upgrade.

The controller stores the required checks, policy digest, signature mode and verified attestation identity with each claim. It stores no signer file path. Reopen a signed store with the same verification requirements and a currently trusted key. Removing the signature or omitting required trust configuration blocks both permit issuance and execution. Register a new evaluation to change a signed claim's requirements.

When revision columns are missing, the controller closes all outstanding permits. A store opened by 0.2.5 can carry a default revision of zero even after a later upgrade to 0.2.6. In these stores every outstanding zero-revision permit is ambiguous, including genuine first permits. The migration retires them once. It preserves later revisions, completed operations and receipts. Check the `permit_invalidated` events, review the current queue and issue fresh permits where needed.

A run identifies its verified manifest. Equivalent relative paths return one claim ID. Historical claim IDs remain available for receipts and revocation of any alias blocks the same run. Use the controller for every ticket update.
