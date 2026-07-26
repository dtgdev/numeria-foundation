"""`render_reel_html()` -- the HTML half of a compiled Reel's output.
Deliberately *not* an interactive player: no JS, no autoplay, no
transport controls. `apps/studio/frontend`'s Play mode already owns
the interactive experience (and reads live Canon state over
`/api/media/...`, not this static output). This renderer's only job is
to prove the canonical timeline model round-trips into something
real and viewable -- one static page listing every frame in reading
order with its artwork, caption, and real timing -- deliberately
stopping short of building a second player, matching this release's
own scope: "The output would still be HTML initially. The important
thing is creating a canonical timeline model," not shipping a second
UI.

Deterministic by construction, the same three rules
`books.renderer.render_book_html()` follows: no wall-clock
timestamps, no absolute filesystem paths, stable frame ordering
(`build_timeline()`'s own cumulative-start-time order).
"""

from __future__ import annotations

import html as html_lib

from numeria_forge.reel.manifest import artwork_asset_path, voice_asset_path
from numeria_forge.reel.models import ReelTimeline, TimelineFrame


def _format_ms(value_ms: int) -> str:
    seconds = value_ms / 1000
    return f"{seconds:.1f}s"


def _frame_body(frame: TimelineFrame) -> str:
    title = html_lib.escape(frame.title)
    caption = html_lib.escape(frame.caption_text)
    artwork_path = artwork_asset_path(frame)
    voice_path = voice_asset_path(frame)

    voice_markup = (
        f'<audio class="reel-frame-audio" controls src="{voice_path}"></audio>'
        if voice_path
        else '<p class="reel-frame-no-voice">No published narration audio -- '
        f"fallback timing ({_format_ms(frame.duration_ms)}).</p>"
    )

    return f'''<section class="reel-frame" data-frame-number="{frame.frame_number}" data-scene-id="{frame.scene_id}">
  <h2 class="reel-frame-title">{frame.frame_number}. {title}</h2>
  <img class="reel-frame-artwork" src="{artwork_path}" width="{frame.artwork_width}" height="{frame.artwork_height}" alt="{title}">
  <p class="reel-frame-caption">{caption}</p>
  {voice_markup}
  <footer class="reel-frame-timing">
    starts <code>{_format_ms(frame.start_ms)}</code> &middot;
    lasts <code>{_format_ms(frame.duration_ms)}</code>
    (<code>{frame.duration_source}</code>) &middot;
    scene <code>{frame.scene_id}</code> &middot;
    artwork take <code>{frame.artwork_take_id}</code>
  </footer>
</section>'''


_STYLE = """
body { font-family: system-ui, sans-serif; max-width: 720px; margin: 2rem auto; color: #1a1a1a; }
.reel-header { margin-bottom: 2rem; }
.reel-frame { margin-bottom: 3rem; border-bottom: 1px solid #ddd; padding-bottom: 2rem; }
.reel-frame-artwork { max-width: 100%; height: auto; border-radius: 8px; }
.reel-frame-caption { font-size: 1.1rem; font-style: italic; }
.reel-frame-audio { width: 100%; margin: 0.5rem 0; }
.reel-frame-no-voice { color: #888; font-size: 0.9rem; }
.reel-frame-timing { color: #888; font-size: 0.85rem; }
"""


def render_reel_html(timeline: ReelTimeline) -> str:
    title = html_lib.escape(timeline.title)
    frames_markup = "\n".join(_frame_body(frame) for frame in timeline.frames)
    total = _format_ms(timeline.total_duration_ms)

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>{_STYLE}</style>
</head>
<body>
<header class="reel-header">
  <h1>{title}</h1>
  <p>{len(timeline.frames)} frames &middot; total runtime {total}</p>
</header>
{frames_markup}
</body>
</html>
'''
