import { useCallback, useEffect, useRef, useState } from 'react'
import { Dashboard } from './components/dashboard/Dashboard'
import type { Flash } from './components/dashboard/types'
import { Soundbox, type SoundboxHandle } from './components/soundbox/Soundbox'
import type { Phase } from './components/soundbox/types'
import { getDashboard, type CommandResponse, type CommandStatus, type Dashboard as DashboardData } from './lib/api'
import { announce, isFollowUp } from './lib/feedback'
import { LangContext, translate, type Lang } from './lib/i18n'
import { errorTone } from './lib/sounds'
import { setSpeechLanguage } from './lib/speech'
import { usePersistentState } from './lib/storage'
import { MOBILE_QUERY, useMediaQuery } from './lib/useMediaQuery'

// Several phones share one khata, so pull changes made elsewhere (entries, receipts) while the tab is open.
const POLL_MS = 3000

/** Ignores server_time, which changes on every request. */
function sameData(a: DashboardData, b: DashboardData): boolean {
  return JSON.stringify({ ...a, server_time: '' }) === JSON.stringify({ ...b, server_time: '' })
}

export default function App() {
  const [dashboard, setDashboard] = useState<DashboardData | null>(null)
  const [backendDown, setBackendDown] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [quiet, setQuiet] = usePersistentState('bolkhata.quiet', false)
  const [flash, setFlash] = useState<Flash | null>(null)
  const [toast, setToast] = useState<string | null>(null)
  const toastTimer = useRef<number | undefined>(undefined)
  const flashNonce = useRef(0)
  const latest = useRef<DashboardData | null>(null) // the dashboard on screen, for the poller
  const generation = useRef(0) // bumps on every own result, so an older poll answer is dropped
  // Phones: no countertop panel; a mic button in the app opens the soundbox as a bottom sheet.
  const isMobile = useMediaQuery(MOBILE_QUERY)
  const soundbox = useRef<SoundboxHandle>(null)
  const [sheetOpen, setSheetOpen] = useState(false)
  const [voicePhase, setVoicePhase] = useState<Phase>('ready')
  const closeTimer = useRef<number | undefined>(undefined)
  // Language comes from the backend setting; the last one is cached for the first paint.
  const [cachedLang, setCachedLang] = usePersistentState<Lang>('bolkhata.lang', 'hinglish')
  const lang: Lang = dashboard?.language.code ?? cachedLang
  const t = (key: Parameters<typeof translate>[1]) => translate(lang, key)

  useEffect(() => {
    const code = dashboard?.language.code
    if (!code) return
    setCachedLang(code)
    const option = dashboard.language.options.find((o) => o.code === code)
    setSpeechLanguage(option?.speech ?? 'hi-IN')
    document.documentElement.lang = option?.speech ?? 'hi-IN'
  }, [dashboard, setCachedLang])

  useEffect(() => {
    latest.current = dashboard
  }, [dashboard])

  useEffect(() => {
    getDashboard()
      .then(setDashboard)
      .catch(() => setBackendDown(true))
      .finally(() => setLoaded(true))
  }, [])

  // Live updates from other phones: poll while visible, and refresh at once on return to the tab.
  useEffect(() => {
    let inFlight = false
    const refresh = () => {
      if (document.hidden || inFlight || !latest.current) return
      inFlight = true
      const gen = generation.current
      getDashboard()
        .then((next) => {
          const prev = latest.current
          if (generation.current !== gen || !prev || sameData(prev, next)) return
          // A new entry saved on another phone flashes its row, like a local one.
          const top = next.recent_transactions[0]
          if (top && top.id !== prev.recent_transactions[0]?.id && top.status === 'saved' && top.customer_id) {
            flashNonce.current += 1
            const change = top.type === 'payment' || top.credit_amount === 0 ? 'payment' : 'credit'
            setFlash({ customerId: top.customer_id, change, nonce: flashNonce.current })
          }
          setDashboard(next)
          setBackendDown(false)
        })
        .catch(() => {}) // a missed poll is fine; the next one retries
        .finally(() => {
          inFlight = false
        })
    }
    const timer = window.setInterval(refresh, POLL_MS)
    document.addEventListener('visibilitychange', refresh)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', refresh)
    }
  }, [])

  const showToast = useCallback((message: string) => {
    setToast(message)
    window.clearTimeout(toastTimer.current)
    toastTimer.current = window.setTimeout(() => setToast(null), 4000)
  }, [])

  // Any command result (soundbox or dashboard button) updates state and flashes the row.
  const onResult = useCallback((response: CommandResponse) => {
    generation.current += 1
    setDashboard(response.dashboard)
    setBackendDown(false)
    if (response.changed_customer_id && response.change) {
      flashNonce.current += 1
      setFlash({ customerId: response.changed_customer_id, change: response.change, nonce: flashNonce.current })
    }
  }, [])

  // Dashboard buttons (undo, edit, delete) get the same sounds/speech as voice commands.
  const onDashboardResult = useCallback(
    (response: CommandResponse) => {
      onResult(response)
      void announce(response.status, response.reply, quiet)
      showToast(response.reply)
    },
    [onResult, quiet, showToast],
  )

  const onDashboardError = useCallback(
    (message: string) => {
      errorTone()
      showToast(message)
    },
    [showToast],
  )

  const openMic = useCallback(() => {
    window.clearTimeout(closeTimer.current)
    setSheetOpen(true)
    soundbox.current?.toggle() // synchronous in the tap, so the browser allows the mic
  }, [])

  const closeSheet = useCallback(() => {
    window.clearTimeout(closeTimer.current)
    soundbox.current?.cancel()
    setSheetOpen(false)
  }, [])

  // After a finished entry the sheet slides away by itself; questions keep it open.
  const onSettled = useCallback((status: CommandStatus) => {
    if (isFollowUp(status) || status === 'unclear' || status === 'error') return
    window.clearTimeout(closeTimer.current)
    closeTimer.current = window.setTimeout(() => setSheetOpen(false), 2500)
  }, [])

  const onPhaseChange = useCallback((phase: Phase) => {
    setVoicePhase(phase)
    if (phase === 'listening' || phase === 'processing') window.clearTimeout(closeTimer.current)
  }, [])

  const toastView = toast && (
    <div
      role="status"
      className="fixed bottom-28 left-1/2 z-[60] max-w-[340px] -translate-x-1/2 rounded-2xl bg-text-primary px-5 py-2.5 text-center text-sm text-white shadow-lg lg:bottom-24 lg:left-[70%]"
    >
      {toast}
    </div>
  )

  if (isMobile) {
    return (
      <LangContext.Provider value={lang}>
        <div className="h-[100dvh] overflow-hidden bg-bg-base text-text-primary">
          {dashboard ? (
            <Dashboard
              dashboard={dashboard}
              flash={flash}
              onResult={onDashboardResult}
              onError={onDashboardError}
              onMic={openMic}
              micPhase={voicePhase}
            />
          ) : (
            <div className="flex h-full items-center justify-center p-6 text-center text-text-muted">
              {backendDown ? <span className="text-state-error">{t('app.backendDown')}</span> : t('app.loading')}
            </div>
          )}

          {loaded && (
            <div className={`fixed inset-0 z-[55] ${sheetOpen ? '' : 'pointer-events-none'}`} aria-hidden={!sheetOpen}>
              <button
                type="button"
                tabIndex={-1}
                aria-label={t('common.close')}
                onClick={closeSheet}
                className={`absolute inset-0 bg-text-primary/45 transition-opacity duration-300 ${sheetOpen ? 'opacity-100' : 'opacity-0'}`}
              />
              <div
                className={`absolute inset-x-0 bottom-0 max-h-[88dvh] overflow-y-auto rounded-t-3xl bg-sb-bg pb-[env(safe-area-inset-bottom)] text-sb-text shadow-2xl transition-transform duration-300 ease-out ${
                  sheetOpen ? 'translate-y-0' : 'translate-y-full'
                }`}
              >
                <Soundbox
                  ref={soundbox}
                  variant="sheet"
                  initialDashboard={dashboard}
                  quiet={quiet}
                  onQuietChange={setQuiet}
                  onResult={onResult}
                  onPhaseChange={onPhaseChange}
                  onSettled={onSettled}
                  onClose={() => setSheetOpen(false)}
                />
              </div>
            </div>
          )}
          {toastView}
        </div>
      </LangContext.Provider>
    )
  }

  return (
    <LangContext.Provider value={lang}>
      <div className="flex min-h-full flex-col lg:h-full lg:flex-row">
        <section className="bg-sb-bg text-sb-text lg:w-2/5 lg:overflow-y-auto">
          {loaded ? (
            <Soundbox initialDashboard={dashboard} quiet={quiet} onQuietChange={setQuiet} onResult={onResult} />
          ) : (
            <div className="flex h-full min-h-96 items-center justify-center text-sb-text-muted">{t('app.loading')}</div>
          )}
        </section>

        <section className="flex-1 bg-bg-base text-text-primary lg:w-3/5 lg:overflow-hidden lg:bg-[radial-gradient(ellipse_at_top,var(--color-bg-base),var(--color-device-backdrop))]">
          {dashboard ? (
            <Dashboard dashboard={dashboard} flash={flash} onResult={onDashboardResult} onError={onDashboardError} />
          ) : (
            <div className="flex h-full min-h-96 items-center justify-center text-text-muted">
              {backendDown ? (
                <span className="text-state-error">{t('app.backendDown')}</span>
              ) : (
                t('app.loading')
              )}
            </div>
          )}
        </section>

        {toastView}
      </div>
    </LangContext.Provider>
  )
}
