// Moving between our pages without reloading. A new page's address must also be added in twiggy/web.py.
import { type ReactNode, useSyncExternalStore } from 'react'

export type Path = '/' | '/login' | '/signup' | '/guest' | '/profile' | '/connect'

const CHANGED = 'twiggy-page'

export function go(path: Path, { replace = false } = {}) {
  history[replace ? 'replaceState' : 'pushState'](null, '', path)
  dispatchEvent(new Event(CHANGED))
  scrollTo(0, 0)
}

function listen(onChange: () => void) {
  addEventListener(CHANGED, onChange)
  addEventListener('popstate', onChange) // the browser's back and forward buttons
  return () => {
    removeEventListener(CHANGED, onChange)
    removeEventListener('popstate', onChange)
  }
}

export const usePath = () => useSyncExternalStore(listen, () => location.pathname)

export function Link({ to, className, label, children }: {
  to: Path
  className?: string
  label?: string
  children: ReactNode
}) {
  return (
    <a
      href={to}
      className={className}
      aria-label={label}
      onClick={(event) => {
        if (event.ctrlKey || event.metaKey || event.shiftKey) return // opening a new tab: leave it to the browser
        event.preventDefault()
        go(to)
      }}
    >
      {children}
    </a>
  )
}
