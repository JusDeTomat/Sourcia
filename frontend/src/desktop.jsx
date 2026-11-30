/** Intégration avec le logiciel de bureau (fenêtre native pywebview). */
import { api } from './api'

export const desktop = { enabled: false }

/** Attend que le pont Python ↔ JavaScript soit prêt. */
function bridge() {
  if (window.pywebview?.api) return Promise.resolve(window.pywebview.api)
  return new Promise((resolve) => window.addEventListener('pywebviewready', () => resolve(window.pywebview.api), { once: true }))
}

/** Ouvre la boîte de dialogue native et renvoie les chemins choisis. */
export async function pickPaths(folder) {
  const api = await bridge()
  return (await api.pick(folder)) || []
}

/** Enregistre un fichier (export CSV) via la boîte de dialogue native. */
export async function saveExport(url, filename) {
  const res = await fetch(url, { credentials: 'same-origin' })
  const text = await res.text()
  const native = await bridge()
  return native.save_text(filename, text)
}

/** Lien vers un document : dans le navigateur, ouvre un onglet ; dans le logiciel, l'application du système. */
export function DocLink({ documentId, page, extension, className, children }) {
  if (desktop.enabled) {
    return (
      <button type="button" className={className} onClick={() => api.post(`/api/desktop/open/${documentId}`)}>
        {children}
      </button>
    )
  }
  const href = `/api/documents/${documentId}/file${extension === 'pdf' && page ? `#page=${page}` : ''}`
  return (
    <a href={href} target="_blank" rel="noopener" className={className}>
      {children}
    </a>
  )
}

/** Lien d'export CSV : téléchargement dans le navigateur, boîte « Enregistrer sous » dans le logiciel. */
export function ExportLink({ href, filename, className, children }) {
  if (desktop.enabled) {
    return (
      <button type="button" className={className} onClick={() => saveExport(href, filename)}>
        {children}
      </button>
    )
  }
  return (
    <a href={href} className={className}>
      {children}
    </a>
  )
}
