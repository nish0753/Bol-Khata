// Spoken replies: Sarvam Bulbul through the backend (/api/tts, cached server-side),
// falling back to the browser's own Hindi voice when Sarvam is unavailable.
import { API_URL } from './api'

let current: HTMLAudioElement | null = null
const audioUrls = new Map<string, string>() // language|text -> object URL, so repeats cost nothing
let sarvamDown = false // after a 503 (no key / budget used), stop asking for this page load
let speechLang = 'hi-IN' // BCP-47 code of the app language; set by the app

/** Called when the app language changes (e.g. 'hi-IN', 'en-IN'). */
export function setSpeechLanguage(code: string) {
  speechLang = code
}

function pickBrowserVoice(): SpeechSynthesisVoice | undefined {
  const voices = window.speechSynthesis.getVoices()
  const base = speechLang.slice(0, 2).toLowerCase()
  const exact = voices.filter((v) => v.lang.replace('_', '-').toLowerCase() === speechLang.toLowerCase())
  const sameLanguage = exact.length ? exact : voices.filter((v) => v.lang.toLowerCase().startsWith(base))
  // Prefer natural/neural voices (Edge "… Online (Natural)", Chrome "Google …").
  return (
    sameLanguage.find((v) => /natural|online/i.test(v.name)) ??
    sameLanguage.find((v) => /google/i.test(v.name)) ??
    sameLanguage[0] ??
    voices.find((v) => v.lang === 'en-IN')
  )
}

// Voices load asynchronously in Chrome; touching the list early warms it up.
if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
  window.speechSynthesis.getVoices()
  window.speechSynthesis.onvoiceschanged = () => window.speechSynthesis.getVoices()
}

function speakWithBrowser(text: string): Promise<void> {
  if (!('speechSynthesis' in window)) return Promise.resolve()
  return new Promise((resolve) => {
    const utterance = new SpeechSynthesisUtterance(text)
    const voice = pickBrowserVoice()
    if (voice) utterance.voice = voice
    utterance.lang = voice?.lang ?? speechLang
    utterance.rate = 0.95
    utterance.onend = () => resolve()
    utterance.onerror = () => resolve()
    window.speechSynthesis.speak(utterance)
  })
}

async function sarvamAudioUrl(text: string): Promise<string | null> {
  const cacheKey = `${speechLang}|${text}`
  const cached = audioUrls.get(cacheKey)
  if (cached) return cached
  if (sarvamDown) return null
  try {
    const response = await fetch(`${API_URL}/api/tts`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    })
    if (response.status === 503) {
      sarvamDown = true
      return null
    }
    if (!response.ok) return null
    const url = URL.createObjectURL(await response.blob())
    audioUrls.set(cacheKey, url)
    return url
  } catch {
    return null
  }
}

/** Speak a reply aloud. Resolves when speech ends. */
export async function speak(text: string): Promise<void> {
  if (!text) return
  stopSpeaking()
  const url = await sarvamAudioUrl(text)
  if (!url) return speakWithBrowser(text)
  const audio = new Audio(url)
  current = audio
  await new Promise<void>((resolve) => {
    audio.onended = () => resolve()
    audio.onerror = () => resolve()
    audio.play().catch(() => {
      // Autoplay blocked or decode error: fall back to the browser voice.
      void speakWithBrowser(text).then(resolve)
    })
  })
  if (current === audio) current = null
}

export function stopSpeaking() {
  current?.pause()
  current = null
  if ('speechSynthesis' in window) window.speechSynthesis.cancel()
}
