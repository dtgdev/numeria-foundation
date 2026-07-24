# forge-summary-extension

A real, minimal Numeria Forge extension (v0.28.0 -- "Extension
System"), built to prove the extension system end to end rather than
just assert it works. Registers three compiler hooks:

- `AFTER_BUILD_KNOWLEDGE_MODEL` -- records entity/relationship counts
  from the freshly-built `KnowledgeQuery`.
- `AFTER_GENERATE` -- records how many assets `GenerateMissingAssetsStage`
  /`CompileLessonsStage`/`CompileCurriculumStage` queued this compile.
- `AFTER_COMPILE` -- writes `build/reports/extension-summary.json`
  with everything collected above, plus the final diagnostic count.

Install with `pip install -e .` (or via any other means that lands it
on the same Python environment as `numeria-forge`) and it's discovered
automatically by `FoundationCompiler`/`forge compile` -- no core code
changes required. This is the whole point of the extension system:
`build/reports/extension-summary.json` is new output that
`numeria_forge` itself has no idea exists.
