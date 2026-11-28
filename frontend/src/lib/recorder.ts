// Microphone recording: MediaRecorder for capture, an AnalyserNode for the live
// waveform and end-of-speech detection, and conversion to 16 kHz mono WAV
// (a format Gemini accepts) with leading/trailing silence trimmed.

import { useCallback, useRef, useState } from 'react'

/** loudness: the loudest 20 ms frame's RMS (0..1); near 0 means silence. */
export type Recording = { wav: Blob; durationSec: number; loudness: number }

const TARGET_RATE = 16000

/** End-of-speech detection. Tuned for a shop counter; see docs/context/progress-tracker.md. */
export type ListenOptions = {
  /** Called once when speech was heard and then ~endSilenceMs of silence followed. */
  onEndOfSpeech?: () => void
  /** Called once when nothing was said within noSpeechMs. */
  onNoSpeech?: () => void
  endSilenceMs?: number
  noSpeechMs?: number
}

const POLL_MS = 50
const CALIBRATE_FROM_MS = 150 // skip the start beep
const CALIBRATE_UNTIL_MS = 450 // room noise is measured in this window
const MIN_SPEECH_MS = 200 // this much voiced audio counts as "started speaking"
const MIN_THRESHOLD = 0.02 // RMS; never treat quieter sound as speech
const NOISE_MULTIPLIER = 2.5 // speech must be this much louder than the room

export function useRecorder() {
  const [recording, setRecording] = useState(false)
  const [analyser, setAnalyser] = useState<AnalyserNode | null>(null)
  const mediaRecorder = useRef<MediaRecorder | null>(null)
  const chunks = useRef<Blob[]>([])
  const stream = useRef<MediaStream | null>(null)
  const ctx = useRef<AudioContext | null>(null)
  const poll = useRef<number | undefined>(undefined)

  const cleanup = useCallback(() => {
    window.clearInterval(poll.current)
    poll.current = undefined
    stream.current?.getTracks().forEach((t) => t.stop())
    stream.current = null
    void ctx.current?.close()
    ctx.current = null
    setAnalyser(null)
    setRecording(false)
  }, [])

  const start = useCallback(async (options: ListenOptions = {}) => {
    const media = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
    })
    stream.current = media
    ctx.current = new AudioContext()
    const node = ctx.current.createAnalyser()
    node.fftSize = 1024
    ctx.current.createMediaStreamSource(media).connect(node)
    setAnalyser(node)

    chunks.current = []
    const recorder = new MediaRecorder(media)
    recorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.current.push(event.data)
    }
    recorder.start()
    mediaRecorder.current = recorder
    setRecording(true)
    poll.current = watchForEndOfSpeech(node, options)
  }, [])

  const stop = useCallback(async (): Promise<Recording | null> => {
    const recorder = mediaRecorder.current
    if (!recorder || recorder.state === 'inactive') {
      cleanup()
      return null
    }
    const stopped = new Promise<void>((resolve) => {
      recorder.onstop = () => resolve()
    })
    recorder.stop()
    await stopped
    const blob = new Blob(chunks.current, { type: recorder.mimeType })
    cleanup()
    if (blob.size === 0) return null
    return toWav(blob)
  }, [cleanup])

  return { recording, analyser, start, stop }
}

/** Polls the mic level: speech starts above an adaptive threshold, ends after a pause.
 *  Returns the interval id (cleared by the recorder's cleanup, or here once it fires). */
function watchForEndOfSpeech(node: AnalyserNode, options: ListenOptions): number | undefined {
  const { onEndOfSpeech, onNoSpeech, endSilenceMs = 1200, noSpeechMs = 8000 } = options
  if (!onEndOfSpeech && !onNoSpeech) return undefined
  const buffer = new Float32Array(node.fftSize)
  const startedAt = performance.now()
  let noise: number[] = []
  let threshold = MIN_THRESHOLD
  let voicedMs = 0
  let speaking = false
  let lastVoiceAt = 0
  let done = false
  const finish = (callback?: () => void) => {
    if (done) return
    done = true
    window.clearInterval(id)
    callback?.()
  }
  const id = window.setInterval(() => {
    node.getFloatTimeDomainData(buffer)
    let sum = 0
    for (let i = 0; i < buffer.length; i++) sum += buffer[i] * buffer[i]
    const rms = Math.sqrt(sum / buffer.length)
    const now = performance.now()
    const elapsed = now - startedAt

    if (elapsed < CALIBRATE_UNTIL_MS) {
      if (elapsed >= CALIBRATE_FROM_MS) noise.push(rms)
      return
    }
    if (noise.length) {
      const room = noise.reduce((a, b) => a + b, 0) / noise.length
      threshold = Math.max(MIN_THRESHOLD, room * NOISE_MULTIPLIER)
      noise = []
    }

    if (rms > threshold) {
      voicedMs += POLL_MS
      lastVoiceAt = now
      if (voicedMs >= MIN_SPEECH_MS) speaking = true
    } else if (!speaking) {
      voicedMs = Math.max(0, voicedMs - POLL_MS) // a click or bump doesn't add up
    }

    if (speaking && now - lastVoiceAt >= endSilenceMs) finish(onEndOfSpeech)
    else if (!speaking && elapsed >= noSpeechMs) finish(onNoSpeech)
  }, POLL_MS)
  return id
}

async function toWav(blob: Blob): Promise<Recording> {
  const decodeCtx = new AudioContext()
  try {
    const decoded = await decodeCtx.decodeAudioData(await blob.arrayBuffer())
    const length = Math.max(1, Math.ceil(decoded.duration * TARGET_RATE))
    const offline = new OfflineAudioContext(1, length, TARGET_RATE)
    const source = offline.createBufferSource()
    source.buffer = decoded
    source.connect(offline.destination)
    source.start()
    const rendered = await offline.startRendering()
    const samples = rendered.getChannelData(0)
    const loudness = peakFrameRms(samples)
    return { wav: encodeWav(trimSilence(samples, loudness), TARGET_RATE), durationSec: decoded.duration, loudness }
  } finally {
    void decodeCtx.close()
  }
}

function peakFrameRms(samples: Float32Array): number {
  const frame = TARGET_RATE / 50 // 20 ms
  let peak = 0
  for (let start = 0; start < samples.length; start += frame) {
    const end = Math.min(samples.length, start + frame)
    let sum = 0
    for (let i = start; i < end; i++) sum += samples[i] * samples[i]
    peak = Math.max(peak, Math.sqrt(sum / Math.max(1, end - start)))
  }
  return peak
}

/** Drop leading/trailing silence (keeping 250 ms of padding) so less audio is uploaded and parsed. */
function trimSilence(samples: Float32Array, loudness: number): Float32Array {
  const frame = TARGET_RATE / 50 // 20 ms
  const floor = Math.max(0.01, loudness * 0.1)
  const voiced = (start: number) => {
    let sum = 0
    const end = Math.min(samples.length, start + frame)
    for (let i = start; i < end; i++) sum += samples[i] * samples[i]
    return Math.sqrt(sum / Math.max(1, end - start)) > floor
  }
  let first = 0
  while (first < samples.length && !voiced(first)) first += frame
  let last = samples.length - frame
  while (last > first && !voiced(last)) last -= frame
  if (first >= samples.length) return samples // all quiet: leave as is, the caller rejects it
  const pad = TARGET_RATE / 4
  return samples.subarray(Math.max(0, first - pad), Math.min(samples.length, last + frame + pad))
}

function encodeWav(samples: Float32Array, sampleRate: number): Blob {
  const buffer = new ArrayBuffer(44 + samples.length * 2)
  const view = new DataView(buffer)
  const write = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i))
  }
  write(0, 'RIFF')
  view.setUint32(4, 36 + samples.length * 2, true)
  write(8, 'WAVE')
  write(12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true) // PCM
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  write(36, 'data')
  view.setUint32(40, samples.length * 2, true)
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]))
    view.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true)
  }
  return new Blob([buffer], { type: 'audio/wav' })
}
