/** Pont avec le logiciel de bureau : boîtes de dialogue natives et ouverture des documents. */
import { api } from './api'

function bridge() {
  if (window.pywebview?.api) return Promise.resolve(window.pywebview.api)
  return new Promise((resolve) => window.addEventListener('pywebviewready', () => resolve(window.pywebview.api), { once: true }))
}

/** Boîte de dialogue « Ouvrir » : renvoie les chemins des fichiers ou dossiers choisis. */
export async function pickPaths(folder) {
  return (await (await bridge()).pick(folder)) || []
}

/** Boîte de dialogue « Enregistrer sous » pour un texte (CSV, Markdown…). */
export async function saveText(filename, content) {
  return (await bridge()).save_text(filename, content)
}

/** Boîte de dialogue « Enregistrer sous » pour un fichier binaire encodé en base64 (PDF). */
export async function saveBase64(filename, base64) {
  return (await bridge()).save_base64(filename, base64)
}

export const openDocument = (id) => api.post(`/api/documents/${id}/open`)

/** Ouvre un document dans l'application du système (Aperçu, Word, Excel…). */
export function DocLink({ documentId, className, children }) {
  return (
    <button type="button" className={className} onClick={() => openDocument(documentId)}>
      {children}
    </button>
  )
}

/** Export CSV via « Enregistrer sous ». */
export function ExportLink({ href, filename, className, children }) {
  const save = async () => saveText(filename, await fetch(href).then((r) => r.text()))
  return (
    <button type="button" className={className} onClick={save}>
      {children}
    </button>
  )
}
