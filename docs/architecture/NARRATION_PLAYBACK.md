# Narration Playback (v1.21.0)

## What prompted this

A fourth creative-director pass on Animation Studio, following v1.20.0
(9.8/10). The single biggest remaining gap: the Animatic Player's
Storyboard chips and Director Timeline segments both say "Voice" /
"voice-timed" for a frame, so pressing Play and hearing nothing reads
as broken, not as a deliberate choice. The ask was to make Play
actually play narration (and, ideally, music), with an explicit status
banner rather than silence when narration truly isn't available, plus
independent Narration/Music/Captions controls.

## What shipped

### Real narration audio

Every compiled Reel's manifest frame dict already carried
`voice_take_id` (`reel.manifest.build_manifest()`, via
`voice_asset_path()` -- unchanged since v0.75.0) but it was never
threaded through `preview_direction()` into the Studio's `PreviewFrame`
response, so the client had no id to build an audio source from. That
one field is now surfaced (`PreviewFrame.voice_take_id: str | None`),
straight off the manifest, never guessed or recomputed.

The Animatic Player now holds one real `<audio>` element
(`narrationAudioRef`) whose `src` is `mediaUrl("voice-take",
voice_take_id)` -- the exact same Canon-backed
`/api/media/voice-take/{id}` endpoint the Character Appearance /
Artwork Take Gallery review players already use (v0.66.0). A `useEffect`
keyed on the current frame's voice take id, Play/Pause, and the
Narration toggle:

- loads a new take's audio and restarts at 0 when the frame changes;
- resyncs to the visual clock's position within the current frame
  (`elapsedMs` minus that frame's `cumulativeStartMs`) when Play/Pause
  or the Narration toggle changes without the frame itself changing --
  bounded to a >1.5s gap so it doesn't fight the audio element's own
  clock every render;
- calls `.play()`/`.pause()` in step with the existing `isPlaying`
  state.

The visual clock (v1.19.0's own `duration_ms`-driven interval timer)
remains the single source of truth for frame advance -- narration
audio follows it, rather than the reverse, so a `frameDurations`
fallback (a frame with no real timing yet) never leaves the Player
waiting on audio that doesn't exist.

### Explicit status, never silence

- **No voice takes on this Reel at all**: a warning banner --
  "Narration unavailable -- this Reel has no published voice takes
  yet." No "Generate Voice" button: Animation Studio has no
  scene-scoped route to Voice authoring (narration voice authoring
  lives inside Character Studio's `VoiceAuthoringPanel`, per-character,
  not per-Reel-frame) to link to, and a button wired to nothing would
  be worse than no button.
- **This one frame has no voice take, but others do**: an informational
  note -- "No narration for this specific frame (using its default
  timing)."
- **Buffering**: a real `onWaiting`/`onCanPlay` pair on the `<audio>`
  element drives a "Loading narration..." message -- genuinely tied to
  the browser's own buffering state, not a fixed timer.
- **Load failure**: a real `onError` handler surfaces "Narration
  failed to load for this frame's voice take."

### Independent Narration / Captions controls, Music status

The transport bar gained two real checkboxes -- Narration (mutes by
pausing the audio element, not by silencing bytes that keep "playing"
inaudibly) and Captions (gates the existing overlay span) -- plus a
Music status readout: a note icon when `music_path` is configured,
muted when it isn't, using the same `music_path` field Director's
Notes' "No music track configured" observation already reads.

## Deliberately declined (not fabricated)

- **Real in-preview music playback.** `media_service.py`'s own
  docstring states its design boundary plainly: "`/api/media/
  {entity_type}/{id}` never accepts a file path from the caller -- only
  a Canon entity id." `AnimationDirection.music.path` is an arbitrary
  filesystem path (resolved once, at export time, for ffmpeg mixing),
  not a Canon entity id -- there is no Music entity type and no
  existing servable route for it. Building one now would mean
  designing a new governed media type without a real music asset
  anywhere in this Foundation to prove it against (the real
  NUM-ANIMDIR-000001 direction has no music configured). The honest
  move is the status readout, not a checkbox that toggles nothing
  audible, and not a fabricated "now playing" claim for a feature that
  doesn't exist yet.
- **A continuous progress-bar scrubber** (the drag-thumb from the
  user's own mockup). The Director Timeline (v1.20.0) already provides
  real click-to-jump segment scrubbing; a continuous drag-thumb would
  need an x-position -> `elapsedMs` mapping under the same flex-grow +
  min-width layout that made a continuous playhead line untrustworthy
  in v1.20.0 for the same reason -- deferred rather than shipped
  approximate.
- **A "Generate Voice" button on the no-narration banner.** No
  scene-scoped route from Animation Studio to Voice authoring exists;
  a dead or mis-wired button would be worse than text alone.
- **A full `AnimaticPlayer` sub-component split** (`FrameRenderer` /
  `CameraAnimator` / `TransitionRenderer` / `VoiceTrackPlayer` / ...).
  `AnimationStudio.tsx` follows this codebase's existing convention of
  one Studio component with named JSX regions and hooks rather than a
  tree of extracted sub-components (no other Studio in this repo is
  split this way); the architecture suggestion is noted as a real
  option for a future pass if this file's size becomes the limiting
  factor, not adopted here.

## Verification

- `npx tsc -b --force` in `apps/studio/frontend`: clean.
- `python3 -m ast.parse` clean on both edited backend files.
- CSS brace balance: 146 open / 146 close after the new
  `.numeria-animation-player-audio-toggle`/`-audio-status` rules.
- Real-manifest check: simulated `preview_direction()`'s frame-dict ->
  `PreviewFrame` construction directly against
  `build/reels/NUM-REEL-000001/manifest.json` -- all 6 frames resolve
  a real `voice_take_id` (`NUM-TAKE-000013` .. `NUM-TAKE-000018`).
- Real-asset check: all 6 `VoiceTake` records are `approval_status:
  approved`, `published: true`, with a real `audio.wav` on disk.
  `NUM-TAKE-000013`'s `audio.wav` is 763,244 bytes at 24kHz/mono/16-bit
  -- `(763244 - 44) / (24000 * 2)` = 15.9s of real PCM audio, exactly
  matching both the Canon record's own `audio.duration_seconds: 15.9`
  and the manifest's `duration_ms: 15900` for that frame. (Python's
  `wave` module reports this file's frame count as the `2147483647`
  sentinel -- a known artifact of the streamed OpenAI TTS write path,
  already documented in v0.74.1 -- but the file's actual PCM byte
  length is correct and browsers read to EOF rather than trusting a
  placeholder RIFF size, so this doesn't affect playback.)

No live backend smoke test was possible in this sandbox -- the same
pre-existing `apps/studio/backend/.venv` Python-3.11-only
`pydantic_core` constraint documented in every prior release. This
release made one backend field addition (`PreviewFrame.voice_take_id`)
and zero new endpoints -- narration audio reuses the existing
`voice-take` media route byte-for-byte.
