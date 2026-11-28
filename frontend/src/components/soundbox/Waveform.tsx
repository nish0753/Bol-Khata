import { useEffect, useRef } from 'react'

const BARS = 32

/** Live audio bars from an AnalyserNode; a flat line when idle. */
export function Waveform({ analyser }: { analyser: AnalyserNode | null }) {
  const canvas = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const el = canvas.current
    const g = el?.getContext('2d')
    if (!el || !g) return
    const color = getComputedStyle(el).color
    const data = new Uint8Array(analyser?.fftSize ?? 1024)
    let frame = 0

    const draw = () => {
      const { width, height } = el
      g.clearRect(0, 0, width, height)
      g.fillStyle = color
      const slot = width / BARS
      for (let i = 0; i < BARS; i++) {
        let level = 0.04
        if (analyser) {
          analyser.getByteTimeDomainData(data)
          const start = Math.floor((i / BARS) * data.length)
          const end = Math.floor(((i + 1) / BARS) * data.length)
          let peak = 0
          for (let j = start; j < end; j++) peak = Math.max(peak, Math.abs(data[j] - 128) / 128)
          level = Math.max(0.04, Math.min(1, peak * 2.2))
        }
        const barHeight = level * height
        g.fillRect(i * slot + slot * 0.2, (height - barHeight) / 2, slot * 0.6, barHeight)
      }
      if (analyser) frame = requestAnimationFrame(draw)
    }
    draw()
    return () => cancelAnimationFrame(frame)
  }, [analyser])

  return (
    <canvas
      ref={canvas}
      width={320}
      height={56}
      aria-hidden
      className={`h-14 w-full max-w-xs ${analyser ? 'text-state-error' : 'text-sb-text-muted/40'}`}
    />
  )
}
