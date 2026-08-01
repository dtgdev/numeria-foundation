/**
 * v2.2.0 -- "Living Mathematical Cosmos". Ambient cosmic music.
 *
 * No real music asset (or licensing/generation pipeline) exists
 * anywhere in this Foundation -- VoiceLine has a full Canon-governed
 * pipeline (VoiceLine -> VoiceTake -> approved -> resolver -> media
 * endpoint), Music does not. Rather than fabricate a "Music" Canon
 * entity with a fake `audio_path` pointing at nothing, this module
 * synthesizes the ambient pad procedurally with the Web Audio API: a
 * handful of very quiet, slow, detuned sine oscillators through a
 * lowpass filter with a slow-sweeping cutoff, no audio file involved
 * at all. This is a documented, honest scoping decision -- see the
 * v2.2.0 architecture doc addendum -- not a silent placeholder.
 *
 * "Spacious, mysterious, uplifting, mathematical, calm not dramatic...
 * soft synth pads... subtle low-frequency pulse... no heavy
 * percussion, no distracting melody" -- a low sine pad plus a slow
 * filter sweep is the honest ceiling of what procedural synthesis can
 * deliver for "distant choir texture" / "restrained bell tones" /
 * "occasional arpeggiated mathematical motif" without a real
 * synthesizer engine or sample library; those three are declined this
 * pass and noted in the doc addendum.
 *
 * "Retain one shared ambient player" (PRD section 17) -- one
 * `CosmosAmbientEngine` instance is created per Focus Cosmos session
 * by `FocusCosmosShell`, not one per star/tooltip.
 */
export class CosmosAmbientEngine {
  private ctx: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private duckGain: GainNode | null = null;
  private nodes: Array<OscillatorNode> = [];
  private running = false;

  /** Fades in from silence. No-op if already running, or if this
   * browser has no Web Audio API at all (fails silently, same
   * philosophy as `playGreeting()`'s declined-autoplay handling
   * elsewhere in this Studio). */
  start(targetVolume: number): void {
    if (this.running) {
      return;
    }

    const AudioContextCtor: typeof AudioContext | undefined =
      window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext })
        .webkitAudioContext;

    if (!AudioContextCtor) {
      return;
    }

    const ctx = new AudioContextCtor();
    this.ctx = ctx;

    const master = ctx.createGain();
    master.gain.value = 0;
    master.connect(ctx.destination);
    this.masterGain = master;

    const duck = ctx.createGain();
    duck.gain.value = 1;
    duck.connect(master);
    this.duckGain = duck;

    const filter = ctx.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.value = 900;
    filter.connect(duck);

    // A small, quiet, low chord -- not a melody. Root + fifth-ish
    // spread across two octaves reads as "spacious" without any
    // rhythmic or melodic content to distract from exploration.
    const voiceFrequencies = [98, 110, 147, 165, 220];
    for (const frequency of voiceFrequencies) {
      const osc = ctx.createOscillator();
      osc.type = "sine";
      osc.frequency.value = frequency;
      const voiceGain = ctx.createGain();
      voiceGain.gain.value = 0.05;
      osc.connect(voiceGain);
      voiceGain.connect(filter);
      osc.start();
      this.nodes.push(osc);
    }

    // "Subtle low-frequency pulse" / gentle movement -- a very slow
    // LFO sweeping the filter cutoff, standing in for the arpeggiated
    // motif/bell tones this pass declines to synthesize.
    const lfo = ctx.createOscillator();
    lfo.frequency.value = 0.03;
    const lfoGain = ctx.createGain();
    lfoGain.gain.value = 260;
    lfo.connect(lfoGain);
    lfoGain.connect(filter.frequency);
    lfo.start();
    this.nodes.push(lfo);

    const now = ctx.currentTime;
    master.gain.setValueAtTime(0, now);
    master.gain.linearRampToValueAtTime(targetVolume, now + 1.4);

    this.running = true;
  }

  /** Fades to silence, then tears the whole graph down -- entering
   * and re-entering Focus Cosmos never leaves a second engine humming
   * in the background. */
  stop(): void {
    if (!this.ctx || !this.masterGain) {
      this.running = false;
      return;
    }

    const ctx = this.ctx;
    const master = this.masterGain;
    const nodes = this.nodes;
    const now = ctx.currentTime;

    master.gain.cancelScheduledValues(now);
    master.gain.setValueAtTime(master.gain.value, now);
    master.gain.linearRampToValueAtTime(0, now + 0.8);

    window.setTimeout(() => {
      for (const node of nodes) {
        try {
          node.stop();
        } catch {
          // Already stopped -- fine.
        }
      }
      ctx.close().catch(() => {
        // Already closed -- fine.
      });
    }, 900);

    this.ctx = null;
    this.masterGain = null;
    this.duckGain = null;
    this.nodes = [];
    this.running = false;
  }

  /** Smoothly retargets the always-on master volume -- used when the
   * "Cosmos Sound" control moves between "muted" and "ambient". */
  setVolume(volume: number): void {
    if (!this.ctx || !this.masterGain) {
      return;
    }
    const now = this.ctx.currentTime;
    this.masterGain.gain.cancelScheduledValues(now);
    this.masterGain.gain.setValueAtTime(this.masterGain.gain.value, now);
    this.masterGain.gain.linearRampToValueAtTime(volume, now + 0.6);
  }

  /** "Reduce volume automatically during a hero voice line, restore
   * after" -- ducks the *secondary* gain stage (not the master), so a
   * mute toggled mid-voice-line still applies correctly once
   * `restore()` runs. */
  duck(): void {
    if (!this.ctx || !this.duckGain) {
      return;
    }
    const now = this.ctx.currentTime;
    this.duckGain.gain.cancelScheduledValues(now);
    this.duckGain.gain.setValueAtTime(this.duckGain.gain.value, now);
    this.duckGain.gain.linearRampToValueAtTime(0.25, now + 0.4);
  }

  restore(): void {
    if (!this.ctx || !this.duckGain) {
      return;
    }
    const now = this.ctx.currentTime;
    this.duckGain.gain.cancelScheduledValues(now);
    this.duckGain.gain.setValueAtTime(this.duckGain.gain.value, now);
    this.duckGain.gain.linearRampToValueAtTime(1, now + 0.8);
  }

  get isRunning(): boolean {
    return this.running;
  }
}
