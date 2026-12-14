# Share a check safely

Before publishing, use synthetic labels, neutral pytest IDs and relative paths. Review raw runs separately. Keep them out of Git and release archives.

```sh
trust doctor --strict --privacy
trust privacy --staged
trust privacy settings.toml
```

The staged check reads the index. It reports locations and categories without printing matched values. Binary, unreadable and oversized files require separate inspection. Inspect the history, media metadata, release assets and CI logs independently.

## Upgrade from 0.3.2

No storage changes are required. On timeout the runner now stops its process group on POSIX. Windows attempts to terminate the process tree. Keep long-running services separate from your tests.

## Upgrading from 0.3.0

Existing manifests, signed records and literal test IDs can remain in place. Use `trust add --runner pytest --public` with the source path for new public drafts. Parameter digests are stable and can be guessed for predictable inputs. A hash is no substitute for synthetic data.

Check that the metric names reflect what the producer measures. Correct a mismatched scorer before generating a new run. Keep the historical record intact. The 0.3.3 release does not change the SQLite schema. Back up the store before any upgrade from older versions.

[Read the migration guide](https://github.com/NicolasYusim/TRUST-AI-Engineering/blob/v0.3.3/docs/migration-0.2.md).

## Upgrade from 0.3.1

Retain valid manifests, historical runs and the SQLite store. Preflight each active profile. If a reserved measurement key uses a classification scorer, correct the declaration, review the measurement method and create a new run. Never relabel an existing record. The scanner now recognizes additional password settings, bare private IPv4 addresses and local host names. Review synthetic matches in context.
