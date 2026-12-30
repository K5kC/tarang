# Tarang publishing work

## P0 · Release blockers

- [x] Support date-only YAML metadata at midnight, including quoted dates and timestamps with seconds. Preserve minute timestamps and reject malformed dates. Covered by synthetic frontmatter tests.

- [x] Require a boolean publication flag at discovery, graph traversal and emission. Keep fallback-only targets private.
- [x] Validate managed roots, ambiguous source names, manual writers and flattened problem paths. Stage exports and test rollback.
- [x] Add explicit doctor, validate and raw diff commands plus isolated regression tests.
- [x] Reconcile seven manual and APNotes owners for the array, linked list, queue, stack, Java introduction, Java interfaces and System Design indexes. APNotes `6df66505b5` preserved the missing explanations and Koshika `3b143c7` retired the redundant manual files. Read-only validation passed on the working tree. Validate the exact release snapshot again before publishing.
- [ ] Review previously emitted fallback-only notes with the vault owner. Check inbound links and intended public replacements before authorizing removal from any downstream store. Do not enable publication merely to keep a stale route.
- [ ] Compare a clean disposable export against the expected post-processed tree. Verify problem flattening, restored Excalidraw PNGs and stale D1/R2 keys before any real publish.

## P1 · Review workflow

- [x] Remove the private `## Original Problem` section during the export and stop if any of it is left. Coordinate rollout with all downstream readers before restoring references. See [the handoff](docs/HANDOFF_PRIVATE_SECTIONS.md).
- [ ] Add note and section previews backed by the full ownership index. Keep unrelated content outside their write scope.
- [ ] Reconcile route and asset manifests with Prabha after downstream transforms. Distinguish moved routes from deletes and check redirects.
- [ ] Replace template packaging with verified dependencies and a reproducible test runner. Migrate callers to explicit export before changing the no-argument default.

## P2 · Resilience

- [ ] Add an interprocess export lock and test interrupted installation recovery. Document storage requirements for a full staged export.
- [ ] Benchmark large-vault validation and cache metadata only with reliable invalidation.
