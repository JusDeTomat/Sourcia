/** Commandes globales : raccourcis clavier, palette ⌘K et menu natif du logiciel. */
const EVENT = 'docpme:command'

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

/** Raccourcis : touche → commande (avec ⌘ sur Mac, Ctrl ailleurs). */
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

/** Actions à exécuter par la page qui s'ouvre (ex. poser une question tapée dans la palette). */
export const pending = { question: null, searchQuery: null, documentsAction: null }
