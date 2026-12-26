# Tarang

Tarang converts explicitly published APNotes Markdown and referenced assets into Koshika's intermediate site files. Prabha consumes the resulting content through a separate publishing process.

## Ownership

Author lessons in APNotes. Match the section and final slug, including `_index`. Keep legacy `manual-content` ownership explicit and resolve any conflict at its sources before exporting. Never patch generated Koshika pages or put lesson copies in Prabha. See [agent guidance](AGENTS.md) and the [review queue](todo.md).

## Local checks

Use a Python 3.10+ environment with python-frontmatter, python-slugify, PyYAML and pytest. Run from the Tarang root. The current Poetry metadata is an old template and does not install these runtime dependencies.

```sh
python -B src/hmain.py doctor
python -B src/hmain.py validate
python -B src/hmain.py diff
PYTHONPATH=src python -B -m pytest -o addopts= -p no:cacheprovider -q tests
```

These explicit inspection commands leave the vault and checkout outputs untouched. Supply `--config path/to/hconfig.yaml` alongside a command to test an isolated layout. Roots in the YAML resolve relative to the config file. The default is `conf/hconfig.yaml`.

- `doctor` checks the configured directories, tree boundaries and managed output symlinks. It does not read note bodies.
- `validate` builds in temporary storage. Publication requires the parsed YAML boolean true. Strings and numbers never authorize publication. A private target with a nonblank `alternate_link` becomes an external link. Tarang skips its body and attachments. Missing targets and ambiguous basenames used for publication stop the build.
- `diff` validates and lists added, modified and deleted managed files by relative path. It exits successfully for a valid build even when differences exist. **This is a raw intermediate comparison.** Downstream flattening of problem files and restoration of Excalidraw PNGs can produce apparent additions and removals. Never treat this report as a production deletion list.
- Validation errors may include vault filenames. Keep diagnostics local. No command here invokes deployment, D1, R2 or Git.

## Export boundary

**Invoking `src/hmain.py` without a command still writes**, for compatibility with Prabha. Explicit `export` has the same effect. Only use either as part of an approved publishing run. The obsolete flat exporter in `src/main.py` is disabled.

Tarang checks manual and APNotes ownership together, including inherited slug prefixes, explicit overrides, section indexes and the downstream flat problem namespace. It refuses empty exports, builds in a fresh temporary tree and replaces only configured post and image directories. Nested directories are covered by their parent and identical image directories are handled once. Files outside those roots are preserved. Files **inside** those roots are replaced, including obsolete pages and images.

A failed installation attempts to restore previous directories. The multi-directory swap is not crash-atomic. Run only one exporter at a time. On interruption, inspect any `.tarang-backup-*` directory in the output checkout before retrying. Downstream operations have separate effects and recovery procedures.
