# canon-integrity/

Repository control metadata for Canon write integrity (spec:
`canon-write-integrity`). Not Canon records.

| File | What it is |
|---|---|
| `ledger.tsv` | ID reservation ledger. Header comments, then one sorted reservation per line: `namespace<TAB>id<TAB>event`. Lines are only ever added, by the shared allocator. Seeded on 2026-12-14 from the owner-approved ID-only seed scan; its header records the coverage and limits. |
| `baseline.tsv` | (optional) Exact exemptions for verified, pre-existing findings: `code<TAB>id<TAB>paths<TAB>fingerprint`. Owner review required for every change. Not created yet. |
| `.write.lock` | Local lock file for writers. Ignored by Git. |

## Commands

- `forge integrity validate` -- the working tree.
- `forge integrity validate --staged` -- the Git index (what the pre-commit hook runs).
- `forge integrity validate --rev <sha>` -- one commit.
- `forge integrity propose-baseline` -- prints candidate baseline lines for review; writes nothing.

Exit code 1 means a new blocking finding. Legacy ID declarations outside
`entity.yaml` are reported as information only.

## Enforcement

- **Pre-commit hook:** `.githooks/pre-commit`, enabled per clone with
  `scripts/install-git-hooks.sh`. `git commit --no-verify` skips it.
- **CI:** `.github/workflows/canon-integrity.yml` on pushes and pull requests
  to `main` and `feature/world-studio`. It is **advisory** until the owner
  approves and enables branch protection that requires this check; until
  then a failing run does not block a merge, and direct pushes bypass it.
- The lock is not reliable on iCloud Drive or other synced folders; write
  to the Canon from a local working copy.
