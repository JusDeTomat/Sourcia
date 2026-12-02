import { t } from './i18n'

const HEADERS = { 'X-Requested-With': 'sourcia' }

class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

async function handle(res) {
  if (res.ok) {
    const type = res.headers.get('content-type') || ''
    return type.includes('application/json') ? res.json() : res
  }
  let message = t('api.error')
  try {
    const body = await res.json()
    if (typeof body.detail === 'string') message = body.detail
    else if (Array.isArray(body.detail)) message = t('api.check_input')
  } catch {}
  if (res.status === 413) message = message || t('api.too_large')
  if (res.status === 401 && api.onUnauthorized) api.onUnauthorized()
  throw new ApiError(res.status, message)
}

export const api = {
  onUnauthorized: null,
  get: (url) => fetch(url, { credentials: 'same-origin' }).then(handle),
  post: (url, body) =>
    fetch(url, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { ...HEADERS, 'Content-Type': 'application/json' },
      body: JSON.stringify(body ?? {}),
    }).then(handle),
  patch: (url, body) =>
    fetch(url, {
      method: 'PATCH',
      credentials: 'same-origin',
      headers: { ...HEADERS, 'Content-Type': 'application/json' },
      body: JSON.stringify(body ?? {}),
    }).then(handle),
  put: (url, body) =>
    fetch(url, {
      method: 'PUT',
      credentials: 'same-origin',
      headers: { ...HEADERS, 'Content-Type': 'application/json' },
      body: JSON.stringify(body ?? {}),
    }).then(handle),
  del: (url) => fetch(url, { method: 'DELETE', credentials: 'same-origin', headers: HEADERS }).then(handle),
  upload: (url, form, method = 'POST') =>
    fetch(url, { method, credentials: 'same-origin', headers: HEADERS, body: form }).then(handle),
}

/** Sends a question and reads the streamed answer (Server-Sent Events over POST). */
export async function streamChat({ question, conversationId, scope, signal, onEvent }) {
  const res = await fetch('/api/chat', {
    method: 'POST',
    credentials: 'same-origin',
    headers: { ...HEADERS, 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, conversation_id: conversationId ?? null, scope: scope ?? null }),
    signal,
  })
  if (!res.ok) await handle(res)
  await readEvents(res, onEvent)
}

/** Follows again the answer being written in a conversation (after coming back to it). */
export async function followChat({ conversationId, signal, onEvent }) {
  const res = await fetch(`/api/conversations/${conversationId}/stream`, { credentials: 'same-origin', signal })
  if (!res.ok) await handle(res)
  await readEvents(res, onEvent)
}

async function readEvents(res, onEvent) {
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let idx
    while ((idx = buffer.indexOf('\n\n')) !== -1) {
      const raw = buffer.slice(0, idx)
      buffer = buffer.slice(idx + 2)
      let event = 'message'
      let data = ''
      for (const line of raw.split('\n')) {
        if (line.startsWith('event:')) event = line.slice(6).trim()
        else if (line.startsWith('data:')) data += line.slice(5).trim()
      }
      if (data) onEvent(event, JSON.parse(data))
    }
  }
}
