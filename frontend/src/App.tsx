import { useEffect, useState, type FormEvent } from 'react'
import './App.css'

type QueryResult = {
  status?: string
  row_count?: number
  truncated?: boolean
  columns?: string[]
  rows?: Record<string, unknown>[]
  executed_as?: string
  referenced_tables?: string[]
}

type AgentResponse = {
  status: string
  question: string
  intent?: string
  answer?: string
  message?: string
  sql?: string
  explanation?: string
  result?: QueryResult
}

type DatabaseHealth = {
  status: string
  database: string
  service: string
  connected_user: string
}

type ChatMessage = {
  id: string
  role: 'user' | 'assistant'
  question?: string
  response?: AgentResponse
  error?: string
}

type HistoryItem = {
  id: string
  question: string
  createdAt: number
}

const HISTORY_STORAGE_KEY = 'oracle-data-agent-query-history'
const MAX_HISTORY_ITEMS = 25

const suggestions = [
  'How many employees are in IT?',
  'Show employee count for each department',
  'Show the top 5 departments by employee count',
  'Show departments with zero employees',
  'Show employees hired after 2005-01-01',
]

function loadQueryHistory(): HistoryItem[] {
  try {
    const saved = localStorage.getItem(HISTORY_STORAGE_KEY)
    if (!saved) return []

    const parsed: unknown = JSON.parse(saved)
    if (!Array.isArray(parsed)) return []

    return parsed
      .filter(
        (item): item is HistoryItem =>
          item !== null &&
          typeof item === 'object' &&
          typeof item.id === 'string' &&
          typeof item.question === 'string' &&
          typeof item.createdAt === 'number',
      )
      .slice(0, MAX_HISTORY_ITEMS)
  } catch {
    return []
  }
}

function formatHistoryDate(timestamp: number): string {
  return new Date(timestamp).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}

function csvCell(value: unknown): string {
  let text = value == null ? '' : String(value)

  // Reduce spreadsheet formula-injection risk when CSVs are opened in Excel.
  if (/^[\t\r ]*[=+\-@]/.test(text)) {
    text = `'${text}`
  }

  return `"${text.replace(/"/g, '""')}"`
}

function exportResultAsCsv(result: QueryResult): void {
  const rows = result.rows ?? []
  const columns = result.columns ?? (rows.length > 0 ? Object.keys(rows[0]) : [])

  if (columns.length === 0) {
    alert('There are no columns available to export.')
    return
  }

  const csvLines = [
    columns.map(csvCell).join(','),
    ...rows.map((row) => columns.map((column) => csvCell(row[column])).join(',')),
  ]

  // UTF-8 BOM helps spreadsheet applications recognize Unicode text.
  const csv = `\uFEFF${csvLines.join('\r\n')}`
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  const timestamp = new Date().toISOString().replace(/[:.]/g, '-')

  link.href = url
  link.download = `oracle-data-agent-results-${timestamp}.csv`
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function App() {
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [loading, setLoading] = useState(false)

  const [databaseHealth, setDatabaseHealth] =
    useState<DatabaseHealth | null>(null)
  const [healthLoading, setHealthLoading] = useState(true)
  const [healthError, setHealthError] = useState('')

  const [copiedSql, setCopiedSql] = useState<string | null>(null)
  const [queryHistory, setQueryHistory] = useState<HistoryItem[]>(loadQueryHistory)

  const isDatabaseConnected =
    databaseHealth?.status === 'healthy' &&
    databaseHealth?.database === 'connected'

  // Persist only question text and timestamps, never returned employee rows.
  useEffect(() => {
    try {
      localStorage.setItem(
        HISTORY_STORAGE_KEY,
        JSON.stringify(queryHistory.slice(0, MAX_HISTORY_ITEMS)),
      )
    } catch {
      // The app remains usable when browser storage is unavailable.
    }
  }, [queryHistory])

  // Check Oracle database health immediately and every 30 seconds.
  useEffect(() => {
    let active = true

    async function checkDatabaseHealth() {
      try {
        const response = await fetch('/api/health/db')

        if (!response.ok) {
          throw new Error(`Health check failed: HTTP ${response.status}`)
        }

        const data: DatabaseHealth = await response.json()

        if (active) {
          setDatabaseHealth(data)
          setHealthError('')
        }
      } catch (error) {
        if (active) {
          setDatabaseHealth(null)
          setHealthError(
            error instanceof Error ? error.message : 'Connection failed',
          )
        }
      } finally {
        if (active) setHealthLoading(false)
      }
    }

    void checkDatabaseHealth()
    const intervalId = window.setInterval(checkDatabaseHealth, 30000)

    return () => {
      active = false
      window.clearInterval(intervalId)
    }
  }, [])

  async function handleCopySql(sql: string) {
    try {
      await navigator.clipboard.writeText(sql)
      setCopiedSql(sql)
      window.setTimeout(() => {
        setCopiedSql((current) => (current === sql ? null : current))
      }, 2000)
    } catch {
      alert('Unable to copy SQL. Please copy it manually.')
    }
  }

  function handleNewChat() {
    if (loading) return
    setMessages([])
    setQuestion('')
    setCopiedSql(null)
  }

  function handleReuseHistory(item: HistoryItem) {
    if (loading) return
    setQuestion(item.question)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const submittedQuestion = question.trim()

    if (!submittedQuestion || loading) return

    const now = Date.now()
    const userMessage: ChatMessage = {
      id: `${now}-user`,
      role: 'user',
      question: submittedQuestion,
    }

    setMessages((previous) => [...previous, userMessage])
    setQueryHistory((previous) => {
      const withoutDuplicate = previous.filter(
        (item) => item.question.toLowerCase() !== submittedQuestion.toLowerCase(),
      )

      return [
        { id: `${now}-history`, question: submittedQuestion, createdAt: now },
        ...withoutDuplicate,
      ].slice(0, MAX_HISTORY_ITEMS)
    })

    setQuestion('')
    setLoading(true)

    try {
      const response = await fetch('/api/agent/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: submittedQuestion }),
      })

      const data: AgentResponse = await response.json()

      if (!response.ok) {
        throw new Error(
          data.message || `Request failed with HTTP ${response.status}`,
        )
      }

      const assistantMessage: ChatMessage = {
        id: `${Date.now()}-assistant`,
        role: 'assistant',
        response: data,
      }
      setMessages((previous) => [...previous, assistantMessage])
    } catch (error) {
      const errorMessage: ChatMessage = {
        id: `${Date.now()}-error`,
        role: 'assistant',
        error:
          error instanceof Error
            ? error.message
            : 'Unable to connect to the Data Agent.',
      }
      setMessages((previous) => [...previous, errorMessage])
    } finally {
      setLoading(false)
    }
  }

  function renderResponse(response: AgentResponse) {
    const result = response.result
    const rows = result?.rows ?? []
    const columns =
      result?.columns ?? (rows.length > 0 ? Object.keys(rows[0]) : [])

    return (
      <div className="response-content">
        <div
          className={`answer-card ${
            response.status === 'not_found' ? 'warning-answer' : ''
          }`}
        >
          <div className="answer-label">
            <span className="answer-dot" />
            BUSINESS ANSWER
          </div>
          <p>{response.answer || response.message || 'No answer returned.'}</p>
        </div>

        {result && result.status === 'success' && (
          <section className="result-section">
            <div className="section-heading">
              <div>
                <span className="eyebrow">QUERY RESULT</span>
                <h3>Data returned</h3>
              </div>
              <div className="result-actions">
                <span className="row-count">
                  {result.row_count ?? rows.length}{' '}
                  {(result.row_count ?? rows.length) === 1 ? 'row' : 'rows'}
                </span>
                <button
                  type="button"
                  className="export-csv-button"
                  onClick={() => exportResultAsCsv(result)}
                >
                  Export CSV ↓
                </button>
              </div>
            </div>

            {rows.length > 0 ? (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      {columns.map((column) => (
                        <th key={column}>{column.replaceAll('_', ' ')}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row, rowIndex) => (
                      <tr key={rowIndex}>
                        {columns.map((column) => (
                          <td key={column}>
                            {row[column] == null ? '—' : String(row[column])}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="empty-result">The query returned no rows.</p>
            )}

            {result.truncated && (
              <p className="table-note">
                Results are truncated by the configured row limit. CSV export
                contains only the rows returned by the API.
              </p>
            )}
          </section>
        )}

        {response.sql && (
          <details className="sql-panel">
            <summary>
              <span>View generated SQL</span>
              <span className="sql-tag">ORACLE SQL</span>
            </summary>
            <div className="sql-toolbar">
              <span>READ-ONLY QUERY</span>
              <button
                type="button"
                className="copy-sql-button"
                onClick={() => void handleCopySql(response.sql ?? '')}
              >
                {copiedSql === response.sql ? 'Copied ✓' : 'Copy SQL'}
              </button>
            </div>
            <pre>
              <code>{response.sql}</code>
            </pre>
          </details>
        )}

        {response.explanation && (
          <p className="explanation">
            <strong>Explanation:</strong> {response.explanation}
          </p>
        )}

        {result?.executed_as && (
          <div className="execution-info">
            <span>Executed as: {result.executed_as}</span>
            {result.referenced_tables?.length ? (
              <span>Views: {result.referenced_tables.join(', ')}</span>
            ) : null}
          </div>
        )}

        {response.status === 'unsupported' && (
          <p className="table-note">
            Try one of the suggested questions or rephrase your request.
          </p>
        )}
      </div>
    )
  }

  const isNewConversation = messages.length === 0

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-icon">AI</div>
          <div>
            <div className="brand-name">Oracle Data Agent</div>
            <div className="brand-subtitle">Enterprise Data Assistant</div>
          </div>
        </div>

        <div
          className={`header-status ${
            isDatabaseConnected
              ? 'is-connected'
              : healthLoading
                ? 'is-checking'
                : 'is-disconnected'
          }`}
          title={
            databaseHealth
              ? `Service: ${databaseHealth.service} | User: ${databaseHealth.connected_user}`
              : healthError
          }
        >
          <span className="status-dot" />
          <span className="health-copy">
            <strong>
              {healthLoading && !databaseHealth
                ? 'CHECKING ORACLE'
                : isDatabaseConnected
                  ? 'ORACLE CONNECTED'
                  : 'ORACLE DISCONNECTED'}
            </strong>
            {isDatabaseConnected && (
              <small>
                {databaseHealth.service} · {databaseHealth.connected_user}
              </small>
            )}
          </span>
        </div>
      </header>

      <div className="workspace">
        <aside className="history-sidebar">
          <div className="history-sidebar-heading">
            <div>
              <span className="eyebrow">WORKSPACE</span>
              <h2>Query history</h2>
            </div>
            <span className="history-count">{queryHistory.length}</span>
          </div>

          <button
            type="button"
            className="new-chat-button"
            onClick={handleNewChat}
            disabled={loading}
          >
            <span className="new-chat-plus">＋</span>
            New Chat
          </button>

          <div className="history-list">
            {queryHistory.length === 0 ? (
              <p className="history-empty">Your recent questions will appear here.</p>
            ) : (
              queryHistory.map((item) => (
                <button
                  type="button"
                  className="history-item"
                  key={item.id}
                  onClick={() => handleReuseHistory(item)}
                  disabled={loading}
                  title="Load this question into the message box"
                >
                  <span className="history-question">{item.question}</span>
                  <span className="history-date">
                    {formatHistoryDate(item.createdAt)}
                  </span>
                </button>
              ))
            )}
          </div>

          <p className="history-privacy-note">
            Recent question text is saved in this browser. Query results are not
            stored in history.
          </p>
        </aside>

        <main className="main-container">
          <section className="intro">
            <div className="intro-tag">ORACLE 21c XE · FASTAPI · REACT</div>
            <h1>Ask your data.</h1>
            <p>
              Explore employee information using natural language. The Data
              Agent translates your questions into approved Oracle SQL queries.
            </p>
          </section>

          {isNewConversation ? (
            <section className="welcome-panel">
              <div className="welcome-icon">✦</div>
              <h2>What would you like to know?</h2>
              <p>Try one of these business questions to get started.</p>
              <div className="suggestion-grid">
                {suggestions.map((suggestion) => (
                  <button
                    className="suggestion"
                    key={suggestion}
                    onClick={() => setQuestion(suggestion)}
                    type="button"
                  >
                    <span>{suggestion}</span>
                    <span className="suggestion-arrow">↗</span>
                  </button>
                ))}
              </div>
            </section>
          ) : (
            <section className="conversation">
              {messages.map((message) => (
                <article className="message" key={message.id}>
                  {message.role === 'user' ? (
                    <div className="user-message">
                      <span className="avatar user-avatar">You</span>
                      <div className="user-bubble">{message.question}</div>
                    </div>
                  ) : (
                    <div className="assistant-message">
                      <span className="avatar agent-avatar">AI</span>
                      <div className="assistant-body">
                        <div className="assistant-heading">Oracle Data Agent</div>
                        {message.error ? (
                          <div className="error-card">
                            <strong>Unable to complete the request</strong>
                            <p>{message.error}</p>
                            <small>
                              Check that the FastAPI backend is running on port
                              8000.
                            </small>
                          </div>
                        ) : (
                          message.response && renderResponse(message.response)
                        )}
                      </div>
                    </div>
                  )}
                </article>
              ))}

              {loading && (
                <div className="loading-message">
                  <span className="avatar agent-avatar">AI</span>
                  <span className="loading-dots">
                    <i />
                    <i />
                    <i />
                  </span>
                  <span>Analyzing your question...</span>
                </div>
              )}
            </section>
          )}

          <section className="composer-section">
            <form className="composer" onSubmit={handleSubmit}>
              <input
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                placeholder="Ask a question about your Oracle data..."
                aria-label="Ask the Oracle Data Agent"
                disabled={loading}
              />
              <button
                className="send-button"
                type="submit"
                disabled={!question.trim() || loading}
              >
                {loading ? 'Working...' : 'Ask Agent ↑'}
              </button>
            </form>
            <p className="composer-note">
              Answers are generated using approved database views and read-only
              SQL execution.
            </p>
          </section>
        </main>
      </div>

      <footer className="footer">
        <span>Oracle AI Data Agent</span>
        <span>Local development · React + FastAPI</span>
      </footer>
    </div>
  )
}

export default App
