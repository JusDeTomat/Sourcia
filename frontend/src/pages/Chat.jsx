import { useEffect, useRef, useState } from 'react'
import { ArrowUp, Check, Copy, Download, FileText, Search, Sparkles, Square, ThumbsDown, ThumbsUp } from 'lucide-react'
import { api, followChat, streamChat } from '../api'
import { saveBase64, saveText } from '../native'
import { pending } from '../commands'
import Markdown from '../components/Markdown'
import { usePreview } from '../components/Preview'
import ScopePicker, { EMPTY_SCOPE } from '../components/ScopePicker'
import { Button, cx, Spinner, useToast } from '../components/ui'
import { t } from '../i18n'
import { isCode } from '../code'

function location(src) {
  // For source code, `page` is the first line of the passage, and the section its function or class.
  if (src.page && isCode(src.extension)) return [src.section, t('chat.line_short', { n: src.page })].filter(Boolean).join(' · ')
  if (src.page) return t('chat.page_short', { n: src.page })
  return src.section || ''
}

function Sources({ sources, active, onOpen }) {
  if (!sources?.length) return null
  return (
    <div className="mt-4">
      <h3 className="mb-2 text-xs font-medium text-zinc-500">{t('chat.sources')}</h3>
      <ul className="flex flex-wrap gap-1.5">
        {sources.map((s) => (
          <li key={s.n}>
            <button
              type="button"
              onClick={() => onOpen(s)}
              title={t('chat.see_passage', { name: s.document })}
              className={cx(
                'flex max-w-72 items-center gap-2 rounded-lg border px-2.5 py-1.5 text-left text-sm transition-colors',
                active === s.chunk_id
                  ? 'border-brand-500 bg-brand-50 dark:bg-brand-700/20'
                  : 'border-zinc-200 hover:border-zinc-300 hover:bg-zinc-50 dark:border-zinc-700 dark:hover:bg-zinc-900',
              )}
            >
              <span className="flex size-5 shrink-0 items-center justify-center rounded bg-brand-50 text-[0.7rem] font-semibold text-brand-700 dark:bg-brand-700/40 dark:text-brand-100">{s.n}</span>
              <FileText className="size-3.5 shrink-0 text-zinc-400" aria-hidden />
              <span className="min-w-0 shrink-0 truncate" style={{ maxWidth: location(s) ? '65%' : undefined }}>{s.document}</span>
              {location(s) && <span className="min-w-0 truncate text-xs text-zinc-500">{location(s)}</span>}
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

function asPlainText(message) {
  const sources = (message.citations || []).map((c) => `[${c.n}] ${c.document}${location(c) ? ` — ${location(c)}` : ''}`)
  return message.content.replace(/\*\*/g, '') + (sources.length ? `\n\n${t('chat.sources')}:\n${sources.join('\n')}` : '')
}

function Actions({ message, onRated }) {
  const [asking, setAsking] = useState(false)
  const [comment, setComment] = useState('')
  const [copied, setCopied] = useState(false)
  const toast = useToast()

  const rate = async (useful, text) => {
    try {
      onRated(await api.post(`/api/messages/${message.id}/feedback`, { useful, comment: text || null }))
      // "Not useful" stays open for what was missing; sending the comment (or "useful") closes it.
      if (useful || text !== undefined) setAsking(false)
      if (!useful && text) toast(t('chat.feedback_thanks'))
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  const copy = async () => {
    await navigator.clipboard.writeText(asPlainText(message))
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  const btn = 'rounded-md p-1.5 hover:bg-zinc-100 dark:hover:bg-zinc-800'
  return (
    <div className="mt-3">
      <div className="flex items-center gap-0.5 text-zinc-400">
        <button aria-label={t('chat.copy')} title={t('chat.copy')} onClick={copy} className={cx(btn, 'hover:text-zinc-700 dark:hover:text-zinc-200')}>
          {copied ? <Check className="size-4 text-emerald-600" /> : <Copy className="size-4" />}
        </button>
        <button aria-label={t('chat.useful')} title={t('chat.useful')} aria-pressed={message.rating === 1} onClick={() => rate(true)} className={cx(btn, message.rating === 1 ? 'text-emerald-600' : 'hover:text-zinc-700 dark:hover:text-zinc-200')}>
          <ThumbsUp className="size-4" />
        </button>
        <button
          aria-label={t('chat.not_useful')}
          title={t('chat.not_useful')}
          aria-pressed={message.rating === -1}
          onClick={() => {
            setAsking(true)
            rate(false)
          }}
          className={cx(btn, message.rating === -1 ? 'text-red-600' : 'hover:text-zinc-700 dark:hover:text-zinc-200')}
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
            placeholder={t('chat.what_was_missing')}
            aria-label={t('chat.comment')}
            className="min-w-0 flex-1 rounded-lg border border-zinc-300 bg-transparent px-3 py-1.5 text-sm focus:border-zinc-400 dark:focus:border-zinc-500 focus:outline-none dark:border-zinc-700"
          />
          <Button variant="secondary" type="submit" className="py-1.5">{t('chat.send')}</Button>
        </form>
      )}
    </div>
  )
}

/** What the answer says with source n: its sentences that cite [n] (the whole answer if none does). The
 *  preview then highlights only the matching sentences of the passage. */
function saidWith(answer, n) {
  // Split after the end of a sentence, but not before its citations ("… 5 days. [1]" stays one sentence).
  const sentences = answer.split(/\n+|(?<=[.!?;:])\s+(?!\[\d)/).filter((s) => s.includes(`[${n}]`))
  return (sentences.length ? sentences : [answer]).join(' ').replace(/\[\d+\]|[*_`#>]/g, ' ').slice(0, 2000)
}

function AssistantMessage({ message, onRated, onAsk, onSearchAll }) {
  const preview = usePreview()
  const [active, setActive] = useState(null)
  const sources = message.pending ? message.sources : message.citations
  const lookup = message.sources?.length ? message.sources : message.citations

  const show = (src) => {
    setActive(src.chunk_id)
    preview.open({
      documentId: src.document_id,
      chunkId: src.chunk_id,
      page: src.page,
      name: src.document,
      focus: message.content ? saidWith(message.content, src.n) : '',
      passage: src.text, // to find the passage again if the document was indexed again since
    })
  }
  const cite = (n) => {
    const src = (lookup || []).find((s) => s.n === n)
    if (src) show(src)
  }

  return (
    <div className="flex gap-3">
      <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-brand-700 text-white" aria-hidden>
        <Sparkles className="size-3.5" />
      </div>
      <div className="min-w-0 flex-1 text-[0.95rem] leading-relaxed text-zinc-800 dark:text-zinc-200" aria-busy={message.pending}>
        {message.pending && !message.content ? (
          <p className="flex items-center gap-2 text-sm text-zinc-500">
            <Spinner className="size-4" /> {t('chat.searching')}
          </p>
        ) : (
          <div className={message.pending ? 'caret' : undefined}>
            <Markdown text={message.content} onCite={cite} onAsk={message.pending ? undefined : onAsk} />
          </div>
        )}
        {message.error && <p className="mt-2 text-sm text-red-700">{message.error}</p>}
        {onSearchAll && !message.pending && message.answered === false && (
          <Button variant="secondary" className="mt-3 px-3 py-1.5 text-xs" onClick={onSearchAll}>
            <Search className="size-3.5" /> {t('chat.search_all')}
          </Button>
        )}
        {!message.pending && <Sources sources={sources} active={active} onOpen={show} />}
        {!message.pending && message.id && <Actions message={message} onRated={onRated} />}
      </div>
    </div>
  )
}

function ExportMenu({ conversationId, title }) {
  const [open, setOpen] = useState(false)
  const toast = useToast()

  const exportAs = async (kind) => {
    setOpen(false)
    try {
      // Its name as it is now (it may have been renamed in the sidebar).
      const name = (await api.get(`/api/conversations/${conversationId}`).catch(() => null))?.title || title
      const safe = (name || 'conversation').replace(/[\\/:*?"<>|]/g, '').replace(/\s+/g, ' ').trim().slice(0, 60).trim() || 'conversation'
      const res = await fetch(`/api/conversations/${conversationId}/export.${kind}`)
      if (!res.ok) throw new Error(t('chat.export_failed'))
      if (kind === 'md') await saveText(`${safe}.md`, await res.text())
      else {
        const bytes = new Uint8Array(await res.arrayBuffer())
        let binary = ''
        for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
        await saveBase64(`${safe}.pdf`, btoa(binary))
      }
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  const item = 'block w-full px-3 py-2 text-left text-sm hover:bg-zinc-50 dark:hover:bg-zinc-800'
  return (
    <div className="relative">
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs text-zinc-500 hover:bg-zinc-100 hover:text-zinc-800 dark:hover:bg-zinc-800 dark:hover:text-zinc-200"
      >
        <Download className="size-3.5" /> {t('chat.export')}
      </button>
      {open && (
        <div className="absolute right-0 z-20 mt-1 w-44 overflow-hidden rounded-lg border border-zinc-200 bg-white py-1 shadow-lg dark:border-zinc-700 dark:bg-zinc-900" onMouseLeave={() => setOpen(false)}>
          <button className={item} onClick={() => exportAs('pdf')}>{t('chat.export_pdf')}</button>
          <button className={item} onClick={() => exportAs('md')}>{t('chat.export_md')}</button>
        </div>
      )}
    </div>
  )
}

function Composer({ onSend, onStop, streaming, large, scope, onScope }) {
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
    <form
      onSubmit={submit}
      onClick={(e) => e.target === e.currentTarget && ref.current?.focus()}
      className="rounded-2xl border border-zinc-300 bg-white shadow-sm focus-within:border-zinc-400 focus-within:shadow-md dark:border-zinc-700 dark:bg-zinc-900 dark:focus-within:border-zinc-500"
    >
      <label htmlFor="question" className="sr-only">{t('chat.your_question')}</label>
      <textarea
        id="question"
        ref={ref}
        rows={1}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) submit(e)
        }}
        placeholder={t('chat.placeholder')}
        maxLength={2000}
        className={cx(
          'block w-full resize-none bg-transparent placeholder:text-zinc-400 focus:outline-none',
          large ? 'px-5 pb-2 pt-4 text-base' : 'px-4 pb-1 pt-3 text-[0.95rem]',
        )}
      />
      <div className="flex items-center justify-between gap-2 px-2.5 pb-2.5">
        <ScopePicker scope={scope} onChange={onScope} />
        {streaming ? (
          <button type="button" onClick={onStop} aria-label={t('chat.stop')} className="flex size-8 items-center justify-center rounded-lg bg-zinc-900 text-white hover:bg-zinc-700 dark:bg-zinc-100 dark:text-zinc-900">
            <Square className="size-3 fill-current" />
          </button>
        ) : (
          <button
            type="submit"
            aria-label={t('chat.send')}
            disabled={!value.trim()}
            className="flex size-8 items-center justify-center rounded-lg bg-brand-700 text-white hover:bg-brand-600 disabled:bg-zinc-200 disabled:text-zinc-400 dark:disabled:bg-zinc-800"
          >
            <ArrowUp className="size-4" />
          </button>
        )}
      </div>
    </form>
  )
}

function Disclaimer({ llm }) {
  return (
    <p className="mt-2 text-center text-xs text-zinc-400">
      {llm
        ? t('chat.disclaimer_ai')
        : t('chat.disclaimer_search')}
    </p>
  )
}

export default function ChatPage({ conversationId, config, onConversationChange, onCreated }) {
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(Boolean(conversationId))
  const [streaming, setStreaming] = useState(false)
  const [scope, setScope] = useState(EMPTY_SCOPE)
  const convRef = useRef(conversationId)
  const abortRef = useRef(null)
  const scrollRef = useRef(null)
  const stickRef = useRef(true)
  const toast = useToast()

  useEffect(() => {
    if (!conversationId) return
    api
      .get(`/api/conversations/${conversationId}`)
      .then((c) => {
        setMessages(c.messages)
        const last = [...c.messages].reverse().find((m) => m.role === 'user')
        if (last?.scope) setScope({ ...EMPTY_SCOPE, ...last.scope })
        // An answer is still being written (asked before leaving the page): follow it again.
        if (c.generating) {
          setMessages([...c.messages, { role: 'assistant', content: '', pending: true, sources: [] }])
          receive((signal, onEvent) => followChat({ conversationId, signal, onEvent }))
        }
      })
      .catch(() => (window.location.hash = '/'))
      .finally(() => setLoading(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId])

  // Leaving the page stops reading the answer, not writing it: the server finishes and saves it.
  useEffect(() => () => abortRef.current?.abort(), [])

  // Question typed in the command palette.
  useEffect(() => {
    if (!pending.question || conversationId) return
    const q = pending.question
    pending.question = null
    send(q)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const el = scrollRef.current
    if (el && stickRef.current) el.scrollTop = el.scrollHeight
  }, [messages])

  const updateLast = (fn) => setMessages((ms) => [...ms.slice(0, -1), fn(ms[ms.length - 1])])

  const send = (question, asked = scope) => {
    stickRef.current = true
    setMessages((ms) => [...ms, { role: 'user', content: question, scope: asked }, { role: 'assistant', content: '', pending: true, sources: [] }])
    receive((signal, onEvent) => streamChat({ question, conversationId: convRef.current, scope: asked, signal, onEvent }))
  }
  // Not found in the chosen documents: the same question in all of them.
  const searchAll = (question) => {
    setScope(EMPTY_SCOPE)
    send(question, EMPTY_SCOPE)
  }
  const limited = (m) => Boolean(m?.scope && (m.scope.folder_ids?.length || m.scope.document_ids?.length))

  /** Reads an answer as it is written (a new question, or an answer followed again). */
  const receive = async (open) => {
    setStreaming(true)
    const controller = new AbortController()
    abortRef.current = controller
    try {
      await open(controller.signal, (event, data) => {
          if (event === 'meta' && !convRef.current) {
            convRef.current = data.conversation_id
            onCreated(data.conversation_id)
            onConversationChange()
          } else if (event === 'sources') updateLast((m) => ({ ...m, sources: data }))
          else if (event === 'token') updateLast((m) => ({ ...m, content: m.content + data }))
          else if (event === 'error') updateLast((m) => ({ ...m, error: data }))
          else if (event === 'done') {
            updateLast((m) => ({ ...data, sources: m.sources, error: m.error, content: data.content }))
            onConversationChange()
          }
      })
    } catch (e) {
      if (e.name === 'AbortError') {
        // The page was left: the answer goes on on the server.
      } else {
        updateLast((m) => ({ ...m, pending: false, error: e.message }))
        toast(e.message, 'error')
      }
    } finally {
      setStreaming(false)
      abortRef.current = null
    }
  }

  // Stop: the server ends the answer where it is and saves it (the "done" event follows).
  const stop = () => convRef.current && api.post(`/api/conversations/${convRef.current}/stop`).catch(() => {})

  if (loading) {
    return (
      <div className="flex flex-1 items-center justify-center ">
        <Spinner />
      </div>
    )
  }

  if (!messages.length) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center px-4 pb-24">
        <div className="w-full max-w-2xl">
          <h1 className="mb-2 text-center text-2xl font-semibold tracking-tight sm:text-3xl">
            {t('chat.heading')}
          </h1>
          <p className="mb-8 text-center text-sm text-zinc-500">
            {t('chat.subheading', { company: config.company_name || t('chat.your_company') })}
          </p>
          <Composer onSend={send} streaming={streaming} large scope={scope} onScope={setScope} />
          <Disclaimer llm={config.llm_enabled} />
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col ">
      <div
        ref={scrollRef}
        className="min-h-0 flex-1 overflow-y-auto"
        onScroll={(e) => {
          const el = e.currentTarget
          stickRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80
        }}
      >
        {convRef.current && !streaming && (
          <div className="sticky top-0 z-10 flex justify-end bg-gradient-to-b from-white via-white/90 to-transparent px-4 pb-3 pt-2 dark:from-zinc-950 dark:via-zinc-950/90">
            <ExportMenu conversationId={convRef.current} title={messages[0]?.content} />
          </div>
        )}
        <div className="mx-auto max-w-3xl space-y-8 px-4 pb-8 pt-2">
          {messages.map((m, i) =>
            m.role === 'user' ? (
              <div key={i} className="flex justify-end">
                <p className="max-w-[85%] whitespace-pre-line rounded-2xl bg-zinc-100 px-4 py-2.5 text-[0.95rem] dark:bg-zinc-800">{m.content}</p>
              </div>
            ) : (
              <AssistantMessage
                key={i}
                message={m}
                onAsk={(q) => !streaming && send(q)}
                onSearchAll={limited(messages[i - 1]) && !streaming ? () => searchAll(messages[i - 1].content) : undefined}
                onRated={(updated) => setMessages((ms) => ms.map((x) => (x.id === updated.id ? { ...x, ...updated, sources: x.sources } : x)))}
              />
            ),
          )}
        </div>
      </div>
      <div className="border-t border-zinc-100 bg-white px-4 pb-3 pt-3 dark:border-zinc-800 dark:bg-zinc-950">
        <div className="mx-auto max-w-3xl">
          <Composer onSend={send} onStop={stop} streaming={streaming} scope={scope} onScope={setScope} />
          <Disclaimer llm={config.llm_enabled} />
        </div>
      </div>
    </div>
  )
}
