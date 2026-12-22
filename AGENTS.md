# Instructions for coding agents (Codex, Claude, others)

These rules apply to anyone, human or agent, who creates, edits or deletes
Canon records under `knowledge/`.

## Canon IDs and records

- **Never invent or hand-pick a Canon ID.** IDs come only from the shared
  allocator (`numeria_forge.integrity`): the Studio, the `forge` CLI and the
  production worker all use it. To create a record from code, open a
  `CanonWrite` (or `open_canon_write`) and call `allocate_for_type(...)`.
- **Never edit `canon-integrity/ledger.tsv` by hand** to add, change or remove
  reservations. Lines are only ever added, by the allocator. A reserved ID is
  never reused, even after its record is deleted.
- **Never edit `canon-integrity/baseline.tsv`** without the owner's explicit
  review. It may only list verified, pre-existing findings, one exact entry
  each.
- **Edit existing records through the shared write path**
  (`update_record_file`, or the Studio/`forge` commands). An ID declared by
  more than one file is ambiguous: do not pick one of the files to edit.
- **Media files beside a record** (artwork images, voice audio, uploaded
  assets) are written in the same `CanonWrite` as the record, with
  `write_media(...)`. Never write them into `knowledge/` directly: an
  interrupted write would leave an orphan that `forge integrity validate`
  reports.
- **Do not merge, rename, archive, delete or "repair" duplicate records**
  automatically. Report them; the owner decides.

## Before staging Canon changes

1. Run `forge integrity validate` (checks the working tree).
2. Stage only the files you mean to commit, then run
   `forge integrity validate --staged`. The pre-commit hook runs the same
   check if it's enabled (`scripts/install-git-hooks.sh`).
3. Never use `git add -A` / `git commit -a` in a checkout that has unrelated
   modified or untracked Canon files.

## Tests

- Tests must use synthetic data in a temporary folder (OS temp directory),
  never the real `knowledge/`. Backend tests use the `synthetic_repo`
  fixture; forge integrity tests use `FIX-` roots under `tmp_path`.
