import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  EyeOff,
  LoaderCircle,
  RotateCcw,
  Sparkles,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api/client'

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
  return 'Could not load spending intelligence. Please try again.'
}

export default function IntelligencePanel({ period }) {
  const navigate = useNavigate()
  const [anomalyData, setAnomalyData] = useState(null)
  const [recData, setRecData] = useState(null)
  const [includeDismissed, setIncludeDismissed] = useState(false)
  const [busyKey, setBusyKey] = useState('')
  const [explanation, setExplanation] = useState('')
  const [explaining, setExplaining] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    const [year, month] = period.split('-').map(Number)

    Promise.all([
      api.get('analytics/anomalies/', {
        params: { year, month, include_dismissed: includeDismissed },
        signal: controller.signal,
      }),
      api.get('analytics/recommendations/', {
        params: { year, month },
        signal: controller.signal,
      }),
    ])
      .then(([anomRes, recRes]) => {
        if (!active) return
        setAnomalyData(anomRes.data)
        setRecData(recRes.data)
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
  }, [period, includeDismissed])

  async function refreshAnomalies(nextInclude = includeDismissed) {
    const [year, month] = period.split('-').map(Number)
    const response = await api.get('analytics/anomalies/', {
      params: { year, month, include_dismissed: nextInclude },
    })
    setAnomalyData(response.data)
  }

  async function handleDismiss(anomalyKey) {
    setBusyKey(anomalyKey)
    setError('')
    setNotice('')
    try {
      await api.post('analytics/anomalies/dismiss/', { anomaly_key: anomalyKey })
      await refreshAnomalies()
      setNotice('Alert dismissed. You can restore dismissed alerts anytime.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusyKey('')
    }
  }

  async function handleRestore(anomalyKey) {
    setBusyKey(anomalyKey)
    setError('')
    setNotice('')
    try {
      await api.post('analytics/anomalies/restore/', { anomaly_key: anomalyKey })
      await refreshAnomalies()
      setNotice('Alert restored to active review.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setBusyKey('')
    }
  }

  async function handleExplain() {
    const [year, month] = period.split('-').map(Number)
    setExplaining(true)
    setError('')
    try {
      const response = await api.post('analytics/recommendations/explain/', { year, month })
      setExplanation(response.data.explanation || '')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setExplaining(false)
    }
  }

  function openInSimulator(presetMap, sourceTitle) {
    navigate('/app/simulator', {
      state: {
        presetAdjustments: presetMap || {},
        sourceTitle: sourceTitle || 'Personalized Savings Plan',
      },
    })
  }

  if (loading && (!anomalyData || !recData)) {
    return (
      <div className="journal-loading" role="status">
        <LoaderCircle aria-hidden="true" className="spin" size={18} strokeWidth={1.75} />
        <span>Scanning anomalies & personalized savings…</span>
      </div>
    )
  }

  const anomSummary = anomalyData?.summary || {}
  const recSummary = recData?.summary || {}
  const activeGoal = recData?.active_goal
  const hasCombinedPreset = Object.keys(recData?.combined_simulator_preset || {}).length > 0

  return (
    <div className="intel-shell">
      {error && (
        <div className="form-error journal-alert" role="alert">
          <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div className="journal-notice" role="status">
          <CheckCircle2 aria-hidden="true" size={15} strokeWidth={1.75} />
          <span>{notice}</span>
        </div>
      )}

      <section aria-label="Savings & anomaly summary" className="statement-band">
        <div className="statement-primary">
          <span className="statement-kicker">
            Potential monthly savings · {period}
          </span>
          <strong className="statement-figure">
            {formatCurrency(recSummary.potential_monthly_savings || 0)}
          </strong>
          <span className="delta-pill">
            <span>
              {formatCurrency(recSummary.potential_annual_savings || 0)}/year
              {activeGoal && activeGoal.months_saved
                ? ` · Reach "${activeGoal.title}" ${activeGoal.months_saved} mo sooner`
                : recSummary.current_savings_rate_percent !== null && recSummary.current_savings_rate_percent !== undefined
                  ? ` · Current savings rate ${recSummary.current_savings_rate_percent}%`
                  : ''}
            </span>
          </span>

          <div className="intel-primary-actions">
            {hasCombinedPreset && (
              <button
                className="button button--pill button--compact"
                onClick={() => openInSimulator(recData.combined_simulator_preset, 'Combined Recommendations')}
                type="button"
              >
                <span>Test all in Simulator</span>
                <ArrowRight aria-hidden="true" size={14} strokeWidth={1.75} />
              </button>
            )}
            <button
              className="button button--outline button--pill button--compact"
              disabled={explaining}
              onClick={handleExplain}
              type="button"
            >
              {explaining ? (
                <LoaderCircle aria-hidden="true" className="spin" size={14} />
              ) : (
                <Sparkles aria-hidden="true" size={14} />
              )}
              <span>{explaining ? 'Generating…' : 'AI Action Plan'}</span>
            </button>
          </div>
        </div>

        <div className="statement-ruler">
          <div className="ruler-item">
            <div className="ruler-head">
              <span>Unusual spending alerts</span>
              <strong>{anomSummary.active_count ?? 0} active</strong>
            </div>
            <small className="ruler-note">
              {anomSummary.high_severity_count
                ? `${anomSummary.high_severity_count} high severity · ${formatCurrency(anomSummary.total_flagged_amount)} flagged`
                : anomSummary.active_count
                  ? `${formatCurrency(anomSummary.total_flagged_amount)} flagged for review`
                  : 'No active unusual spikes in this period'}
            </small>
          </div>

          <div className="ruler-item">
            <div className="ruler-head">
              <span>Statistical sample</span>
              <strong>{anomalyData?.analyzed_transaction_count ?? 0} entries</strong>
            </div>
            <small className="ruler-note">
              Compared against {anomalyData?.history_transaction_count ?? 0} trailing records (MAD, IQR & Isolation Forest)
            </small>
          </div>

          <div className="ruler-item">
            <div className="ruler-head">
              <span>Dismissed alerts</span>
              <button
                className="inline-text-action"
                onClick={() => {
                  setLoading(true)
                  setIncludeDismissed((prev) => !prev)
                }}
                type="button"
              >
                {includeDismissed ? 'Hide dismissed' : `Show dismissed (${anomSummary.dismissed_count ?? 0})`}
              </button>
            </div>
            <small className="ruler-note">
              Dismissed exceptions stay hidden across refreshes unless restored.
            </small>
          </div>
        </div>
      </section>

      {explanation && (
        <section aria-label="AI action plan" className="journal-notice">
          <Sparkles aria-hidden="true" size={16} strokeWidth={1.75} />
          <p className="sim-explanation-copy">{explanation}</p>
        </section>
      )}

      <section className="intel-stage">
        <article className="intel-column">
          <header className="section-rule-header">
            <div>
              <span className="mono-tag">01 / Unusual Expense Detection</span>
              <h2>Flagged entries & spikes</h2>
            </div>
            <span className="mono-meta">{(anomalyData?.anomalies || []).length} shown</span>
          </header>

          {!anomalyData?.has_sufficient_data && (anomalyData?.anomalies || []).length === 0 ? (
            <div className="editorial-empty">
              Log at least {anomalyData?.minimum_transactions_recommended ?? 5} expenses so statistical outlier and frequency baselines can calibrate accurately.
            </div>
          ) : (anomalyData?.anomalies || []).length === 0 ? (
            <div className="editorial-empty">
              No unusual transactions, duplicate charges, or category spikes detected for {period}.
            </div>
          ) : (
            <ul className="intel-list">
              {anomalyData.anomalies.map((item) => (
                <li
                  className={`intel-card${item.dismissed ? ' is-dismissed' : ''}`}
                  key={item.anomaly_key}
                >
                  <div className="intel-card-top">
                    <div className="intel-badges">
                      <span className={`severity-pill severity-pill--${item.severity}`}>
                        <AlertTriangle aria-hidden="true" size={12} strokeWidth={1.85} />
                        <span>{item.severity}</span>
                      </span>
                      <span className="mono-tag">{item.type_label}</span>
                      {item.multiplier && item.multiplier > 1 && (
                        <span className="intel-mult">{item.multiplier}x baseline</span>
                      )}
                    </div>
                    <strong className="intel-amount">{formatCurrency(item.amount)}</strong>
                  </div>

                  <div className="intel-card-title">
                    <strong>{item.title}</strong>
                    <span>{item.category_label} · {item.expense_date}</span>
                  </div>

                  <p className="intel-card-copy">{item.explanation}</p>

                  <div className="intel-card-foot">
                    <small className="intel-method">{item.detection_method}</small>
                    {item.dismissed ? (
                      <button
                        className="button button--outline button--pill button--xs"
                        disabled={busyKey === item.anomaly_key}
                        onClick={() => handleRestore(item.anomaly_key)}
                        type="button"
                      >
                        <RotateCcw aria-hidden="true" size={13} />
                        <span>Restore</span>
                      </button>
                    ) : (
                      <button
                        className="button button--outline button--pill button--xs"
                        disabled={busyKey === item.anomaly_key}
                        onClick={() => handleDismiss(item.anomaly_key)}
                        type="button"
                      >
                        <EyeOff aria-hidden="true" size={13} />
                        <span>Dismiss</span>
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </article>

        <article className="intel-column intel-column--border">
          <header className="section-rule-header">
            <div>
              <span className="mono-tag">02 / Saving Recommendations</span>
              <h2>Tailored opportunities</h2>
            </div>
            <span className="mono-meta">{(recData?.recommendations || []).length} opportunities</span>
          </header>

          {(recData?.recommendations || []).length === 0 ? (
            <div className="editorial-empty">
              Record expenses and budgets for this month to unlock tailored category trim and pacing recommendations.
            </div>
          ) : (
            <ul className="intel-list">
              {recData.recommendations.map((rec) => (
                <li className="intel-card" key={rec.id}>
                  <div className="intel-card-top">
                    <div className="intel-badges">
                      <span className={`severity-pill severity-pill--${rec.priority}`}>
                        <span>{rec.priority} priority</span>
                      </span>
                      <span className="mono-tag">{rec.category_label}</span>
                    </div>
                    <strong className="intel-saving-fig">
                      +{formatCurrency(rec.potential_monthly_savings)}/mo
                    </strong>
                  </div>

                  <div className="intel-card-title">
                    <strong>{rec.title}</strong>
                    <span>{formatCurrency(rec.annual_impact)} annual potential</span>
                  </div>

                  <p className="intel-card-copy">{rec.description}</p>

                  <div className="intel-card-foot">
                    <small className="intel-method">Python-verified from your ledger</small>
                    <button
                      className="editorial-link"
                      onClick={() => openInSimulator(rec.simulator_preset?.category_adjustments, rec.title)}
                      type="button"
                    >
                      <span>Simulate cut</span>
                      <ArrowRight aria-hidden="true" size={13} strokeWidth={1.75} />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </article>
      </section>
    </div>
  )
}
