import { AUDIO_TRACK_URL, DURATION, type FoleyKind, type SoundWorldPreset } from './timeline';

class StudioAudioEngine {
  private ctx: AudioContext | null = null;
  private noiseBuffer: AudioBuffer | null = null;
  private sampleCache = new Map<string, AudioBuffer>();
  private activeSource: AudioBufferSourceNode | null = null;
  private trackBuffer: AudioBuffer | null = null;
  private trackLoadPromise: Promise<AudioBuffer | null> | null = null;
  private trackSource: AudioBufferSourceNode | null = null;
  private trackGain: GainNode | null = null;
  private trackStartCtxTime = 0;
  private trackStartOffset = 0;
  private trackRate = 1;
  private trackPlayId = 0;
  private stepTimer: number | null = null;
  private stepIndex = 0;

  private ensureContext(): AudioContext | null {
    if (typeof window === 'undefined') return null;
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (!AudioCtx) return null;
      this.ctx = new AudioCtx();
    }
    if (this.ctx.state === 'suspended') {
      void this.ctx.resume();
    }
    if (!this.noiseBuffer) {
      const len = this.ctx.sampleRate * 2;
      const buf = this.ctx.createBuffer(1, len, this.ctx.sampleRate);
      const data = buf.getChannelData(0);
      for (let i = 0; i < len; i++) {
        data[i] = Math.random() * 2 - 1;
      }
      this.noiseBuffer = buf;
    }
    return this.ctx;
  }

  public async loadSoundtrack(url = AUDIO_TRACK_URL): Promise<AudioBuffer | null> {
    if (this.trackBuffer) return this.trackBuffer;
    const ctx = this.ensureContext();
    if (!ctx) return null;
    if (!this.trackLoadPromise) {
      this.trackLoadPromise = fetch(url)
        .then(resp => {
          if (!resp.ok) throw new Error(`Failed to fetch audio track: ${url}`);
          return resp.arrayBuffer();
        })
        .then(arr => ctx.decodeAudioData(arr))
        .then(buf => {
          this.trackBuffer = buf;
          return buf;
        })
        .catch(() => null);
    }
    return this.trackLoadPromise;
  }

  public async startSoundtrack(offsetSec = 0, rate = 1): Promise<void> {
    const playId = ++this.trackPlayId;
    this.stopSoundtrackNodes();
    const ctx = this.ensureContext();
    if (!ctx) return;
    if (ctx.state === 'suspended') {
      try {
        await ctx.resume();
      } catch {
        // Autoplay restriction until user gesture
      }
    }
    const buf = await this.loadSoundtrack();
    if (!buf || playId !== this.trackPlayId || !this.ctx) return;

    const loopDur = buf.duration > 0 ? buf.duration : DURATION;
    const normalizedOffset = ((offsetSec % loopDur) + loopDur) % loopDur;
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    src.loop = true;
    src.loopStart = 0;
    src.loopEnd = loopDur;
    src.playbackRate.setValueAtTime(rate, this.ctx.currentTime);

    const gain = this.ctx.createGain();
    gain.gain.setValueAtTime(0.76, this.ctx.currentTime);
    src.connect(gain).connect(this.ctx.destination);
    src.start(0, normalizedOffset);

    this.trackSource = src;
    this.trackGain = gain;
    this.trackStartCtxTime = this.ctx.currentTime;
    this.trackStartOffset = normalizedOffset;
    this.trackRate = rate;
  }

  public setSoundtrackRate(rate: number): void {
    if (!this.trackSource || !this.ctx) {
      this.trackRate = rate;
      return;
    }
    const currentPos = this.getSoundtrackPositionSec();
    if (currentPos !== null) {
      this.trackStartOffset = currentPos;
      this.trackStartCtxTime = this.ctx.currentTime;
    }
    this.trackRate = rate;
    this.trackSource.playbackRate.setValueAtTime(rate, this.ctx.currentTime);
  }

  public getSoundtrackPositionSec(): number | null {
    if (!this.trackSource || !this.trackBuffer || !this.ctx) return null;
    if (this.ctx.state !== 'running') return null;
    const loopDur = this.trackBuffer.duration > 0 ? this.trackBuffer.duration : DURATION;
    const elapsed = Math.max(0, this.ctx.currentTime - this.trackStartCtxTime) * this.trackRate;
    return (this.trackStartOffset + elapsed) % loopDur;
  }

  private stopSoundtrackNodes(): void {
    if (this.trackSource) {
      try {
        this.trackSource.stop();
        this.trackSource.disconnect();
      } catch {
        // Ignore already stopped source
      }
      this.trackSource = null;
    }
    if (this.trackGain) {
      try {
        this.trackGain.disconnect();
      } catch {
        // Ignore
      }
      this.trackGain = null;
    }
  }

  public stopSoundtrack(): void {
    this.trackPlayId++;
    this.stopSoundtrackNodes();
  }

  public triggerFoley(kind: FoleyKind, gainLevel = 0.35): void {
    const ctx = this.ensureContext();
    if (!ctx || !this.noiseBuffer) return;
    const now = ctx.currentTime;
    const master = ctx.createGain();
    master.gain.setValueAtTime(Math.min(0.8, gainLevel), now);
    master.connect(ctx.destination);

    if (kind === 'chop') {
      // Crisp maple cutting-board thud + steel transient
      const osc = ctx.createOscillator();
      const env = ctx.createGain();
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(195, now);
      osc.frequency.exponentialRampToValueAtTime(64, now + 0.065);
      env.gain.setValueAtTime(0.9, now);
      env.gain.exponentialRampToValueAtTime(0.001, now + 0.085);
      osc.connect(env).connect(master);
      osc.start(now);
      osc.stop(now + 0.09);

      const noise = ctx.createBufferSource();
      noise.buffer = this.noiseBuffer;
      const filter = ctx.createBiquadFilter();
      filter.type = 'bandpass';
      filter.frequency.setValueAtTime(2400, now);
      filter.Q.setValueAtTime(2.0, now);
      const nEnv = ctx.createGain();
      nEnv.gain.setValueAtTime(0.45, now);
      nEnv.gain.exponentialRampToValueAtTime(0.001, now + 0.045);
      noise.connect(filter).connect(nEnv).connect(master);
      noise.start(now);
      noise.stop(now + 0.05);
      return;
    }

    if (kind === 'crack') {
      // Sharp shell crack double-impulse
      for (const offset of [0, 0.032]) {
        const noise = ctx.createBufferSource();
        noise.buffer = this.noiseBuffer;
        const hp = ctx.createBiquadFilter();
        hp.type = 'bandpass';
        hp.frequency.setValueAtTime(offset === 0 ? 3800 : 2900, now + offset);
        hp.Q.setValueAtTime(3.2, now + offset);
        const env = ctx.createGain();
        env.gain.setValueAtTime(offset === 0 ? 0.85 : 0.55, now + offset);
        env.gain.exponentialRampToValueAtTime(0.001, now + offset + 0.04);
        noise.connect(hp).connect(env).connect(master);
        noise.start(now + offset);
        noise.stop(now + offset + 0.045);
      }
      return;
    }

    if (kind === 'whisk') {
      // Rhythmic ceramic whisking swishes
      for (let i = 0; i < 4; i++) {
        const t = now + i * 0.14;
        const noise = ctx.createBufferSource();
        noise.buffer = this.noiseBuffer;
        const bp = ctx.createBiquadFilter();
        bp.type = 'bandpass';
        bp.frequency.setValueAtTime(1400 + (i % 2) * 500, t);
        bp.Q.setValueAtTime(2.5, t);
        const env = ctx.createGain();
        env.gain.setValueAtTime(0.01, t);
        env.gain.linearRampToValueAtTime(0.45, t + 0.04);
        env.gain.exponentialRampToValueAtTime(0.001, t + 0.12);
        noise.connect(bp).connect(env).connect(master);
        noise.start(t);
        noise.stop(t + 0.13);
      }
      return;
    }

    if (kind === 'pour') {
      // Filtered viscous chili-oil stream rising in pitch
      const noise = ctx.createBufferSource();
      noise.buffer = this.noiseBuffer;
      const bp = ctx.createBiquadFilter();
      bp.type = 'bandpass';
      bp.frequency.setValueAtTime(620, now);
      bp.frequency.exponentialRampToValueAtTime(1550, now + 0.65);
      bp.Q.setValueAtTime(4.0, now);
      const env = ctx.createGain();
      env.gain.setValueAtTime(0.01, now);
      env.gain.linearRampToValueAtTime(0.6, now + 0.12);
      env.gain.setValueAtTime(0.55, now + 0.5);
      env.gain.exponentialRampToValueAtTime(0.001, now + 0.72);
      noise.connect(bp).connect(env).connect(master);
      noise.start(now);
      noise.stop(now + 0.75);
      return;
    }

    if (kind === 'sizzle') {
      // High-flame carbon-steel wok hiss
      const noise = ctx.createBufferSource();
      noise.buffer = this.noiseBuffer;
      const hp = ctx.createBiquadFilter();
      hp.type = 'highpass';
      hp.frequency.setValueAtTime(2800, now);
      const env = ctx.createGain();
      env.gain.setValueAtTime(0.02, now);
      env.gain.linearRampToValueAtTime(0.55, now + 0.08);
      env.gain.exponentialRampToValueAtTime(0.01, now + 0.65);
      noise.connect(hp).connect(env).connect(master);
      noise.start(now);
      noise.stop(now + 0.68);
      return;
    }

    if (kind === 'toss') {
      // Wok forward-flick whoosh + crisp rice cascade
      const osc = ctx.createOscillator();
      const oEnv = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(140, now);
      osc.frequency.exponentialRampToValueAtTime(290, now + 0.11);
      osc.frequency.exponentialRampToValueAtTime(95, now + 0.24);
      oEnv.gain.setValueAtTime(0.5, now);
      oEnv.gain.exponentialRampToValueAtTime(0.001, now + 0.26);
      osc.connect(oEnv).connect(master);
      osc.start(now);
      osc.stop(now + 0.28);

      const noise = ctx.createBufferSource();
      noise.buffer = this.noiseBuffer;
      const bp = ctx.createBiquadFilter();
      bp.type = 'bandpass';
      bp.frequency.setValueAtTime(3200, now + 0.09);
      const nEnv = ctx.createGain();
      nEnv.gain.setValueAtTime(0.01, now + 0.08);
      nEnv.gain.linearRampToValueAtTime(0.4, now + 0.14);
      nEnv.gain.exponentialRampToValueAtTime(0.001, now + 0.34);
      noise.connect(bp).connect(nEnv).connect(master);
      noise.start(now + 0.08);
      noise.stop(now + 0.36);
      return;
    }

    if (kind === 'click') {
      // Rice cooker electronic START confirmation chime (two-tone crisp beep)
      for (const [offset, freq] of [
        [0, 1318.5],
        [0.095, 1760.0],
      ] as const) {
        const osc = ctx.createOscillator();
        const env = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(freq, now + offset);
        env.gain.setValueAtTime(0.005, now + offset);
        env.gain.linearRampToValueAtTime(0.45, now + offset + 0.01);
        env.gain.exponentialRampToValueAtTime(0.001, now + offset + 0.12);
        osc.connect(env).connect(master);
        osc.start(now + offset);
        osc.stop(now + offset + 0.13);
      }
      return;
    }

    if (kind === 'sift') {
      // Soft powdery cocoa / flour / powdered sugar sift shimmer
      const noise = ctx.createBufferSource();
      noise.buffer = this.noiseBuffer;
      const bp = ctx.createBiquadFilter();
      bp.type = 'bandpass';
      bp.frequency.setValueAtTime(4800, now);
      bp.Q.setValueAtTime(1.4, now);
      const env = ctx.createGain();
      env.gain.setValueAtTime(0.01, now);
      env.gain.linearRampToValueAtTime(0.42, now + 0.08);
      env.gain.exponentialRampToValueAtTime(0.001, now + 0.36);
      noise.connect(bp).connect(env).connect(master);
      noise.start(now);
      noise.stop(now + 0.38);
      return;
    }

    if (kind === 'fork') {
      // Delicate ceramic plate + brass dessert fork clink
      const osc = ctx.createOscillator();
      const env = ctx.createGain();
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(2480, now);
      osc.frequency.exponentialRampToValueAtTime(2120, now + 0.14);
      env.gain.setValueAtTime(0.35, now);
      env.gain.exponentialRampToValueAtTime(0.001, now + 0.18);
      osc.connect(env).connect(master);
      osc.start(now);
      osc.stop(now + 0.2);
      return;
    }

    // herbs / butter slide soft sparkle
    for (let i = 0; i < 6; i++) {
      const t = now + i * 0.045;
      const noise = ctx.createBufferSource();
      noise.buffer = this.noiseBuffer;
      const hp = ctx.createBiquadFilter();
      hp.type = 'highpass';
      hp.frequency.setValueAtTime(4200 + i * 300, t);
      const env = ctx.createGain();
      env.gain.setValueAtTime(0.28, t);
      env.gain.exponentialRampToValueAtTime(0.001, t + 0.035);
      noise.connect(hp).connect(env).connect(master);
      noise.start(t);
      noise.stop(t + 0.04);
    }
  }

  public startGroove(
    world: SoundWorldPreset,
    params: { darkness: number; brightness: number; grit: number; density: number },
  ): void {
    this.stopGroove();
    const ctx = this.ensureContext();
    if (!ctx) return;

    const eighthMs = Math.round((60000 / world.bpm) / 2);
    const scale =
      world.id === 'anime_drift_phonk' || world.id === 'coraline_choir_harp'
        ? [220, 261.63, 293.66, 329.63, 392.0, 440.0, 523.25] // A minor
        : [261.63, 293.66, 329.63, 392.0, 440.0, 523.25, 587.33]; // C major pentatonic/lydian
    const chordProg = [
      [0, 2, 4],
      [1, 3, 5],
      [2, 4, 6],
      [0, 3, 4],
    ];
    this.stepIndex = 0;

    const playStep = () => {
      if (!this.ctx) return;
      const now = this.ctx.currentTime;
      const step = this.stepIndex % 16;
      const barChord = chordProg[Math.floor(step / 4) % chordProg.length];
      const master = this.ctx.createGain();
      master.gain.setValueAtTime(0.16, now);
      master.connect(this.ctx.destination);

      // Soft kick on beats 0, 4, 8, 12
      if (step % 4 === 0) {
        const kick = this.ctx.createOscillator();
        const kEnv = this.ctx.createGain();
        kick.type = 'sine';
        kick.frequency.setValueAtTime(125, now);
        kick.frequency.exponentialRampToValueAtTime(42, now + 0.11);
        kEnv.gain.setValueAtTime(0.7, now);
        kEnv.gain.exponentialRampToValueAtTime(0.001, now + 0.15);
        kick.connect(kEnv).connect(master);
        kick.start(now);
        kick.stop(now + 0.16);
      }

      // Chord voice on beat 0 and 6
      if (step % 8 === 0 || step % 8 === 6) {
        const filter = this.ctx.createBiquadFilter();
        filter.type = 'lowpass';
        filter.frequency.setValueAtTime(
          700 + params.brightness * 2800 - params.darkness * 400,
          now,
        );
        filter.connect(master);

        for (const idx of barChord) {
          const osc = this.ctx.createOscillator();
          const env = this.ctx.createGain();
          osc.type =
            world.id === 'chip_trance_parallel'
              ? 'square'
              : world.id === 'anime_drift_phonk'
                ? 'sawtooth'
                : 'triangle';
          osc.frequency.setValueAtTime(scale[idx] * (params.darkness > 0.45 ? 0.5 : 1), now);
          env.gain.setValueAtTime(0.005, now);
          env.gain.linearRampToValueAtTime(0.18, now + 0.02);
          env.gain.exponentialRampToValueAtTime(0.001, now + 0.42);
          osc.connect(env).connect(filter);
          osc.start(now);
          osc.stop(now + 0.45);
        }
      }

      // Melodic pluck guided by density
      if (step % 2 === 1 && ((step * 7) % 10) / 10 < params.density) {
        const note = scale[(step + barChord[0]) % scale.length] * 2;
        const osc = this.ctx.createOscillator();
        const env = this.ctx.createGain();
        osc.type = world.id === 'chip_trance_parallel' ? 'square' : 'sine';
        osc.frequency.setValueAtTime(note, now);
        env.gain.setValueAtTime(0.002, now);
        env.gain.linearRampToValueAtTime(0.16, now + 0.01);
        env.gain.exponentialRampToValueAtTime(0.001, now + 0.19);
        osc.connect(env).connect(master);
        osc.start(now);
        osc.stop(now + 0.2);
      }

      this.stepIndex++;
    };

    playStep();
    this.stepTimer = window.setInterval(playStep, eighthMs);
  }

  public stopGroove(): void {
    if (this.stepTimer !== null) {
      window.clearInterval(this.stepTimer);
      this.stepTimer = null;
    }
  }

  public async playSampleWav(url: string): Promise<void> {
    const ctx = this.ensureContext();
    if (!ctx) return;
    this.stopSample();

    let buffer = this.sampleCache.get(url);
    if (!buffer) {
      const resp = await fetch(url);
      if (!resp.ok) throw new Error(`Failed to fetch sample: ${url}`);
      const arr = await resp.arrayBuffer();
      buffer = await ctx.decodeAudioData(arr);
      this.sampleCache.set(url, buffer);
    }
    const source = ctx.createBufferSource();
    source.buffer = buffer;
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0.45, ctx.currentTime);
    source.connect(gain).connect(ctx.destination);
    source.start();
    this.activeSource = source;
    source.onended = () => {
      if (this.activeSource === source) this.activeSource = null;
    };
  }

  public stopSample(): void {
    if (this.activeSource) {
      try {
        this.activeSource.stop();
      } catch {
        // Ignore already stopped source
      }
      this.activeSource = null;
    }
  }

  public dispose(): void {
    this.stopGroove();
    this.stopSample();
    this.stopSoundtrack();
    if (this.ctx) {
      void this.ctx.close();
      this.ctx = null;
    }
  }
}

export const studioAudio = new StudioAudioEngine();
