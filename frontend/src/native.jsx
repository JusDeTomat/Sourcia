/** Bridge with the desktop app: native dialogs and opening documents. */
import { api } from './api'

function bridge() {
  if (window.pywebview?.api) return Promise.resolve(window.pywebview.api)
  return new Promise((resolve) => window.addEventListener('pywebviewready', () => resolve(window.pywebview.api), { once: true }))
}

/** "Open" dialog: returns the paths of the chosen files or folders. */
export async function pickPaths(folder, directory = '') {
  return (await (await bridge()).pick(folder, directory)) || []
}

/** "Save as" dialog for text (CSV, Markdown...). */
export async function saveText(filename, content) {
  return (await bridge()).save_text(filename, content)
}

/** "Save as" dialog for a base64-encoded binary file (PDF). */
export async function saveBase64(filename, base64) {
  return (await bridge()).save_base64(filename, base64)
}

export const openDocument = (id) => api.post(`/api/documents/${id}/open`)

/** Opens a document in the system application (Preview, Word, Excel...). */
export function DocLink({ documentId, className, children }) {
  return (
    <button type="button" className={className} onClick={() => openDocument(documentId)}>
      {children}
    </button>
  )
}

/** CSV export through "Save as". */
export function ExportLink({ href, filename, className, children }) {
  const save = async () => saveText(filename, await fetch(href).then((r) => r.text()))
  return (
    <button type="button" className={className} onClick={save}>
      {children}
    </button>
  )
}
