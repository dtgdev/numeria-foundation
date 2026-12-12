#!/usr/bin/env bash
# v4.29.0 -- Creative Workflow Engine determinism tests.
# The workflow modules are deliberately pure, erasable TypeScript, so
# they run under `node --experimental-strip-types` (node >= 22.6)
# without a bundler: copy them (plus their two runtime deps) to a
# temp dir, rewrite import specifiers to explicit .ts paths, execute.
set -euo pipefail
cd "$(dirname "$0")/.."
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
cp src/workflow/types.ts src/workflow/bookWorkflow.ts \
   src/workflow/heroWorkflow.ts src/workflow/artworkWorkflow.ts \
   src/workflow/reelWorkflow.ts \
   src/workflow/draftInventory.ts \
   src/workflow/writingTarget.ts \
   src/workflow/canonSafeSelection.ts \
   src/studios/BookStudio/bookExperience.ts src/api/media.ts \
   src/studios/WorldStudio/locationAtlas.ts \
   src/studios/StoryStudio/sceneContext.ts \
   src/studios/UniverseExplorer/conceptCodex.ts \
   scripts/workflow.determinism.test.ts "$T/"
python3 - "$T" <<'PY'
import sys, pathlib
d = pathlib.Path(sys.argv[1])
rules = {
    "bookWorkflow.ts": {'"../studios/BookStudio/bookExperience"': '"./bookExperience.ts"', '"./types"': '"./types.ts"'},
    "heroWorkflow.ts": {'"./bookWorkflow"': '"./bookWorkflow.ts"', '"./canonSafeSelection"': '"./canonSafeSelection.ts"', '"./types"': '"./types.ts"'},
    "canonSafeSelection.ts": {'"../studios/BookStudio/bookExperience"': '"./bookExperience.ts"'},
    "artworkWorkflow.ts": {'"./types"': '"./types.ts"'},
    "reelWorkflow.ts": {'"./types"': '"./types.ts"'},
    "draftInventory.ts": {'"./bookWorkflow"': '"./bookWorkflow.ts"', '"./heroWorkflow"': '"./heroWorkflow.ts"', '"./types"': '"./types.ts"'},
    "bookExperience.ts": {'"../../api/media"': '"./media.ts"'},
    "locationAtlas.ts": {'"../../api/media"': '"./media.ts"'},
    "workflow.determinism.test.ts": {
        '"../src/workflow/bookWorkflow"': '"./bookWorkflow.ts"',
        '"../src/workflow/heroWorkflow"': '"./heroWorkflow.ts"',
        '"../src/workflow/artworkWorkflow"': '"./artworkWorkflow.ts"',
        '"../src/workflow/reelWorkflow"': '"./reelWorkflow.ts"',
        '"../src/workflow/draftInventory"': '"./draftInventory.ts"',
        '"../src/studios/WorldStudio/locationAtlas"': '"./locationAtlas.ts"',
        '"../src/studios/StoryStudio/sceneContext"': '"./sceneContext.ts"',
        '"../src/studios/UniverseExplorer/conceptCodex"': '"./conceptCodex.ts"',
        '"../src/workflow/writingTarget"': '"./writingTarget.ts"',
        '"../src/workflow/canonSafeSelection"': '"./canonSafeSelection.ts"',
    },
}
for name, mapping in rules.items():
    p = d / name
    src = p.read_text()
    for old, new in mapping.items():
        src = src.replace(old, new)
    p.write_text(src)
PY
node --experimental-strip-types "$T/workflow.determinism.test.ts"
