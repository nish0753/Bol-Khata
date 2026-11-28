import { useSyncExternalStore } from 'react'

/** True while the CSS media query matches (e.g. '(max-width: 1023px)'). */
export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const list = window.matchMedia(query)
      list.addEventListener('change', onChange)
      return () => list.removeEventListener('change', onChange)
    },
    () => window.matchMedia(query).matches,
    () => false,
  )
}

/** Phones and small tablets: below Tailwind's `lg` breakpoint. */
export const MOBILE_QUERY = '(max-width: 1023px)'
