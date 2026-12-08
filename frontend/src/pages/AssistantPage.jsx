import {
  AlertCircle,
  LoaderCircle,
  MessageSquarePlus,
  SendHorizontal,
  Trash2,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'

const SUGGESTED_QUESTIONS = [
  'Where did I spend the most money this month?',
  'Compare my expenses with last month.',
  'How much did I spend on food?',
  'What are my biggest unnecessary expenses?',
  'How much can I save next month?',
  'Am I likely to exceed my monthly budget?',
]

function formatCurrency(value) {
  if (value === null || value === undefined) return 'Not set'
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  }).format(Number(value))
}

function getErrorMessage(error) {
  const data = error.response?.data
  if (typeof data?.detail === 'string') return data.detail
  if (!error.response) return 'Cannot reach the server. Check your connection and try again.'
  return 'The assistant could not answer right now. Please try again.'
}

export default function AssistantPage() {
  const [status, setStatus] = useState(null)
  const [sessions, setSessions] = useState([])
  const [activeSessionId, setActiveSessionId] = useState(null)
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState('')
  const [loading, setLoading] = useState(true)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const threadEndRef = useRef(null)

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    Promise.all([
      api.get('ai/status/', { signal: controller.signal }),
      api.get('ai/sessions/', { signal: controller.signal }),
    ])
      .then(([statusRes, sessionsRes]) => {
        if (!active) return
        setStatus(statusRes.data)
        setSessions(sessionsRes.data.results || sessionsRes.data || [])
        setError('')
      })
      .catch((requestError) => {
        if (active && requestError.code !== 'ERR_CANCELED') {
          setError(getErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [])

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages.length, sending])

  async function selectSession(sessionId) {
    setError('')
    setActiveSessionId(sessionId)
    try {
      const res = await api.get(`ai/sessions/${sessionId}/`)
      setMessages(res.data.messages || [])
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  function startNewSession() {
    setActiveSessionId(null)
    setMessages([])
    setError('')
  }

  async function deleteSession(event, sessionId) {
    event.stopPropagation()
    setError('')
    try {
      await api.delete(`ai/sessions/${sessionId}/`)
      setSessions((prev) => prev.filter((item) => item.id !== sessionId))
      if (activeSessionId === sessionId) {
        setActiveSessionId(null)
        setMessages([])
      }
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function sendQuestion(questionText) {
    const text = questionText.trim()
    if (!text || sending) return
    setError('')
    setSending(true)
    try {
      const payload = { message: text }
      if (activeSessionId) payload.session_id = activeSessionId
      const res = await api.post('ai/chat/', payload)
      setActiveSessionId(res.data.session_id)
      setMessages((prev) => [
        ...prev,
        res.data.user_message,
        res.data.assistant_message,
      ])
      setDraft('')
      if (res.data.context_snapshot) {
        setStatus((prev) => (prev ? { ...prev, context_snapshot: res.data.context_snapshot } : prev))
      }
      setSessions((prev) => {
        const exists = prev.some((s) => s.id === res.data.session_id)
        const updated = {
          id: res.data.session_id,
          title: res.data.title,
        }
        return exists
          ? [updated, ...prev.filter((s) => s.id !== res.data.session_id)]
          : [updated, ...prev]
      })
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSending(false)
    }
  }

  function handleSubmit(event) {
    event.preventDefault()
    sendQuestion(draft)
  }

  const snapshot = status?.context_snapshot

  return (
    <div className="atelier-page">
      <header className="folio-header">
        <div>
          <span className="mono-tag">07 / AI Financial Analyst</span>
          <h1>
            Financial <em>assistant.</em>
          </h1>
          <p className="folio-subtitle">
            Ask questions grounded strictly in your Python-calculated ledger, budgets, and ML forecasts.
          </p>
        </div>
        <button className="button button--pill button--outline" onClick={startNewSession} type="button">
          <MessageSquarePlus aria-hidden="true" size={16} strokeWidth={1.75} />
          <span>New chat</span>
        </button>
      </header>

      {loading && !status ? (
        <div className="journal-loading" role="status">
          <LoaderCircle aria-hidden="true" className="spin" size={18} strokeWidth={1.75} />
          <span>Preparing financial context…</span>
        </div>
      ) : (
        <div className="assistant-stage">
          {/* Left: Verified Snapshot + Conversation History */}
          <aside className="assistant-sidebar">
            {snapshot && (
              <div className="snapshot-box">
                <span className="mono-tag">Grounded Context · {snapshot.period.label}</span>
                <dl className="snapshot-list">
                  <div>
                    <dt>Month spent</dt>
                    <dd>{formatCurrency(snapshot.monthly_expenses)}</dd>
                  </div>
                  <div>
                    <dt>Budget left</dt>
                    <dd>{formatCurrency(snapshot.remaining_budget)}</dd>
                  </div>
                  <div>
                    <dt>Est. EOM</dt>
                    <dd>{formatCurrency(snapshot.estimated_eom)}</dd>
                  </div>
                  <div>
                    <dt>Next month ML</dt>
                    <dd>{formatCurrency(snapshot.next_month_forecast)}</dd>
                  </div>
                </dl>
              </div>
            )}

            <div className="sessions-block">
              <span className="mono-tag">History</span>
              {sessions.length === 0 ? (
                <p className="sessions-empty">Your saved conversations will appear here.</p>
              ) : (
                <ul className="sessions-list">
                  {sessions.map((session) => (
                    <li key={session.id}>
                      <button
                        className={`session-item${activeSessionId === session.id ? ' is-active' : ''}`}
                        onClick={() => selectSession(session.id)}
                        type="button"
                      >
                        <span>{session.title}</span>
                      </button>
                      <button
                        aria-label={`Delete ${session.title}`}
                        className="icon-button icon-button--danger"
                        onClick={(event) => deleteSession(event, session.id)}
                        type="button"
                      >
                        <Trash2 size={13} strokeWidth={1.75} />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </aside>

          {/* Right: Chat Thread + Prompt Pills + Composer */}
          <section className="assistant-workspace">
            {status && !status.configured && (
              <div className="form-error" role="status">
                <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
                <span>
                  LLM API credentials are not configured yet. Set <code>AI_API_KEY</code> (or{' '}
                  <code>GROQ_API_KEY</code> / <code>OPENAI_API_KEY</code>) in your backend environment to enable responses.
                </span>
              </div>
            )}

            {error && (
              <div className="form-error" role="alert">
                <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
                <span>{error}</span>
              </div>
            )}

            <div className="assistant-thread">
              {messages.length === 0 ? (
                <div className="assistant-welcome">
                  <span className="mono-tag">Prompt Suggestions</span>
                  <h2>Ask anything about your finances</h2>
                  <p>Every figure is calculated in Python from your actual database records before the AI responds.</p>
                  <div className="prompt-pills">
                    {SUGGESTED_QUESTIONS.map((question) => (
                      <button
                        className="prompt-pill"
                        disabled={sending}
                        key={question}
                        onClick={() => sendQuestion(question)}
                        type="button"
                      >
                        {question}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="chat-messages">
                  {messages.map((msg) => (
                    <article className={`chat-bubble chat-bubble--${msg.role}`} key={msg.id}>
                      <div className="chat-bubble-meta">
                        <span>{msg.role === 'user' ? 'You' : 'PennyPilot Analyst'}</span>
                        {msg.metadata?.model && <small>{msg.metadata.model}</small>}
                      </div>
                      <p>{msg.content}</p>
                    </article>
                  ))}
                  {sending && (
                    <div className="chat-thinking" role="status">
                      <LoaderCircle aria-hidden="true" className="spin" size={15} strokeWidth={1.75} />
                      <span>Analyzing your financial records…</span>
                    </div>
                  )}
                  <div ref={threadEndRef} />
                </div>
              )}
            </div>

            <form className="assistant-composer" onSubmit={handleSubmit}>
              <div className="pill-input pill-input--composer">
                <input
                  aria-label="Ask the financial assistant"
                  disabled={sending}
                  maxLength={1200}
                  onChange={(event) => setDraft(event.target.value)}
                  placeholder="Ask about spending, budgets, category totals, or next month's forecast…"
                  value={draft}
                />
                <button
                  aria-label="Send question"
                  className="composer-send"
                  disabled={sending || !draft.trim()}
                  type="submit"
                >
                  {sending ? (
                    <LoaderCircle aria-hidden="true" className="spin" size={16} strokeWidth={1.85} />
                  ) : (
                    <SendHorizontal aria-hidden="true" size={16} strokeWidth={1.85} />
                  )}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  )
}
