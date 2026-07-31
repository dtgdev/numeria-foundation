# Fix: Open File Handle Leaking Into ArtworkTake Provenance (v1.17.2)

## The bug

After restarting the backend to pick up the v1.17.1 race-condition fix,
the very next reference-guided Scene Illustration generation crashed
with:

```
File ".../artwork/pipeline.py", line 1552, in generate_scene_take
    _render_take_entity_yaml(entity_data), encoding="utf-8"
File ".../artwork/pipeline.py", line 542, in _render_take_entity_yaml
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
yaml.representer.RepresenterError: ('cannot represent an object',
  <_io.BufferedReader name='.../NUM-ARTTAKE-000022.../image.png'>)
```

By this point the take's image had already been generated, written to
disk, and checksum-verified -- the crash happened while writing
`entity.yaml`, leaving behind an orphaned take directory (`image.png`,
no `entity.yaml`) each time it fired.

## Root cause

`OpenAIArtworkProvider.generate()` (`generation/providers/openai_artwork.py`)
opens each reference asset's file for the `images.edit()` call:

```python
reference_files = [open(asset.path, "rb") for asset in request.reference_assets]
request_kwargs["image"] = reference_files if len(reference_files) > 1 else reference_files[0]
```

The returned provenance dict then recorded *all* of `request_kwargs`
except `prompt`:

```python
"request_parameters": {k: v for k, v in request_kwargs.items() if k != "prompt"},
```

That included the live `image` entry -- the actual open `BufferedReader`
object(s), not a path or id. This provenance dict is `GenerationResult.metadata`,
which becomes `GeneratedImage.metadata` via the legacy bridge, which
`artwork.pipeline.generate_scene_take()`/`generate_take()` record
verbatim as `entity_data["generation"]["provider_metadata"]` --
straight into the YAML `yaml.safe_dump()` cannot serialize a file
object, so every take whose generation actually reached this point
crashed on write.

This defect was introduced in v1.17.0 (the first release where
`use_reference_images` was ever `True` against a real, non-mocked
generation), but stayed latent through that release's own
mocked-network verification -- no test asserted the *provenance*
metadata was YAML-round-trippable, only that the request/response
shape was correct.

## The fix

Exclude `"image"` from `request_parameters` the same way `"prompt"`
was already excluded:

```python
"request_parameters": {
    k: v for k, v in request_kwargs.items() if k not in ("prompt", "image")
},
```

Nothing else changes -- the real reference-image provenance is already
recorded properly a few lines below, as `reference_asset_ids` (a list
of take ids/checksums, not raw file objects) and
`reference_images_supported` (a bool). The file handles themselves are
still opened, still passed to `client.images.edit()`, and still closed
in the existing `finally` block exactly as before; only the recorded
*provenance* copy is smaller now.

## Scope

One-line change in `OpenAIArtworkProvider.generate()`'s own provenance
dict construction. No schema change, no pipeline change -- `pipeline.py`
already handled `provider_metadata` correctly; it was simply being
handed something it could never have serialized. No Studio backend or
frontend change.

## Verification

- `ast.parse` on the changed provider file and its test file: clean.
- New regression test,
  `test_generate_omits_open_file_handle_from_request_parameters_provenance`
  (`tests/generation/providers/test_openai_artwork_diagnostic_codes.py`),
  asserts both that `"image"` is absent from `result.metadata["request_parameters"]`
  and that `yaml.safe_dump(result.metadata, ...)` -- the exact call
  that crashed in production -- succeeds.
- Functional replication (real pytest unavailable in this sandbox, per
  this session's established pattern) of the new test plus the
  pre-existing `test_generate_calls_edit_endpoint_and_records_reference_images_supported_true`
  test, confirming: `request_parameters` now contains only
  `{model, size, n}`; the client call itself is unaffected -- `images.edit()`
  is still invoked with the real `image` kwarg; `reference_images_supported`
  is still recorded correctly.
- Manually swept `knowledge/artwork-takes/` for orphaned directories
  (`image.png` present, `entity.yaml` absent) left behind by this bug
  while it was live and removed them (`NUM-ARTTAKE-000068`,
  `NUM-ARTTAKE-000069`) -- same cleanup already performed once for the
  v1.17.1 orphan (`NUM-ARTTAKE-000067`).
