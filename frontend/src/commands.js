/** Global commands: keyboard shortcuts, the ⌘K palette and the native app menu. */
const EVENT = 'sourcia:command'

export function runCommand(name, detail) {
  window.dispatchEvent(new CustomEvent(EVENT, { detail: { name, ...detail } }))
}

export function onCommand(handler) {
  const listener = (e) => handler(e.detail)
  window.addEventListener(EVENT, listener)
  return () => window.removeEventListener(EVENT, listener)
}

export const isMac = /Mac/.test(navigator.platform)
export const MOD = isMac ? '⌘' : 'Ctrl+'

/** Shortcuts: key → command (with ⌘ on Mac, Ctrl elsewhere). */
export const SHORTCUTS = {
  k: 'palette',
  n: 'new',
  f: 'search',
  d: 'documents',
  ',': 'settings',
}

export function installShortcuts() {
  window.addEventListener('keydown', (e) => {
    const mod = isMac ? e.metaKey : e.ctrlKey
    if (!mod || e.altKey || e.shiftKey) return
    const name = SHORTCUTS[e.key.toLowerCase()]
    if (!name) return
    e.preventDefault()
    runCommand(name)
  })
}

/** Work for the page that opens next (e.g. ask a question typed in the palette). */
export const pending = { question: null, searchQuery: null, documentsAction: null }
