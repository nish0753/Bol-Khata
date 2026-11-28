import { BatteryFull, Signal, Wifi } from 'lucide-react'
import type { ReactNode } from 'react'
import { useNow } from '../../lib/useNow'

/**
 * Android phone mock around the companion app (desktop only; on small screens the app fills the screen).
 * The screen uses translateZ(0) so `fixed` overlays inside it (profile, bottom sheets) stay inside the phone.
 */
export function PhoneFrame({ children }: { children: ReactNode }) {
  const now = useNow(30000)
  const time = new Date(now).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false })

  return (
    <div className="flex h-full items-center justify-center lg:p-6">
      <div className="relative w-full lg:h-[min(860px,calc(100vh-3rem))] lg:w-[400px] lg:rounded-[3rem] lg:bg-device-frame lg:p-3 lg:shadow-[0_30px_80px_-20px_rgba(15,23,42,0.55)] lg:ring-1 lg:ring-device-edge">
        <span className="absolute top-32 -right-1 hidden h-16 w-1 rounded-r bg-device-edge lg:block" aria-hidden />
        <span className="absolute top-52 -right-1 hidden h-24 w-1 rounded-r bg-device-edge lg:block" aria-hidden />

        <div className="relative flex h-[100dvh] flex-col overflow-hidden bg-bg-base [transform:translateZ(0)] lg:h-full lg:rounded-[2.4rem]">
          {/* Fake status bar only on desktop; a real phone has its own. */}
          <div className="relative hidden items-center justify-between bg-bg-surface px-6 pt-2.5 pb-1 text-xs font-semibold text-text-primary lg:flex">
            <span className="font-mono">{time}</span>
            <span className="absolute top-2 left-1/2 hidden h-4 w-4 -translate-x-1/2 rounded-full bg-device-frame lg:block" aria-hidden />
            <span className="flex items-center gap-1.5" aria-hidden>
              <Signal className="h-3.5 w-3.5" />
              <Wifi className="h-3.5 w-3.5" />
              <BatteryFull className="h-4 w-4" />
            </span>
          </div>

          {children}

          <div className="hidden justify-center bg-bg-surface pt-1 pb-2 lg:flex" aria-hidden>
            <span className="h-1 w-28 rounded-full bg-text-primary/70" />
          </div>
        </div>
      </div>
    </div>
  )
}
