import { useCallback, useEffect, useImperativeHandle, useRef, useState, type PointerEvent, type Ref } from 'react'
import { sendAudio, sendText, type CommandResponse, type CommandStatus, type Dashboard } from '../../lib/api'
import { announce, isFollowUp } from '../../lib/feedback'
import { useRecorder, type Recording } from '../../lib/recorder'
import { errorTone, startBeep, unlockAudio } from '../../lib/sounds'
import { speak, stopSpeaking } from '../../lib/speech'
import { useT } from '../../lib/i18n'
import { usePersistentState } from '../../lib/storage'
import { X } from 'lucide-react'
import { DemoDrawer } from './DemoDrawer'
import { PushToTalk } from './PushToTalk'
import { QuietToggle } from './QuietToggle'
import { StatusPill } from './StatusPill'
import { SuggestionChips } from './SuggestionChips'
import { Waveform } from './Waveform'
import type { Phase } from './types'

const HOLD_MS = 400 // held longer than this = push-to-talk; shorter = tap to toggle
const MAX_RECORDING_MS = 15000
const MIN_RECORDING_SEC = 0.6 // shorter = accidental tap on the counter; ignored
const SILENCE_LOUDNESS = 0.015 // loudest 20 ms frame below this = nothing was said
const ANSWER_WINDOW_MS = 6000 // after a question the mic waits this long for the answer to start
const END_SILENCE_MS = 1200 // a pause this long after speaking = done; send right away
const NO_SPEECH_MS = 8000 // a manual recording with no speech at all ends after this
const DEFAULT_UNCLEAR = 'Awaaz saaf nahi aayi, kripya dobara boliye.'

/** Lets the phone's bottom-bar mic button drive the soundbox. */
export type SoundboxHandle = {
  /** Start listening, or stop and send if already listening. Call from a tap (user gesture). */
  toggle: () => void
  /** Stop listening and speaking without sending anything. */
  cancel: () => void
}

type Props = {
  /** Dashboard at mount; an open question and its chips are restored from it after reload. */
  initialDashboard: Dashboard | null
  quiet: boolean
  onQuietChange: (quiet: boolean) => void
  onResult: (response: CommandResponse) => void
  /** 'panel' = the desktop countertop soundbox; 'sheet' = compact, inside the phone's slide-up sheet. */
  variant?: 'panel' | 'sheet'
  ref?: Ref<SoundboxHandle>
  onPhaseChange?: (phase: Phase) => void
  /** Called after a reply has been announced (the sheet can close itself after a finished entry). */
  onSettled?: (status: CommandStatus) => void
  onClose?: () => void
}

async function micAlreadyAllowed(): Promise<boolean> {
  try {
    const status = await navigator.permissions.query({ name: 'microphone' as PermissionName })
    return status.state === 'granted'
  } catch {
    return false
  }
}

export function Soundbox(props: Props) {
  const { initialDashboard, quiet, onQuietChange, onResult, variant = 'panel', ref, onPhaseChange, onSettled, onClose } = props
  const sheet = variant === 'sheet'
  const t = useT()
  const openFollowUp = initialDashboard?.open_follow_up
  const [phase, setPhase] = useState<Phase>(openFollowUp?.question ? 'clarify' : 'ready')
  const [reply, setReply] = useState<string | null>(openFollowUp?.question ?? null)
  const [heard, setHeard] = useState<string | null>(null)
  const [chips, setChips] = useState<string[]>(openFollowUp?.suggestions ?? [])
  const [answerWindow, setAnswerWindow] = useState(false) // auto-listening after a question
  const [drawerOpen, setDrawerOpen] = usePersistentState(sheet ? 'bolkhata.demoDrawerOpen.sheet' : 'bolkhata.demoDrawerOpen', !sheet)
  const recorder = useRecorder()
  const pressedAt = useRef(0)
  const stopTimer = useRef<number | undefined>(undefined)
  const unclearReply = useRef(initialDashboard?.unclear_reply ?? DEFAULT_UNCLEAR)
  const turn = useRef(0) // bumps on every new action so stale async work is dropped
  // Timers call the latest stopAndSend (it changes as state changes); set below.
  const stopAndSendRef = useRef<() => Promise<void>>(async () => {})

  useEffect(() => () => window.clearTimeout(stopTimer.current), [])
  useEffect(() => onPhaseChange?.(phase), [phase, onPhaseChange])

  // Phase to return to when nothing was sent: keep the question open if there is one.
  const idlePhase = useCallback((): Phase => (chips.length > 0 ? 'clarify' : 'ready'), [chips])

  const startListening = useCallback(
    async (limitMs: number, auto: boolean) => {
      unlockAudio()
      stopSpeaking()
      try {
        startBeep()
        await recorder.start({
          endSilenceMs: END_SILENCE_MS,
          noSpeechMs: auto ? ANSWER_WINDOW_MS : NO_SPEECH_MS,
          // Both end the recording; handleRecording decides (send, or treat as silence).
          onEndOfSpeech: () => void stopAndSendRef.current(),
          onNoSpeech: () => void stopAndSendRef.current(),
        })
      } catch {
        if (auto) return // quietly keep the question and chips; the shopkeeper can tap
        setPhase('ready')
        setReply(t('sb.micDenied'))
        errorTone()
        return
      }
      setPhase('listening')
      setAnswerWindow(auto)
      if (!auto) setHeard(null)
      window.clearTimeout(stopTimer.current)
      stopTimer.current = window.setTimeout(() => void stopAndSendRef.current(), limitMs)
    },
    [recorder, t],
  )

  const feedback = useCallback(
    async (response: CommandResponse, myTurn: number) => {
      onResult(response)
      unclearReply.current = response.dashboard.unclear_reply
      setReply(response.reply)
      setHeard(response.transcript)
      // Chips come from the open question, which survives an unclear answer.
      const open = response.dashboard.open_follow_up
      setChips(open?.suggestions ?? [])
      const unclear = response.status === 'unclear'
      setPhase(isFollowUp(response.status) || unclear || open ? 'clarify' : 'ready')

      await announce(response.status, response.reply, quiet)
      if (turn.current === myTurn) onSettled?.(response.status)

      // After a clarification question, reopen the mic for the answer.
      if (isFollowUp(response.status) && turn.current === myTurn && (await micAlreadyAllowed())) {
        if (turn.current === myTurn) void startListening(MAX_RECORDING_MS, true)
      }
    },
    [onResult, quiet, startListening, onSettled],
  )

  const submit = useCallback(
    async (send: () => Promise<CommandResponse>) => {
      const myTurn = ++turn.current
      setPhase('processing')
      try {
        const response = await send()
        if (turn.current === myTurn) await feedback(response, myTurn)
      } catch {
        if (turn.current !== myTurn) return
        setPhase('ready')
        setReply(t('sb.serverDown'))
        errorTone()
      }
    },
    [feedback, t],
  )

  /** Nothing usable was said: amber, speak the "unclear" line, save nothing. */
  const localUnclear = useCallback(() => {
    setPhase('clarify')
    setReply(unclearReply.current)
    errorTone()
    if (!quiet) void speak(unclearReply.current)
  }, [quiet])

  const handleRecording = useCallback(
    async (result: Recording | null, wasAuto: boolean) => {
      if (!result || result.durationSec < MIN_RECORDING_SEC) {
        setPhase(idlePhase()) // accidental tap: ignore silently
        return
      }
      if (result.loudness < SILENCE_LOUDNESS) {
        if (wasAuto) setPhase(idlePhase()) // no answer in the window: keep the question open
        else localUnclear()
        return
      }
      await submit(() => sendAudio(result.wav))
    },
    [idlePhase, localUnclear, submit],
  )

  const stopAndSend = useCallback(async () => {
    window.clearTimeout(stopTimer.current)
    const wasAuto = answerWindow
    setAnswerWindow(false)
    setPhase('processing')
    const result = await recorder.stop().catch(() => null)
    await handleRecording(result, wasAuto)
  }, [answerWindow, recorder, handleRecording])

  useEffect(() => {
    stopAndSendRef.current = stopAndSend
  }, [stopAndSend])

  const onPress = (event: PointerEvent<HTMLButtonElement>) => {
    event.preventDefault()
    if (phase === 'processing') return
    if (recorder.recording) {
      void stopAndSend() // second tap in tap-to-toggle mode, or answering early
      return
    }
    turn.current++
    pressedAt.current = Date.now()
    void startListening(MAX_RECORDING_MS, false)
  }

  const onRelease = () => {
    if (recorder.recording && !answerWindow && Date.now() - pressedAt.current > HOLD_MS) void stopAndSend()
  }

  const toggle = () => {
    if (phase === 'processing') return
    if (recorder.recording) {
      void stopAndSend()
      return
    }
    turn.current++
    pressedAt.current = Date.now()
    void startListening(MAX_RECORDING_MS, false)
  }

  const cancel = () => {
    turn.current++
    window.clearTimeout(stopTimer.current)
    setAnswerWindow(false)
    stopSpeaking()
    if (recorder.recording) void recorder.stop().catch(() => null)
    setPhase(idlePhase())
  }

  useImperativeHandle(ref, () => ({ toggle, cancel }))

  const sendPhrase = async (phrase: string) => {
    turn.current++
    window.clearTimeout(stopTimer.current)
    if (recorder.recording) await recorder.stop().catch(() => null) // drop the open answer window
    setAnswerWindow(false)
    unlockAudio()
    stopSpeaking()
    setHeard(phrase)
    void submit(() => sendText(phrase))
  }

  return (
    <div className={sheet ? 'flex flex-col items-center gap-4 px-5 pt-2 pb-5' : 'flex h-full flex-col items-center gap-6 px-6 py-8'}>
      {sheet && <div className="h-1 w-10 rounded-full bg-sb-text-muted/40" aria-hidden />}
      <div className="flex w-full items-center justify-between">
        <span className="font-mono text-sm tracking-widest text-sb-text-muted">BOL-KHATA</span>
        <div className="flex items-center gap-2">
          <StatusPill phase={phase} />
          {sheet && onClose && (
            <button
              type="button"
              onClick={() => {
                cancel()
                onClose()
              }}
              aria-label={t('common.close')}
              className="rounded-full p-1.5 text-sb-text-muted hover:bg-sb-surface hover:text-sb-text"
            >
              <X className="h-5 w-5" />
            </button>
          )}
        </div>
      </div>

      <div className={`flex w-full flex-col items-center justify-center gap-3 text-center ${sheet ? 'min-h-20' : 'min-h-32'}`}>
        <p className={`font-bold leading-snug text-sb-text ${sheet ? 'text-xl' : 'text-2xl lg:text-3xl'}`}>{reply ?? t('sb.idle')}</p>
        {heard && <p className="text-sm text-sb-text-muted">{t('sb.heard')}: “{heard}”</p>}
        {chips.length > 0 && phase !== 'processing' && (
          <SuggestionChips chips={chips} onPick={(chip) => void sendPhrase(chip)} />
        )}
      </div>

      {initialDashboard?.voice_ready === false && (
        <p role="status" className="w-full rounded-lg bg-sb-surface px-3 py-2 text-center text-xs font-medium text-state-warning">
          {t('sb.keyMissing')}
        </p>
      )}
      <PushToTalk phase={phase} onPress={onPress} onRelease={onRelease} size={sheet ? 'md' : 'lg'} />
      <Waveform analyser={recorder.analyser} />
      {answerWindow && phase === 'listening' ? (
        <div className="w-full max-w-xs">
          <p className="mb-1 text-center text-xs font-medium text-state-error">{t('sb.answerNow')}</p>
          <div className="h-1 overflow-hidden rounded-full bg-sb-surface">
            <div
              className="h-full origin-left bg-state-error"
              style={{ animation: `shrink ${ANSWER_WINDOW_MS}ms linear forwards` }}
            />
          </div>
        </div>
      ) : (
        <p className="text-center text-xs text-sb-text-muted">{t('sb.hint')}</p>
      )}

      <QuietToggle quiet={quiet} onChange={onQuietChange} />

      <div className={sheet ? 'w-full' : 'mt-auto w-full'}>
        <DemoDrawer
          open={drawerOpen}
          onToggle={() => setDrawerOpen(!drawerOpen)}
          onPick={(phrase) => void sendPhrase(phrase)}
          disabled={phase === 'processing'}
        />
      </div>
    </div>
  )
}
