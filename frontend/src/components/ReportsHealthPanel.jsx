import {
  AlertCircle,
  CalendarClock,
  Download,
  FileSpreadsheet,
  FileText,
  HeartPulse,
  LoaderCircle,
  Sparkles,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { triggerBlobDownload } from '../utils/download'

function formatCurrency(value) {
  if (value === null || value === undefined) return 'Not set'
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  }).format(Number(value || 0))
}

function getErrorMessage(error) {
  const data = error.response?.data
  if (typeof data?.detail === 'string') return data.detail
  if (!error.response) return 'Cannot reach the server. Check your connection and try again.'
  return 'Could not load health score and reports. Please try again.'
}

export default function ReportsHealthPanel({ period }) {
  const [reportData, setReportData] = useState(null)
  const [recurringData, setRecurringData] = useState(null)
  const [aiSummary, setAiSummary] = useState('')
  const [summarizing, setSummarizing] = useState(false)
  const [exporting, setExporting] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    const [year, month] = period.split('-').map(Number)

    Promise.all([
      api.get('reports/monthly/', { params: { year, month }, signal: controller.signal }),
      api.get('reports/recurring/', { signal: controller.signal }),
    ])
      .then(([repRes, recRes]) => {
        if (!active) return
        setReportData(repRes.data)
        setRecurringData(recRes.data)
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
  }, [period])

  async function handleExport(kind) {
    const [year, month] = period.split('-').map(Number)
    setExporting(kind)
    setError('')
    try {
      const endpoint = kind === 'pdf' ? 'reports/export/pdf/' : 'reports/export/csv/'
      const response = await api.get(endpoint, {
        params: { year, month },
        responseType: 'blob',
      })
      const ext = kind === 'pdf' ? 'pdf' : 'csv'
      const prefix = kind === 'pdf' ? 'monevia-report' : 'monevia-expenses'
      triggerBlobDownload(response.data, `${prefix}-${period}.${ext}`)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setExporting('')
    }
  }

  async function handleAISummary() {
    const [year, month] = period.split('-').map(Number)
    setSummarizing(true)
    setError('')
    try {
      const response = await api.post('reports/monthly/ai-summary/', { year, month })
      setAiSummary(response.data.ai_summary || '')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSummarizing(false)
    }
  }

  if (loading && !reportData) {
    return (
      <div className="journal-loading" role="status">
        <LoaderCircle aria-hidden="true" className="spin" size={18} strokeWidth={1.75} />
        <span>Computing financial health score & monthly report…</span>
      </div>
    )
  }

  const health = reportData?.health_score
  const recurringItems = recurringData?.items || []

  return (
    <div className="intel-shell">
      {error && (
        <div className="form-error journal-alert" role="alert">
          <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
          <span>{error}</span>
        </div>
      )}

      {health && (
        <section aria-label="Financial Health Score" className="statement-band">
          <div className="statement-primary">
            <span className="statement-kicker">
              <HeartPulse aria-hidden="true" size={13} strokeWidth={1.75} /> Financial Health Score · {reportData.period.label}
            </span>
            <div className="health-headline">
              <strong className="statement-figure">{health.score}</strong>
              <span className="health-denom">/ 100</span>
              <span className={`health-grade health-grade--${health.grade.charAt(0).toLowerCase()}`}>
                Grade {health.grade} · {health.status}
              </span>
            </div>
            <p className="health-focus-copy">
              Focus area: <strong>{health.focus_area}</strong> — {health.focus_tip}
            </p>

            <div className="intel-primary-actions">
              <button
                className="button button--pill button--compact"
                disabled={Boolean(exporting)}
                onClick={() => handleExport('pdf')}
                type="button"
              >
                {exporting === 'pdf' ? (
                  <LoaderCircle aria-hidden="true" className="spin" size={14} />
                ) : (
                  <FileText aria-hidden="true" size={14} />
                )}
                <span>Download PDF Report</span>
              </button>
              <button
                className="button button--outline button--pill button--compact"
                disabled={Boolean(exporting)}
                onClick={() => handleExport('csv')}
                type="button"
              >
                {exporting === 'csv' ? (
                  <LoaderCircle aria-hidden="true" className="spin" size={14} />
                ) : (
                  <FileSpreadsheet aria-hidden="true" size={14} />
                )}
                <span>Export CSV</span>
              </button>
              <button
                className="button button--outline button--pill button--compact"
                disabled={summarizing}
                onClick={handleAISummary}
                type="button"
              >
                {summarizing ? (
                  <LoaderCircle aria-hidden="true" className="spin" size={14} />
                ) : (
                  <Sparkles aria-hidden="true" size={14} />
                )}
                <span>{summarizing ? 'Drafting…' : 'AI Executive Summary'}</span>
              </button>
            </div>
          </div>

          <div className="statement-ruler">
            {health.pillars.map((pillar) => (
              <div className="ruler-item" key={pillar.key}>
                <div className="ruler-head">
                  <span>{pillar.label}</span>
                  <strong>{pillar.score} / {pillar.max_score}</strong>
                </div>
                <div className="ruler-meter">
                  <div aria-hidden="true" className="ruler-track">
                    <span
                      className={`ruler-fill${pillar.percent < 45 ? ' is-alert' : ''}`}
                      style={{ width: `${pillar.percent}%` }}
                    />
                  </div>
                  <small>{pillar.percent}%</small>
                </div>
                <small className="ruler-note">{pillar.note}</small>
              </div>
            ))}
          </div>
        </section>
      )}

      {aiSummary && (
        <section aria-label="AI Executive Report Summary" className="journal-notice">
          <Sparkles aria-hidden="true" size={16} strokeWidth={1.75} />
          <p className="sim-explanation-copy">{aiSummary}</p>
        </section>
      )}

      <section className="intel-stage">
        <article className="intel-column">
          <header className="section-rule-header">
            <div>
              <span className="mono-tag">01 / Recurring Commitments</span>
              <h2>Subscriptions & bills</h2>
            </div>
            <span className="mono-meta">
              {recurringData?.recurring_count ?? 0} detected · {formatCurrency(recurringData?.estimated_monthly_total || 0)}/mo
            </span>
          </header>

          {recurringItems.length === 0 ? (
            <div className="editorial-empty">
              No repeating charges detected yet. Log the same merchant across two or more billing cycles to track subscriptions and expected due dates automatically.
            </div>
          ) : (
            <ul className="intel-list">
              {recurringItems.map((item) => (
                <li className="intel-card" key={item.key}>
                  <div className="intel-card-top">
                    <div className="intel-badges">
                      <span className={`severity-pill severity-pill--${item.confidence === 'high' ? 'medium' : 'low'}`}>
                        <CalendarClock aria-hidden="true" size={12} />
                        <span>{item.cadence_label}</span>
                      </span>
                      <span className="mono-tag">{item.category_label}</span>
                    </div>
                    <strong className="intel-amount">{formatCurrency(item.average_amount)}</strong>
                  </div>
                  <div className="intel-card-title">
                    <strong>{item.name}</strong>
                    <span>{formatCurrency(item.estimated_annual_cost)} / yr</span>
                  </div>
                  <div className="intel-card-foot">
                    <small className="intel-method">
                      {item.occurrence_count} cycles · avg every {item.average_interval_days}d · last {item.last_paid_date}
                    </small>
                    <small className="intel-mult">Next: {item.next_expected_date}</small>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </article>

        <article className="intel-column intel-column--border">
          <header className="section-rule-header">
            <div>
              <span className="mono-tag">02 / Monthly Statement Digest</span>
              <h2>Period snapshot</h2>
            </div>
            <button
              className="editorial-link"
              disabled={Boolean(exporting)}
              onClick={() => handleExport('pdf')}
              type="button"
            >
              <Download aria-hidden="true" size={13} strokeWidth={1.75} />
              <span>Save PDF</span>
            </button>
          </header>

          {reportData && (
            <div className="report-digest-box">
              <dl className="digest-grid">
                <div>
                  <dt>Total Spending</dt>
                  <dd>{formatCurrency(reportData.summary.total_expenses)}</dd>
                </div>
                <div>
                  <dt>Effective Income</dt>
                  <dd>{formatCurrency(reportData.summary.monthly_income)}</dd>
                </div>
                <div>
                  <dt>Monthly Budget</dt>
                  <dd>{formatCurrency(reportData.summary.monthly_budget)}</dd>
                </div>
                <div>
                  <dt>Net Savings</dt>
                  <dd>{formatCurrency(reportData.summary.savings_amount)}</dd>
                </div>
              </dl>

              {(reportData.category_breakdown || []).length > 0 && (
                <ul className="allocation-ranked">
                  {reportData.category_breakdown.slice(0, 6).map((cat) => (
                    <li className="allocation-row" key={cat.category}>
                      <div className="allocation-row-head">
                        <span className="allocation-label">
                          <span>{cat.label}</span>
                          {cat.share_percent && <em className="allocation-share">{cat.share_percent}%</em>}
                        </span>
                        <span className="allocation-amount">
                          <strong>{formatCurrency(cat.amount)}</strong>
                        </span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </article>
      </section>
    </div>
  )
}
