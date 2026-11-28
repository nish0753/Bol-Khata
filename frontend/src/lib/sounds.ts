// Soundbox cues generated with the Web Audio API (no audio files).

let context: AudioContext | null = null

function audio(): AudioContext {
  context ??= new AudioContext()
  if (context.state === 'suspended') void context.resume()
  return context
}

type Note = { freq: number; start: number; duration: number; gain: number; type?: OscillatorType }

function play(notes: Note[]) {
  const ctx = audio()
  const now = ctx.currentTime
  for (const note of notes) {
    const osc = ctx.createOscillator()
    const gain = ctx.createGain()
    osc.type = note.type ?? 'sine'
    osc.frequency.value = note.freq
    const t0 = now + note.start
    gain.gain.setValueAtTime(0.0001, t0)
    gain.gain.exponentialRampToValueAtTime(note.gain, t0 + 0.01)
    gain.gain.exponentialRampToValueAtTime(0.0001, t0 + note.duration)
    osc.connect(gain).connect(ctx.destination)
    osc.start(t0)
    osc.stop(t0 + note.duration + 0.02)
  }
}

/** Short crisp beep when recording starts. */
export function startBeep() {
  play([{ freq: 1320, start: 0, duration: 0.09, gain: 0.25, type: 'square' }])
}

/** Happy double chime when an entry is saved. */
export function successChime() {
  play([
    { freq: 880, start: 0, duration: 0.18, gain: 0.3 },
    { freq: 1318.5, start: 0.14, duration: 0.3, gain: 0.3 },
  ])
}

/** Soft low tone on error or unclear speech. */
export function errorTone() {
  play([{ freq: 220, start: 0, duration: 0.45, gain: 0.25, type: 'triangle' }])
}

/** Quiet confirmation beep (quiet mode, and questions). */
export function softBeep() {
  play([{ freq: 660, start: 0, duration: 0.12, gain: 0.08 }])
}

/** Call from a user gesture so later cues are allowed to play. */
export function unlockAudio() {
  audio()
}
