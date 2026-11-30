import { useEffect, useRef, useState } from 'react'
import { ArrowUp, ExternalLink, FileText, Sparkles, Square, ThumbsDown, ThumbsUp } from 'lucide-react'
import { api, streamChat } from '../api'
import Markdown from '../components/Markdown'
import { Button, cx, Spinner, useToast } from '../components/ui'

function location(src) {
  if (src.page) return `p. ${src.page}`
  return src.section || ''
}

function fileUrl(src) {
  const base = `/api/documents/${src.document_id}/file`
  return src.extension === 'pdf' && src.page ? `${base}#page=${src.page}` : base
}

function Sources({ sources, openN, onToggle }) {
  if (!sources?.length) return null
  return (
    <div className="mt-4">
      <h3 className="mb-2 text-xs font-medium text-zinc-500">Sources</h3>
      <ul className="space-y-1.5">
        {sources.map((s) => {
          const open = openN === s.n
          return (
            <li key={s.n} id={`src-${s.chunk_id}`} className={cx('rounded-lg border transition-colors', open ? 'border-brand-100 bg-brand-50/40' : 'border-zinc-200')}>
              <button
                type="button"
                onClick={() => onToggle(open ? null : s.n)}
                aria-expanded={open}
                className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-sm"
              >
                <span className="flex size-5 shrink-0 items-center justify-center rounded bg-brand-50 text-[0.7rem] font-semibold text-brand-700">{s.n}</span>
                <FileText className="size-4 shrink-0 text-zinc-400" aria-hidden />
                <span className="min-w-0 flex-1 truncate font-medium text-zinc-800">{s.document}</span>
                {location(s) && <span className="shrink-0 text-xs text-zinc-500">{location(s)}</span>}
              </button>
              {open && (
                <div className="border-t border-zinc-200/70 px-3 pb-3 pt-2">
                  <p className="max-h-60 overflow-y-auto whitespace-pre-line text-sm leading-relaxed text-zinc-600">{s.text}</p>
                  <a
                    href={fileUrl(s)}
                    target="_blank"
                    rel="noopener"
                    className="mt-2 inline-flex items-center gap-1.5 text-sm font-medium text-brand-600 hover:underline"
                  >
                    Ouvrir le document <ExternalLink className="size-3.5" aria-hidden />
                  </a>
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function Feedback({ message, onRated }) {
  const [asking, setAsking] = useState(false)
  const [comment, setComment] = useState('')
  const toast = useToast()

  const rate = async (useful, text) => {
    try {
      const m = await api.post(`/api/messages/${message.id}/feedback`, { useful, comment: text || null })
      onRated(m)
      setAsking(false)
      if (!useful && text) toast('Merci, votre remarque a été transmise à l’administrateur.')
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  return (
    <div className="mt-3">
      <div className="flex items-center gap-1 text-zinc-400">
        <span className="mr-1 text-xs">Cette réponse vous a aidé ?</span>
        <button
          aria-label="Utile"
          aria-pressed={message.rating === 1}
          onClick={() => rate(true)}
          className={cx('rounded-md p-1.5 hover:bg-zinc-100', message.rating === 1 ? 'text-emerald-600' : 'hover:text-zinc-700')}
        >
          <ThumbsUp className="size-4" />
        </button>
        <button
          aria-label="Pas utile"
          aria-pressed={message.rating === -1}
          onClick={() => {
            setAsking(true)
            rate(false)
          }}
          className={cx('rounded-md p-1.5 hover:bg-zinc-100', message.rating === -1 ? 'text-red-600' : 'hover:text-zinc-700')}
        >
          <ThumbsDown className="size-4" />
        </button>
      </div>
      {asking && (
        <form
          className="mt-2 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            rate(false, comment)
          }}
        >
          <input
            autoFocus
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="Qu’est-ce qui manquait ? (facultatif)"
            aria-label="Commentaire"
            className="min-w-0 flex-1 rounded-lg border border-zinc-300 px-3 py-1.5 text-sm focus:border-brand-500 focus:outline-none"
          />
          <Button variant="secondary" type="submit" className="py-1.5">Envoyer</Button>
        </form>
      )}
    </div>
  )
}

function AssistantMessage({ message, onRated }) {
  const [openN, setOpenN] = useState(null)
  const sources = message.pending ? message.sources : message.citations
  const lookup = message.sources?.length ? message.sources : message.citations

  const cite = (n) => {
    const src = (lookup || []).find((s) => s.n === n)
    if (!src) return
    setOpenN(n)
    setTimeout(() => document.getElementById(`src-${src.chunk_id}`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }), 50)
  }

  return (
    <div className="flex gap-3">
      <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-brand-700 text-white" aria-hidden>
        <Sparkles className="size-3.5" />
      </div>
      <div className="min-w-0 flex-1 text-[0.95rem] leading-relaxed text-zinc-800" aria-busy={message.pending}>
        {message.pending && !message.content ? (
          <p className="flex items-center gap-2 text-sm text-zinc-500">
            <Spinner className="size-4" /> Recherche dans vos documents…
          </p>
        ) : (
          <div className={message.pending ? 'caret' : undefined}>
            <Markdown text={message.content} onCite={cite} />
          </div>
        )}
        {message.error && <p className="mt-2 text-sm text-red-700">{message.error}</p>}
        {!message.pending && <Sources sources={sources} openN={openN} onToggle={setOpenN} />}
        {!message.pending && message.id && <Feedback message={message} onRated={onRated} />}
      </div>
    </div>
  )
}

function Composer({ onSend, onStop, streaming, large }) {
  const [value, setValue] = useState('')
  const ref = useRef(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 200) + 'px'
  }, [value])

  useEffect(() => ref.current?.focus(), [])

  const submit = (e) => {
    e?.preventDefault()
    const q = value.trim()
    if (!q || streaming) return
    onSend(q)
    setValue('')
  }

  return (
    <form onSubmit={submit} className="relative">
      <label htmlFor="question" className="sr-only">Votre question</label>
      <textarea
        id="question"
        ref={ref}
        rows={1}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) submit(e)
        }}
        placeholder="Posez votre question…"
        maxLength={2000}
        className={cx(
          'block w-full resize-none rounded-2xl border border-zinc-300 bg-white pr-14 shadow-sm placeholder:text-zinc-400 focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100',
          large ? 'px-5 py-4 text-base' : 'px-4 py-3 text-[0.95rem]',
        )}
      />
      {streaming ? (
        <button
          type="button"
          onClick={onStop}
          aria-label="Arrêter"
          className="absolute bottom-2.5 right-2.5 flex size-9 items-center justify-center rounded-xl bg-zinc-900 text-white hover:bg-zinc-700"
        >
          <Square className="size-3.5 fill-current" />
        </button>
      ) : (
        <button
          type="submit"
          aria-label="Envoyer"
          disabled={!value.trim()}
          className="absolute bottom-2.5 right-2.5 flex size-9 items-center justify-center rounded-xl bg-brand-700 text-white hover:bg-brand-600 disabled:bg-zinc-200 disabled:text-zinc-400"
        >
          <ArrowUp className="size-4" />
        </button>
      )}
    </form>
  )
}

function Disclaimer({ llm }) {
  return (
    <p className="mt-2 text-center text-xs text-zinc-400">
      {llm
        ? 'Réponses générées par une IA à partir de vos documents. Vérifiez les sources.'
        : 'Mode recherche : DocPME affiche les passages les plus pertinents de vos documents.'}
    </p>
  )
}

export default function ChatPage({ conversationId, user, config, onConversationChange, onCreated }) {
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(Boolean(conversationId))
  const [streaming, setStreaming] = useState(false)
  const convRef = useRef(conversationId)
  const abortRef = useRef(null)
  const scrollRef = useRef(null)
  const stickRef = useRef(true)
  const toast = useToast()

  useEffect(() => {
    if (!conversationId) return
    api
      .get(`/api/conversations/${conversationId}`)
      .then((c) => setMessages(c.messages))
      .catch(() => (window.location.hash = '/'))
      .finally(() => setLoading(false))
  }, [conversationId])

  useEffect(() => () => abortRef.current?.abort(), [])

  useEffect(() => {
    const el = scrollRef.current
    if (el && stickRef.current) el.scrollTop = el.scrollHeight
  }, [messages])

  const updateLast = (fn) => setMessages((ms) => [...ms.slice(0, -1), fn(ms[ms.length - 1])])

  const send = async (question) => {
    stickRef.current = true
    setMessages((ms) => [...ms, { role: 'user', content: question }, { role: 'assistant', content: '', pending: true, sources: [] }])
    setStreaming(true)
    const controller = new AbortController()
    abortRef.current = controller
    try {
      await streamChat({
        question,
        conversationId: convRef.current,
        signal: controller.signal,
        onEvent: (event, data) => {
          if (event === 'meta' && !convRef.current) {
            convRef.current = data.conversation_id
            onCreated(data.conversation_id)
            onConversationChange()
          } else if (event === 'sources') updateLast((m) => ({ ...m, sources: data }))
          else if (event === 'token') updateLast((m) => ({ ...m, content: m.content + data }))
          else if (event === 'error') updateLast((m) => ({ ...m, error: data }))
          else if (event === 'done') updateLast((m) => ({ ...data, sources: m.sources, error: m.error, content: data.content }))
        },
      })
    } catch (e) {
      if (e.name === 'AbortError') {
        updateLast((m) => ({ ...m, pending: false, content: m.content || '_Réponse interrompue._' }))
      } else {
        updateLast((m) => ({ ...m, pending: false, error: e.message }))
        toast(e.message, 'error')
      }
    } finally {
      setStreaming(false)
      abortRef.current = null
    }
  }

  const firstName = (user.name || '').split(' ')[0]

  if (loading) {
    return (
      <div className="flex flex-1 items-center justify-center pt-14 md:pt-0">
        <Spinner />
      </div>
    )
  }

  if (!messages.length) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center px-4 pb-24 pt-20 md:pt-0">
        <div className="w-full max-w-2xl">
          <h1 className="mb-2 text-center text-2xl font-semibold tracking-tight sm:text-3xl">
            {firstName ? `Bonjour ${firstName}, que cherchez-vous ?` : 'Que cherchez-vous ?'}
          </h1>
          <p className="mb-8 text-center text-sm text-zinc-500">
            Les réponses s’appuient uniquement sur les documents de {config.company_name}, avec leurs sources.
          </p>
          <Composer onSend={send} streaming={streaming} large />
          <Disclaimer llm={config.llm_enabled} />
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col pt-14 md:pt-0">
      <div
        ref={scrollRef}
        className="min-h-0 flex-1 overflow-y-auto"
        onScroll={(e) => {
          const el = e.currentTarget
          stickRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80
        }}
      >
        <div className="mx-auto max-w-3xl space-y-8 px-4 py-8">
          {messages.map((m, i) =>
            m.role === 'user' ? (
              <div key={i} className="flex justify-end">
                <p className="max-w-[85%] whitespace-pre-line rounded-2xl bg-zinc-100 px-4 py-2.5 text-[0.95rem]">{m.content}</p>
              </div>
            ) : (
              <AssistantMessage
                key={i}
                message={m}
                onRated={(updated) => setMessages((ms) => ms.map((x) => (x.id === updated.id ? { ...x, ...updated, sources: x.sources } : x)))}
              />
            ),
          )}
        </div>
      </div>
      <div className="border-t border-zinc-100 bg-white px-4 pb-3 pt-3">
        <div className="mx-auto max-w-3xl">
          <Composer onSend={send} onStop={() => abortRef.current?.abort()} streaming={streaming} />
          <Disclaimer llm={config.llm_enabled} />
        </div>
      </div>
    </div>
  )
}
