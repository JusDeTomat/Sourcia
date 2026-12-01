/**
 * Bridge with the desktop app: native dialogs and opening documents.
 * In server mode (Docker, NAS) the interface runs in a browser: files are downloaded instead.
 */
import { api } from './api'

/** Set from /api/app at start-up. */
export const platform = { server: false }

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
  if (platform.server) return download(filename, new Blob([content], { type: 'text/plain;charset=utf-8' }))
  return (await bridge()).save_text(filename, content)
}

function download(filename, blob) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}

/** "Save as" dialog for a base64-encoded binary file (PDF). */
export async function saveBase64(filename, base64) {
  if (platform.server) {
    const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0))
    return download(filename, new Blob([bytes], { type: 'application/pdf' }))
  }
  return (await bridge()).save_base64(filename, base64)
}

/** Desktop: opens the document in its application. Browser: downloads the original file. */
export function openDocument(id) {
  if (platform.server) {
    window.location.href = `/api/documents/${id}/file`
    return Promise.resolve()
  }
  return api.post(`/api/documents/${id}/open`)
}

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
