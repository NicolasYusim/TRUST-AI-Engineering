"""Trusted local controller for one operation: changing a ticket's queue.

The embedding service authenticates actors and owns this database, the verified
checkout and the run store. Only the operator may administer policy and claims.
"""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from .runs import digest, local_file, verify_run


class Denied(ValueError):
    pass


SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
 tenant TEXT, ticket TEXT, queue TEXT NOT NULL, PRIMARY KEY (tenant, ticket));
CREATE TABLE IF NOT EXISTS grants (
 actor TEXT, tenant TEXT, queue TEXT, manifest TEXT NOT NULL, profile TEXT NOT NULL, version TEXT NOT NULL,
 PRIMARY KEY(actor, tenant, queue));
CREATE TABLE IF NOT EXISTS claims (
 id TEXT PRIMARY KEY, manifest TEXT NOT NULL, profile TEXT NOT NULL, run_id TEXT NOT NULL,
 digest TEXT NOT NULL, subject TEXT NOT NULL, revoked TEXT, UNIQUE(manifest, run_id));
CREATE TABLE IF NOT EXISTS permits (
 id TEXT PRIMARY KEY, claim TEXT NOT NULL REFERENCES claims(id), actor TEXT NOT NULL,
 tenant TEXT NOT NULL, ticket TEXT NOT NULL, queue TEXT NOT NULL,
 grant_version TEXT NOT NULL, expires REAL NOT NULL, consumed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS operations (
 actor TEXT, tenant TEXT, op_key TEXT, permit TEXT NOT NULL REFERENCES permits(id),
 ticket TEXT NOT NULL, queue TEXT NOT NULL, PRIMARY KEY(actor, tenant, op_key));
CREATE TABLE IF NOT EXISTS events (
 sequence INTEGER PRIMARY KEY, at TEXT NOT NULL, event TEXT NOT NULL,
 object_id TEXT NOT NULL, detail TEXT NOT NULL);
"""


class TicketRuntime:
    def __init__(self, database: Path, root: Path, *, allowed_signers=None, signature_mode="exact-commit"):
        self.signature_mode = signature_mode
        self.allowed_signers = allowed_signers
        self.root = root.resolve()
        self.db = sqlite3.connect(database, timeout=15, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        try:
            with self.transaction():
                self._migrate()
        except BaseException:
            self.close()
            raise

    def _migrate(self):
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > 3:
            raise ValueError("unsupported ticket store version")
        if version == 3:
            return
        # executescript would commit the transaction before running the DDL.
        for statement in SCHEMA.split(";"):
            if statement.strip():
                self.db.execute(statement)
        missing_revision = False
        for table, field, default in (("tickets", "revision", 0), ("permits", "ticket_revision", -1)):
            if field not in {row["name"] for row in self.db.execute(f"PRAGMA table_info({table})")}:
                self.db.execute(f"ALTER TABLE {table} ADD COLUMN {field} INTEGER NOT NULL DEFAULT {default}")
                missing_revision = True
        # 0.2.5 assigned zero to inherited permits. 0.2.6 kept this default
        # when both columns existed. Only its own -1 default excludes that path.
        default = next(row["dflt_value"] for row in self.db.execute("PRAGMA table_info(permits)")
                       if row["name"] == "ticket_revision")
        if missing_revision or default != "-1":
            outstanding = self.db.execute(
                "SELECT id FROM permits WHERE consumed=0 AND (? OR ticket_revision<=0)", (missing_revision,)
            ).fetchall()
            for row in outstanding:
                self.db.execute("UPDATE permits SET consumed=1 WHERE id=?", (row["id"],))
                self._log("permit_invalidated", row["id"], "ticket revision ambiguous at migration")
        # A verified run UUID already binds the canonical manifest. Keep historical
        # rows for receipts and share revocation across all old path aliases.
        self.db.execute("CREATE INDEX IF NOT EXISTS claims_run ON claims(run_id)")
        self.db.execute("CREATE TABLE IF NOT EXISTS claim_checks ("
                        "claim TEXT PRIMARY KEY REFERENCES claims(id), verification TEXT NOT NULL)")
        # v2 did not record the caller's trust requirements. A historic receipt
        # remains valid, but a pending side effect needs fresh authorization.
        if version == 2:
            self._retire_permits()
        self.db.execute("PRAGMA user_version=3")

    def _retire_permits(self, claim=None):
        pending = self.db.execute("SELECT id FROM permits WHERE consumed=0 AND (? IS NULL OR claim=?)",
                                  (claim, claim)).fetchall()
        for row in pending:
            self.db.execute("UPDATE permits SET consumed=1 WHERE id=?", (row["id"],))
            self._log("permit_invalidated", row["id"], "claim verification requirements changed")

    def _verify(self, manifest, run_id):
        verification = {}
        record = verify_run(self.root, manifest, run_id, allowed_signers=self.allowed_signers,
                            signature_mode=self.signature_mode, verification=verification)
        # The v3 store pins verification semantics. A report also describes its file location.
        for field in ("source", "run_sha256", "approval_digest", "policy_checks", "applied_checks"):
            verification.pop(field, None)
        return record, json.dumps(verification, sort_keys=True)

    def _requirements(self, revision):
        row = self.db.execute("SELECT verification FROM claim_checks WHERE claim=?", (revision,)).fetchone()
        return row["verification"] if row else None

    def close(self):
        self.db.close()

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def _log(self, event, object_id, detail):
        self.db.execute("INSERT INTO events(at,event,object_id,detail) VALUES (?,?,?,?)",
                        (dt.datetime.now(dt.timezone.utc).isoformat(), event, object_id, detail))

    def add_ticket(self, tenant, ticket, queue):
        self.db.execute("INSERT INTO tickets(tenant,ticket,queue) VALUES (?,?,?)", (tenant, ticket, queue))

    def _manifest(self, manifest):
        return local_file(self.root, manifest).relative_to(self.root).as_posix()

    def grant(self, actor, tenant, queue, manifest, profile):
        manifest = self._manifest(manifest)
        with self.transaction():
            self.db.execute("INSERT OR REPLACE INTO grants VALUES (?,?,?,?,?,?)",
                            (actor, tenant, queue, manifest, profile, str(uuid.uuid4())))
            self._log("grant", actor, json.dumps([tenant, queue, manifest, profile]))

    def withdraw(self, actor, tenant, queue):
        with self.transaction():
            self.db.execute("DELETE FROM grants WHERE actor=? AND tenant=? AND queue=?", (actor, tenant, queue))
            self._log("withdraw", actor, json.dumps([tenant, queue]))

    def register(self, manifest, run_id):
        record, verification = self._verify(manifest, run_id)
        if record["status"] != "passed":
            raise Denied("evaluation failed its gates")
        spec = record["spec"]
        manifest = spec["manifest"]
        with self.transaction():
            existing = self.db.execute(
                "SELECT id, digest FROM claims WHERE run_id=? ORDER BY rowid LIMIT 1", (run_id,)
            ).fetchone()
            if existing:
                revision = existing["id"]
                if existing["digest"] != record["sha256"]:
                    raise Denied("claim evidence has changed")
                previous = self._requirements(revision)
                if previous == verification:
                    return revision
                if previous and json.loads(previous)["signature_verified"]:
                    raise Denied("signed claim requirements changed. Register a new run")
                self._retire_permits(revision)
            else:
                revision = str(uuid.uuid4())
                self.db.execute("INSERT INTO claims VALUES (?,?,?,?,?,?,NULL)",
                                (revision, manifest, spec["profile_name"], run_id, record["sha256"], digest(spec)))
            self.db.execute("INSERT OR REPLACE INTO claim_checks VALUES (?,?)", (revision, verification))
            self._log("claim_verified", revision, run_id)
        return revision

    def revoke(self, revision, reason):
        if not reason.strip():
            raise ValueError("revocation requires a reason")
        with self.transaction():
            changed = self.db.execute("UPDATE claims SET revoked=? WHERE id=? AND revoked IS NULL", (reason, revision))
            if not changed.rowcount:
                raise Denied("claim missing or already revoked")
            self._log("claim_revoked", revision, reason)

    def _authorize(self, revision, actor, tenant, ticket, queue):
        claim = self.db.execute("SELECT * FROM claims WHERE id=?", (revision,)).fetchone()
        if not claim:
            raise Denied("unknown claim revision")
        revoked = self.db.execute("SELECT revoked FROM claims WHERE run_id=? AND revoked IS NOT NULL LIMIT 1",
                                  (claim["run_id"],)).fetchone()
        if revoked:
            raise Denied(f"revoked claim {revision}: {revoked['revoked']}")
        grant = self.db.execute("SELECT version, manifest FROM grants WHERE actor=? AND tenant=? AND queue=? AND profile=?",
                                (actor, tenant, queue, claim["profile"])).fetchone()
        if not grant:
            raise Denied("no current grant for actor, tenant, queue and evaluation profile")
        if not self.db.execute("SELECT 1 FROM tickets WHERE tenant=? AND ticket=?", (tenant, ticket)).fetchone():
            raise Denied("unknown ticket in tenant")
        try:
            required = self._requirements(revision)
            if required is None:
                raise Denied("register the legacy claim again before authorizing")
            record, verified = self._verify(claim["manifest"], claim["run_id"])
            if verified != required:
                raise Denied("claim signature or verification requirements changed")
            granted_path = self._manifest(grant["manifest"])
        except (OSError, ValueError, KeyError) as exc:
            raise Denied(f"claim {revision} is stale: {exc}") from exc
        if granted_path != record["spec"]["manifest"]:
            raise Denied("grant belongs to another manifest")
        if record["sha256"] != claim["digest"] or digest(record["spec"]) != claim["subject"] or record["status"] != "passed":
            raise Denied("claim evidence has changed")
        return grant["version"]

    def permit(self, revision, actor, tenant, ticket, queue, ttl_seconds=60):
        if type(ttl_seconds) is not int or ttl_seconds < 1:
            raise ValueError("permit lifetime must be a positive integer")
        with self.transaction():
            version = self._authorize(revision, actor, tenant, ticket, queue)
            permit = str(uuid.uuid4())
            ticket_revision = self.db.execute("SELECT revision FROM tickets WHERE tenant=? AND ticket=?",
                                              (tenant, ticket)).fetchone()[0]
            self.db.execute("INSERT INTO permits(id,claim,actor,tenant,ticket,queue,grant_version,expires,ticket_revision) "
                            "VALUES (?,?,?,?,?,?,?,?,?)",
                            (permit, revision, actor, tenant, ticket, queue, version, time.time()+ttl_seconds, ticket_revision))
            self._log("permit_issued", permit, revision)
        return permit

    def receipt(self, actor, tenant, key):
        row = self.db.execute("SELECT * FROM operations WHERE actor=? AND tenant=? AND op_key=?", (actor, tenant, key)).fetchone()
        return dict(row) if row else None

    def reconcile(self, actor, tenant, key):
        """Resolve a missing reply by reading the authoritative local operation log."""
        try:
            receipt = self.receipt(actor, tenant, key)
        except sqlite3.OperationalError:
            return {"state": "outcome_unknown", "receipt": None}
        return {"state": "confirmed" if receipt else "absent", "receipt": receipt}

    def execute(self, permit, actor, tenant, ticket, queue, key):
        if not isinstance(key, str) or not key.strip():
            raise Denied("operation requires an idempotency key")
        denial = None
        with self.transaction():
            try:
                previous = self.receipt(actor, tenant, key)
                if previous:
                    if (previous["permit"], previous["ticket"], previous["queue"]) != (permit, ticket, queue):
                        raise Denied("operation key is bound to another payload")
                    return previous
                row = self.db.execute("SELECT * FROM permits WHERE id=?", (permit,)).fetchone()
                if not row or tuple(row[k] for k in ("actor", "tenant", "ticket", "queue")) != (actor, tenant, ticket, queue):
                    raise Denied("permit scope mismatch")
                current = self._authorize(row["claim"], actor, tenant, ticket, queue)
                if current != row["grant_version"]:
                    raise Denied("permit references a superseded grant")
                if row["consumed"] or row["expires"] <= time.time():
                    raise Denied("permit expired or consumed")
                changed = self.db.execute("UPDATE tickets SET queue=?,revision=revision+1 "
                                          "WHERE tenant=? AND ticket=? AND revision=?",
                                          (queue, tenant, ticket, row["ticket_revision"]))
                if not changed.rowcount:
                    raise Denied("ticket changed since permit issuance")
                self.db.execute("UPDATE permits SET consumed=1 WHERE id=?", (permit,))
                self.db.execute("INSERT INTO operations VALUES (?,?,?,?,?,?)", (actor, tenant, key, permit, ticket, queue))
                self._log("ticket_routed", permit, key)
            except Denied as exc:
                denial = exc
                self._log("action_denied", permit, str(exc))
        if denial:
            raise denial
        return self.receipt(actor, tenant, key)


def demonstration(root, manifest, profile):
    """Exercise revocation and lost-reply recovery with the installed controller."""
    import tempfile
    from .runs import generate

    def new_revision():
        run = generate(root, manifest, profile)
        if run["status"] != "passed":
            raise ValueError(f"evaluation {run['run_id']} {run['status']}")
        return runtime.register(manifest, run["run_id"])

    with tempfile.TemporaryDirectory(prefix="trust-ticket-") as tmp:
        database = Path(tmp) / "runtime.sqlite3"
        runtime = TicketRuntime(database, root)
        try:
            runtime.add_ticket("example", "T1", "intake")
            runtime.grant("router", "example", "billing", manifest, profile)
            scope = ("router", "example", "T1", "billing")
            first = new_revision()
            permit = runtime.permit(first, *scope)
            runtime.revoke(first, "operator withdrew the reviewed evidence")
            try:
                runtime.execute(permit, *scope, "attempt-1")
            except Denied as exc:
                if "revoked claim" not in str(exc):
                    raise
            else:
                raise RuntimeError("revocation did not block the operation")
            before = runtime.db.execute("SELECT queue FROM tickets").fetchone()[0]
            second = new_revision()
            replacement = runtime.permit(second, *scope)
            runtime.execute(replacement, *scope, "attempt-2")  # Drop the reply.
        finally:
            runtime.close()
        runtime = TicketRuntime(database, root)
        try:
            outcome = runtime.reconcile("router", "example", "attempt-2")
            recovered = runtime.execute(replacement, *scope, "attempt-2")
            if outcome != {"state": "confirmed", "receipt": recovered}:
                raise RuntimeError("persisted operation could not be reconciled")
            effects = runtime.db.execute("SELECT COUNT(*) FROM operations").fetchone()[0]
            if before != "intake" or effects != 1 or recovered["queue"] != "billing":
                raise RuntimeError("ticket recovery invariant failed")
            return {"revoked_revision": first, "queue_after_denial": before, "new_revision": second,
                    "recovered_receipt": recovered, "effects": effects}
        finally:
            runtime.close()
