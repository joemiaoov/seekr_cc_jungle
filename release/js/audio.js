// Sound effects — Web Audio port of the old PyQt `sounds.py` synthesizer.
// Everything is generated locally; no audio assets are fetched.
// Sound is best-effort and must never throw into the game loop.

let ctx = null;
let enabled = true;

function audio() {
  if (!ctx) {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    ctx = new AC();
  }
  if (ctx.state === 'suspended') {
    ctx.resume().catch(() => {});
  }
  return ctx;
}

export function setSoundEnabled(value) {
  enabled = !!value;
}

export function isSoundEnabled() {
  return enabled;
}

// ---------------------------------------------------------------- primitives

function tone(ac, { freq, duration, volume, harmonics = [[1, 1]], when = 0, attack = 0.005, release = null }) {
  const t0 = ac.currentTime + when;
  const rel = release === null ? Math.max(0.03, duration * 0.18) : release;
  const peak = Math.max(0.0001, volume);

  const gain = ac.createGain();
  gain.gain.setValueAtTime(0.0001, t0);
  gain.gain.exponentialRampToValueAtTime(peak, t0 + attack);
  gain.gain.setValueAtTime(peak, t0 + Math.max(attack, duration - rel));
  gain.gain.exponentialRampToValueAtTime(0.0001, t0 + duration);

  const filter = ac.createBiquadFilter();
  filter.type = 'lowpass';
  filter.frequency.setValueAtTime(Math.min(12000, freq * 6 + 800), t0);
  filter.Q.value = 0.6;

  gain.connect(filter);
  filter.connect(ac.destination);

  const oscillators = [];
  for (const [mult, weight] of harmonics) {
    const osc = ac.createOscillator();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(freq * mult, t0);
    const og = ac.createGain();
    // Apportion the note's loudness across harmonics.
    const total = harmonics.reduce((sum, [, w]) => sum + w, 0) || 1;
    og.gain.setValueAtTime(weight / total, t0);
    osc.connect(og);
    og.connect(gain);
    osc.start(t0);
    osc.stop(t0 + duration + 0.02);
    oscillators.push(osc);
  }
  return oscillators.length;
}

// Deterministic PRNG (same LCG as the original Python synth) so the noise
// burst sounds identical on every machine.
function lcg(seed) {
  let state = seed >>> 0;
  return () => {
    state = (Math.imul(state, 1103515245) + 12345) & 0x7fffffff;
    return state / 0x40000000 - 1; // [-1, 1)
  };
}

function noiseBurst(ac, { duration, volume, when = 0, lowpass = 800 }) {
  const t0 = ac.currentTime + when;
  const frames = Math.max(1, Math.floor(ac.sampleRate * duration));
  const buffer = ac.createBuffer(1, frames, ac.sampleRate);
  const data = buffer.getChannelData(0);
  const rand = lcg(0x2545f491);
  // One-pole lowpass, alpha = 0.35 — matches the Python original.
  let last = 0;
  for (let i = 0; i < frames; i += 1) {
    const white = rand();
    last = last + 0.35 * (white - last);
    data[i] = last;
  }

  const source = ac.createBufferSource();
  source.buffer = buffer;

  const filter = ac.createBiquadFilter();
  filter.type = 'lowpass';
  filter.frequency.setValueAtTime(lowpass, t0);

  const gain = ac.createGain();
  gain.gain.setValueAtTime(0.0001, t0);
  gain.gain.exponentialRampToValueAtTime(Math.max(0.0001, volume), t0 + 0.001);
  gain.gain.setValueAtTime(Math.max(0.0001, volume), t0 + duration * 0.4);
  gain.gain.exponentialRampToValueAtTime(0.0001, t0 + duration);

  source.connect(filter);
  filter.connect(gain);
  gain.connect(ac.destination);
  source.start(t0);
  source.stop(t0 + duration + 0.02);
}

// ------------------------------------------------------------------- effects
// Recipes mirror the Python originals one-to-one.

const EFFECTS = {
  move(ac) {
    tone(ac, { freq: 660, duration: 0.09, volume: 0.30, harmonics: [[1, 1], [2, 0.25]] });
  },
  select(ac) {
    tone(ac, { freq: 880, duration: 0.05, volume: 0.16 });
  },
  invalid(ac) {
    tone(ac, { freq: 140, duration: 0.09, volume: 0.28, harmonics: [[2, 0.3]] });
    tone(ac, { freq: 120, duration: 0.12, volume: 0.28, when: 0.09 });
  },
  capture(ac) {
    noiseBurst(ac, { duration: 0.16, volume: 0.55 });
    tone(ac, { freq: 180, duration: 0.16, volume: 0.35, harmonics: [[1, 1], [0.5, 0.5]] });
  },
  win(ac) {
    const notes = [523.25, 659.25, 783.99, 1046.5];
    const durations = [0.16, 0.16, 0.16, 0.34];
    const volumes = [0.30, 0.30, 0.30, 0.34];
    let t = 0;
    for (let i = 0; i < notes.length; i += 1) {
      tone(ac, { freq: notes[i], duration: durations[i], volume: volumes[i], when: t });
      t += durations[i];
    }
  },
  draw(ac) {
    tone(ac, { freq: 392, duration: 0.22, volume: 0.28 });
    tone(ac, { freq: 392, duration: 0.30, volume: 0.24, when: 0.24 });
  },
  turn(ac) {
    tone(ac, { freq: 988, duration: 0.05, volume: 0.12 });
  },
};

export function play(name) {
  if (!enabled) return;
  const effect = EFFECTS[name];
  if (!effect) return;
  try {
    const ac = audio();
    if (!ac) return;
    effect(ac);
  } catch (_) {
    /* audio is best-effort */
  }
}

// Called from a user gesture so the AudioContext is allowed to start.
export function unlockAudio() {
  try {
    audio();
  } catch (_) {
    /* ignore */
  }
}
