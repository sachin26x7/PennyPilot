import {
  AlertCircle,
  ArrowDownRight,
  ArrowUpRight,
  Info,
  LoaderCircle,
  TrendingDown,
  TrendingUp,
} from 'lucide-react'
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import IntelligencePanel from '../components/IntelligencePanel'
import ReportsHealthPanel from '../components/ReportsHealthPanel'

const BAR_COLORS = [
  '#B54D35',
  '#471921',
  '#D4745A',
  '#9C6F26',
  '#B45467',
  '#D9A55B',
  '#8C3542',
  '#DF9A82',
  '#963B26',
  '#C67180',
  '#C7B293',
]

const NOW = new Date()
const CURRENT_YEAR = NOW.getFullYear()
const CURRENT_PERIOD = `${CURRENT_YEAR}-${String(NOW.getMonth() + 1).padStart(2, '0')}`

function formatCurrency(value) {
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
  return 'Analytics could not be loaded. Please try again.'
}

function YearTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  return (
    <div className="journal-tooltip">
      <span className="journal-tooltip-label">{label}</span>
      {payload.map((entry) => (
        <div className="tooltip-line" key={entry.dataKey}>
          <span>{entry.name}: </span>
          <strong className="journal-tooltip-value">{formatCurrency(entry.value)}</strong>
        </div>
      ))}
    </div>
  )
}

function ForecastTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  const row = payload[0]?.payload
  if (!row) return null
  return (
    <div className="journal-tooltip">
      <span className="journal-tooltip-label">{row.label || label}</span>
      {row.actual !== null && (
        <div className="tooltip-line">
          <span>Actual: </span>
          <strong className="journal-tooltip-value">{formatCurrency(row.actual)}</strong>
        </div>
      )}
      {row.forecast !== null && (
        <div className="tooltip-line">
          <span>Forecast: </span>
          <strong className="journal-tooltip-value">{formatCurrency(row.forecast)}</strong>
        </div>
      )}
      {row.band && (
        <div className="tooltip-line">
          <span>80% Range: </span>
          <strong>{formatCurrency(row.band[0])} – {formatCurrency(row.band[1])}</strong>
        </div>
      )}
    </div>
  )
}

export default function AnalyticsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const initialTab = searchParams.get('tab')
  const [mode, setMode] = useState(
    initialTab === 'forecast' || initialTab === 'intelligence' || initialTab === 'reports'
      ? initialTab
      : 'yearly',
  )
  const [year, setYear] = useState(CURRENT_YEAR)
  const [intelPeriod, setIntelPeriod] = useState(CURRENT_PERIOD)
  const [data, setData] = useState(null)
  const [forecastData, setForecastData] = useState(null)
  const [breakdownTab, setBreakdownTab] = useState('category')
  const [loading, setLoading] = useState(true)
  const [forecastLoading, setForecastLoading] = useState(true)
  const [error, setError] = useState('')

  const yearOptions = useMemo(
    () => Array.from({ length: 6 }, (_, idx) => CURRENT_YEAR - idx),
    [],
  )

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    api.get('analytics/yearly/', {
      params: { year },
      signal: controller.signal,
    })
      .then((res) => {
        if (active) {
          setData(res.data)
          setError('')
        }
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
  }, [year])

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    api.get('analytics/forecast/', { signal: controller.signal })
      .then((res) => {
        if (active) setForecastData(res.data)
      })
      .catch((requestError) => {
        if (active && requestError.code !== 'ERR_CANCELED') {
          setError(getErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) setForecastLoading(false)
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [])

  function handleYearChange(event) {
    setData(null)
    setError('')
    setLoading(true)
    setYear(Number(event.target.value))
  }

  const chartData = useMemo(
    () => (data?.monthly_comparison || []).map((item) => ({
      ...item,
      currentSpend: Number(item.amount),
      previousSpend: Number(item.previous_year_amount),
    })),
    [data],
  )

  const forecastTimeline = useMemo(() => {
    const items = forecastData?.timeline || []
    return items.map((item, idx) => {
      const isLastActual = !item.is_forecast && items[idx + 1]?.is_forecast
      const actualVal = item.actual_amount !== null ? Number(item.actual_amount) : null
      const forecastVal = item.predicted_amount !== null ? Number(item.predicted_amount) : null
      return {
        ...item,
        actual: actualVal,
        // Connect line smoothly from last actual month into forecast point
        forecast: item.is_forecast ? forecastVal : isLastActual ? actualVal : null,
        band: item.is_forecast
          ? [Number(item.lower_bound), Number(item.upper_bound)]
          : isLastActual && actualVal !== null
            ? [actualVal, actualVal]
            : null,
      }
    })
  }, [forecastData])

  const change = Number(data?.change_amount || 0)
  const yoyComparison = data?.change_percent === null
    ? `No spending recorded in ${data?.previous_year}`
    : `${change > 0 ? '+' : ''}${formatCurrency(change)} (${Number(data?.change_percent) > 0 ? '+' : ''}${data?.change_percent}%) vs ${data?.previous_year}`

  const activeItems = breakdownTab === 'category'
    ? (data?.category_totals || [])
    : (data?.payment_methods || [])

  const isLoading = mode === 'yearly'
    ? (loading && !data)
    : mode === 'forecast'
      ? (forecastLoading && !forecastData)
      : false

  function switchMode(nextMode) {
    setMode(nextMode)
    if (nextMode === 'yearly') {
      setSearchParams({}, { replace: true })
    } else {
      setSearchParams({ tab: nextMode }, { replace: true })
    }
  }

  return (
    <div className="atelier-page">
      <header className="folio-header">
        <div>
          <span className="mono-tag">06 / Annual & Predictive Intelligence</span>
          <h1>
            {mode === 'yearly' ? (
              <>Yearly <em>analytics.</em></>
            ) : mode === 'forecast' ? (
              <>Expense <em>forecast.</em></>
            ) : mode === 'intelligence' ? (
              <>Spending <em>intelligence.</em></>
            ) : (
              <>Health &amp; <em>reports.</em></>
            )}
          </h1>
          <p className="folio-subtitle">
            {mode === 'yearly'
              ? 'Compare annual spending rhythm, payment channels, and category totals.'
              : mode === 'forecast'
                ? 'Scikit-learn Ridge regression forecasts with trend detection and uncertainty intervals.'
                : mode === 'intelligence'
                  ? 'Statistical outlier alerts, spike detection, and Python-verified saving opportunities.'
                  : 'Financial health score, recurring subscriptions, and downloadable CSV / PDF reports.'}
          </p>
        </div>

        <div className="analytics-controls">
          <div className="pill-cluster pill-cluster--sm" role="tablist" aria-label="Analytics mode">
            <button
              aria-selected={mode === 'yearly'}
              className={mode === 'yearly' ? 'is-selected' : ''}
              onClick={() => switchMode('yearly')}
              role="tab"
              type="button"
            >
              Yearly
            </button>
            <button
              aria-selected={mode === 'forecast'}
              className={mode === 'forecast' ? 'is-selected' : ''}
              onClick={() => switchMode('forecast')}
              role="tab"
              type="button"
            >
              ML Forecast
            </button>
            <button
              aria-selected={mode === 'intelligence'}
              className={mode === 'intelligence' ? 'is-selected' : ''}
              onClick={() => switchMode('intelligence')}
              role="tab"
              type="button"
            >
              Anomalies &amp; Savings
            </button>
            <button
              aria-selected={mode === 'reports'}
              className={mode === 'reports' ? 'is-selected' : ''}
              onClick={() => switchMode('reports')}
              role="tab"
              type="button"
            >
              Health &amp; Reports
            </button>
          </div>

          {mode === 'yearly' && (
            <label className="period-control">
              <span>Year</span>
              <select
                aria-label="Analytics year"
                onChange={handleYearChange}
                value={year}
              >
                {yearOptions.map((y) => (
                  <option key={y} value={y}>{y}</option>
                ))}
              </select>
            </label>
          )}

          {(mode === 'intelligence' || mode === 'reports') && (
            <label className="period-control">
              <span>Month</span>
              <input
                aria-label="Report month"
                onChange={(e) => e.target.value && setIntelPeriod(e.target.value)}
                type="month"
                value={intelPeriod}
              />
            </label>
          )}
        </div>
      </header>

      {error && (
        <div className="form-error journal-alert" role="alert">
          <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
          <span>{error}</span>
        </div>
      )}

      {isLoading ? (
        <div className="journal-loading" role="status">
          <LoaderCircle aria-hidden="true" className="spin" size={18} strokeWidth={1.75} />
          <span>{mode === 'yearly' ? 'Compiling annual analytics…' : 'Training ML forecast model…'}</span>
        </div>
      ) : mode === 'yearly' && data ? (
        <>
          <section aria-label="Annual financial summary" className="statement-band">
            <div className="statement-primary">
              <span className="statement-kicker">
                Annual recorded spending · {data.year}
              </span>
              <strong className="statement-figure">{formatCurrency(data.total_expenses)}</strong>
              <span className={`delta-pill${change > 0 ? ' is-up' : change < 0 ? ' is-down' : ''}`}>
                {data.change_percent !== null && (
                  change > 0 ? (
                    <ArrowUpRight aria-hidden="true" size={15} strokeWidth={1.85} />
                  ) : change < 0 ? (
                    <ArrowDownRight aria-hidden="true" size={15} strokeWidth={1.85} />
                  ) : null
                )}
                <span>{yoyComparison}</span>
              </span>
            </div>

            <div className="statement-ruler">
              <div className="ruler-item">
                <div className="ruler-head">
                  <span>Average active month</span>
                  <strong>{formatCurrency(data.average_monthly_spending)}</strong>
                </div>
                <small className="ruler-note">
                  Across {data.active_months} active {data.active_months === 1 ? 'month' : 'months'} ({data.transaction_count} transactions)
                </small>
              </div>

              <div className="ruler-item">
                <div className="ruler-head">
                  <span>Peak / Lowest month</span>
                  <strong>
                    {data.highest_month
                      ? `${data.highest_month.label.slice(0, 3)} (${formatCurrency(data.highest_month.amount)})`
                      : '—'}
                  </strong>
                </div>
                <small className="ruler-note">
                  {data.lowest_month
                    ? `Lowest active: ${data.lowest_month.label} (${formatCurrency(data.lowest_month.amount)})`
                    : 'No expenses recorded this year'}
                </small>
              </div>

              <div className="ruler-item">
                <div className="ruler-head">
                  <span>Recorded income / Net</span>
                  <strong>{data.total_income !== null ? formatCurrency(data.total_income) : 'Not recorded'}</strong>
                </div>
                <small className="ruler-note">
                  {data.net_savings !== null
                    ? `Annual net balance: ${formatCurrency(data.net_savings)}`
                    : 'Log monthly income entries in Budgets to track annual net'}
                </small>
              </div>
            </div>
          </section>

          <section className="analytics-stage">
            <article className="trajectory-basin">
              <header className="section-rule-header">
                <div>
                  <span className="mono-tag">Year-over-Year</span>
                  <h2>{data.year} vs {data.previous_year}</h2>
                </div>
                <span className="mono-meta">Monthly comparison</span>
              </header>

              <div aria-label="Yearly comparison bar chart" className="trajectory-canvas" role="img">
                <ResponsiveContainer height="100%" width="100%">
                  <BarChart data={chartData} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#DFCEB8" strokeDasharray="3 5" vertical={false} />
                    <XAxis
                      axisLine={{ stroke: '#DFCEB8' }}
                      dataKey="short_label"
                      tick={{ fill: '#8C595E', fontFamily: 'monospace', fontSize: 11 }}
                      tickLine={false}
                    />
                    <YAxis
                      axisLine={false}
                      tick={{ fill: '#8C595E', fontFamily: 'monospace', fontSize: 11 }}
                      tickFormatter={(value) => new Intl.NumberFormat('en-IN', { notation: 'compact' }).format(value)}
                      tickLine={false}
                      width={46}
                    />
                    <Tooltip content={<YearTooltip />} />
                    <Legend wrapperStyle={{ fontSize: '12px', fontFamily: 'monospace' }} />
                    <Bar dataKey="currentSpend" fill="#B54D35" name={String(data.year)} radius={[4, 4, 0, 0]} />
                    <Bar dataKey="previousSpend" fill="#D8C3A8" name={String(data.previous_year)} radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </article>

            <article className="allocation-column">
              <header className="section-rule-header">
                <div>
                  <span className="mono-tag">Annual Breakdown</span>
                  <h2>{breakdownTab === 'category' ? 'By category' : 'By payment method'}</h2>
                </div>
                <div className="pill-cluster pill-cluster--sm" role="tablist">
                  <button
                    aria-selected={breakdownTab === 'category'}
                    className={breakdownTab === 'category' ? 'is-selected' : ''}
                    onClick={() => setBreakdownTab('category')}
                    role="tab"
                    type="button"
                  >
                    Categories
                  </button>
                  <button
                    aria-selected={breakdownTab === 'payment'}
                    className={breakdownTab === 'payment' ? 'is-selected' : ''}
                    onClick={() => setBreakdownTab('payment')}
                    role="tab"
                    type="button"
                  >
                    Payments
                  </button>
                </div>
              </header>

              {activeItems.length === 0 ? (
                <p className="editorial-empty">No expenses recorded in {data.year}.</p>
              ) : (
                <ul className="allocation-ranked allocation-ranked--tall">
                  {activeItems.map((item, index) => {
                    const key = item.category || item.payment_method
                    const share = Number(item.share_percent || 0)
                    const color = BAR_COLORS[index % BAR_COLORS.length]
                    return (
                      <li className="allocation-row" key={key}>
                        <div className="allocation-row-head">
                          <span className="allocation-label">
                            <i style={{ backgroundColor: color }} />
                            <span>{item.label}</span>
                            <em className="allocation-share">
                              {Math.round(share)}% · {item.transaction_count}x
                            </em>
                          </span>
                          <span className="allocation-amount">
                            <strong>{formatCurrency(item.amount)}</strong>
                          </span>
                        </div>
                        <div aria-hidden="true" className="allocation-bar-track">
                          <span
                            className="allocation-bar-fill"
                            style={{ backgroundColor: color, width: `${Math.max(share, 3)}%` }}
                          />
                        </div>
                      </li>
                    )
                  })}
                </ul>
              )}
            </article>
          </section>
        </>
      ) : mode === 'forecast' && forecastData ? (
        <>
          <section aria-label="ML forecast summary" className="statement-band">
            <div className="statement-primary">
              <span className="statement-kicker">
                {forecastData.next_month_forecast
                  ? `Predicted next month · ${forecastData.target_period.label} ${forecastData.target_period.year}`
                  : `Current month pacing · ${forecastData.current_period.label} ${forecastData.current_period.year}`}
              </span>
              <strong className="statement-figure">
                {forecastData.next_month_forecast
                  ? formatCurrency(forecastData.next_month_forecast.expected)
                  : forecastData.end_of_month_estimate
                    ? formatCurrency(forecastData.end_of_month_estimate.expected)
                    : '—'}
              </strong>
              {forecastData.next_month_forecast ? (
                <span className="delta-pill">
                  <span>
                    80% interval: {formatCurrency(forecastData.next_month_forecast.lower_bound)} – {formatCurrency(forecastData.next_month_forecast.upper_bound)} ({forecastData.next_month_forecast.confidence_level} confidence)
                  </span>
                </span>
              ) : (
                <span className="delta-pill is-up">
                  <span>{forecastData.message}</span>
                </span>
              )}
            </div>

            <div className="statement-ruler">
              <div className="ruler-item">
                <div className="ruler-head">
                  <span>End-of-month estimate</span>
                  <strong>
                    {forecastData.end_of_month_estimate
                      ? formatCurrency(forecastData.end_of_month_estimate.expected)
                      : '—'}
                  </strong>
                </div>
                <small className="ruler-note">
                  {forecastData.end_of_month_estimate
                    ? `Range: ${formatCurrency(forecastData.end_of_month_estimate.lower_bound)} – ${formatCurrency(forecastData.end_of_month_estimate.upper_bound)}`
                    : 'No expenses recorded yet'}
                </small>
              </div>

              <div className="ruler-item">
                <div className="ruler-head">
                  <span>Current month progress</span>
                  <strong>
                    {forecastData.end_of_month_estimate
                      ? `${formatCurrency(forecastData.end_of_month_estimate.spent_so_far)} spent`
                      : '—'}
                  </strong>
                </div>
                <small className="ruler-note">
                  {forecastData.end_of_month_estimate
                    ? `Day ${forecastData.end_of_month_estimate.days_elapsed} of ${forecastData.end_of_month_estimate.days_in_month} · Daily avg ${formatCurrency(forecastData.end_of_month_estimate.daily_average)}`
                    : 'Add transactions to begin pacing'}
                </small>
              </div>

              <div className="ruler-item">
                <div className="ruler-head">
                  <span>Historical sample</span>
                  <strong>{forecastData.history_months} {forecastData.history_months === 1 ? 'month' : 'months'}</strong>
                </div>
                <small className="ruler-note">
                  {forecastData.next_month_forecast
                    ? `${forecastData.next_month_forecast.model_name} (MAE ₹${forecastData.next_month_forecast.mae})`
                    : `${forecastData.transaction_count} transactions · ${forecastData.minimum_months_required} months needed for ML regression`}
                </small>
              </div>
            </div>
          </section>

          <section className="forecast-stage">
            <article className="trajectory-basin">
              <header className="section-rule-header">
                <div>
                  <span className="mono-tag">ML Trajectory & Band</span>
                  <h2>Historical vs forecast</h2>
                </div>
                <span className="mono-meta">Shaded 80% uncertainty</span>
              </header>

              {forecastTimeline.length === 0 ? (
                <div className="editorial-empty">No historical data to plot yet.</div>
              ) : (
                <div aria-label="ML expense forecast chart" className="trajectory-canvas" role="img">
                  <ResponsiveContainer height="100%" width="100%">
                    <ComposedChart data={forecastTimeline} margin={{ top: 14, right: 12, left: 0, bottom: 0 }}>
                      <CartesianGrid stroke="#DFCEB8" strokeDasharray="3 5" vertical={false} />
                      <XAxis
                        axisLine={{ stroke: '#DFCEB8' }}
                        dataKey="short_label"
                        tick={{ fill: '#8C595E', fontFamily: 'monospace', fontSize: 11 }}
                        tickLine={false}
                      />
                      <YAxis
                        axisLine={false}
                        tick={{ fill: '#8C595E', fontFamily: 'monospace', fontSize: 11 }}
                        tickFormatter={(value) => new Intl.NumberFormat('en-IN', { notation: 'compact' }).format(value)}
                        tickLine={false}
                        width={46}
                      />
                      <Tooltip content={<ForecastTooltip />} />
                      <Area
                        dataKey="band"
                        fill="#F6E2D6"
                        fillOpacity={0.85}
                        name="80% Uncertainty Band"
                        stroke="none"
                        type="monotone"
                      />
                      <Line
                        dataKey="actual"
                        dot={{ fill: '#471921', r: 3.5 }}
                        name="Actual"
                        stroke="#471921"
                        strokeWidth={2.25}
                        type="monotone"
                      />
                      <Line
                        dataKey="forecast"
                        dot={{ fill: '#B54D35', r: 4.5 }}
                        name="ML Forecast"
                        stroke="#B54D35"
                        strokeDasharray="5 4"
                        strokeWidth={2.25}
                        type="monotone"
                      />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              )}
            </article>

            <article className="forecast-drivers">
              <header className="section-rule-header">
                <div>
                  <span className="mono-tag">Model Factors</span>
                  <h2>What drives this forecast</h2>
                </div>
              </header>
              <ul className="factors-list">
                {(forecastData.factors || []).map((factor) => (
                  <li className="factor-row" key={factor.title}>
                    <span aria-hidden="true" className={`factor-icon factor-icon--${factor.impact}`}>
                      {factor.impact === 'up' ? (
                        <TrendingUp size={15} strokeWidth={1.75} />
                      ) : factor.impact === 'down' ? (
                        <TrendingDown size={15} strokeWidth={1.75} />
                      ) : (
                        <Info size={15} strokeWidth={1.75} />
                      )}
                    </span>
                    <div>
                      <strong>{factor.title}</strong>
                      <p>{factor.detail}</p>
                    </div>
                  </li>
                ))}
              </ul>
            </article>

            <article className="forecast-categories">
              <header className="section-rule-header">
                <div>
                  <span className="mono-tag">Category Predictions</span>
                  <h2>Next month by category</h2>
                </div>
              </header>

              {(forecastData.category_forecasts || []).length === 0 ? (
                <p className="editorial-empty">
                  Category-level ML forecasts will appear once 3+ distinct months are recorded.
                </p>
              ) : (
                <ul className="cat-forecast-list">
                  {forecastData.category_forecasts.map((item) => (
                    <li className="cat-forecast-row" key={item.category}>
                      <div className="cat-forecast-main">
                        <strong>{item.label}</strong>
                        <span className={`trend-pill trend-pill--${item.trend}`}>
                          {item.trend} ({item.trend_percent > 0 ? '+' : ''}{item.trend_percent}%)
                        </span>
                      </div>
                      <div className="cat-forecast-nums">
                        <strong>{formatCurrency(item.predicted_amount)}</strong>
                        <small>{formatCurrency(item.lower_bound)} – {formatCurrency(item.upper_bound)}</small>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </article>
          </section>
        </>
      ) : mode === 'intelligence' ? (
        <IntelligencePanel key={intelPeriod} period={intelPeriod} />
      ) : mode === 'reports' ? (
        <ReportsHealthPanel key={intelPeriod} period={intelPeriod} />
      ) : null}
    </div>
  )
}
