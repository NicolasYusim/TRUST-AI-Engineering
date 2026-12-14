# Troubleshooting

## A model changed but the tests still pass

Run `trust explain model.json`. Check whether the saved fingerprint belongs to the reviewed version. Rerun the evaluation after reviewing the change. Add a boundary case if you suspect that the existing dataset misses the difference.

## The ordinary check passes after a prompt edit

A protocol may belong only to a particular evaluation profile. Use `trust explain` on the changed file and add `--require-run COMPONENT:PROFILE=RUN_ID` to the repository check. The verifier reads that record offline.

## A record is ambiguous

Review the local and published copies before selecting `--run-source local` or `--run-source published`. A failed decision can still carry the validated digest of a stale record.

## Python cannot import trustlib

A pipx install isolates the CLI. Install the package in the same environment as the evaluation script. [Create a local example](Quickstart.md).

## The inventory is missing or changed

Generate a candidate with `trust inventory`. Compare it to the previous file, review each addition and removal, then commit the intended contents of `.trust/inventory.json` before using `--require-inventory`.

## A file was skipped during privacy review

Inspect its contents and metadata separately. Avoid sharing raw logs or an archive of the working directory. [Privacy checklist](Privacy.md).

## A published record cannot be read

An incomplete archive warning in `trust explain` means some dependencies may be missing from its output. Inspect the damaged JSON separately. Use `trust verify MANIFEST --run-id ID` to decide whether a particular record can be trusted. A damaged required record still blocks verification.
