import {
  AlertCircle,
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  LoaderCircle,
} from 'lucide-react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'

const CHART_COLORS = [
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

function currentPeriod() {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
}

function formatCurrency(value) {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  }).format(Number(value || 0))
}

function formatShortDate(value) {
  if (!value) return ''
  const [year, month, day] = value.split('-').map(Number)
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
  }).format(new Date(year, month - 1, day))
}

function getErrorMessage(error) {
  const data = error.response?.data
  if (typeof data?.detail === 'string') return data.detail
  if (!error.response) return 'Cannot reach the server. Check your connection and try again.'
  return 'Your financial overview could not be loaded. Please try again.'
}

function monthName(value) {
  return new Intl.DateTimeFormat('en-IN', { month: 'long', year: 'numeric' }).format(
    new Date(value.year, value.month - 1, 1),
  )
}

function buildObservation(dashboard) {
  if (!dashboard) return ''
  const total = Number(dashboard.monthly_expenses || 0)
  const topCategory = dashboard.category_spending?.[0]
  const previous = dashboard.previous_month
  const pctChange = previous?.change_percent
  const budgetPct = dashboard.spending_percent !== null ? Number(dashboard.spending_percent) : null

  if (total === 0) {
    return `No spending is recorded for ${monthName(dashboard.period)} yet. Open the ledger to record your first entry.`
  }

  const parts = []
  if (topCategory && total > 0) {
    const share = Math.round((Number(topCategory.amount) / total) * 100)
    parts.push(`${topCategory.label} accounts for ${share}% of your spending (${formatCurrency(topCategory.amount)})`)
  }
  if (pctChange !== null && pctChange !== undefined) {
    const absPct = Math.abs(Number(pctChange)).toFixed(1).replace(/\.0$/, '')
    const direction = Number(pctChange) > 0 ? 'rose' : Number(pctChange) < 0 ? 'fell' : 'matched'
    if (direction === 'matched') {
      parts.push(`overall expenses matched ${previous.label}`)
    } else {
      parts.push(`overall expenses ${direction} ${absPct}% compared with ${previous.label}`)
    }
  }
  if (budgetPct !== null) {
    if (budgetPct >= 100) {
      parts.push(`your monthly budget limit has been reached (${dashboard.spending_percent}% used)`)
    } else if (budgetPct >= 80) {
      parts.push(`${dashboard.spending_percent}% of your monthly budget has been utilized`)
    }
  }

  if (!parts.length) {
    return `Recorded spending for ${monthName(dashboard.period)} totals ${formatCurrency(total)}.`
  }

  const sentence = parts.join(', while ')
  return `${sentence.charAt(0).toUpperCase()}${sentence.slice(1)}.`
}

function ChartTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  const entry = payload[0]
  const heading = label || entry.payload?.label || entry.name || 'Spending'
  return (
    <div className="journal-tooltip">
      <span className="journal-tooltip-label">{heading}</span>
      <strong className="journal-tooltip-value">{formatCurrency(entry.value)}</strong>
    </div>
  )
}

export default function DashboardPage() {
  const [period, setPeriod] = useState(currentPeriod)
  const [dashboard, setDashboard] = useState(null)
  const [intelSummary, setIntelSummary] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const chartData = useMemo(
    () => dashboard?.monthly_trend.map((item) => ({
      ...item,
      chartAmount: Number(item.amount),
      chartLabel: item.label.slice(0, 3),
    })) || [],
    [dashboard],
  )
  const hasTrendExpenses = chartData.some((item) => item.chartAmount > 0)
  const categoryData = useMemo(
    () => dashboard?.category_spending.map((item) => ({
      ...item,
      chartAmount: Number(item.amount),
    })) || [],
    [dashboard],
  )

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    const [year, month] = period.split('-').map(Number)

    async function loadDashboard() {
      setLoading(true)
      setError('')
      try {
        const [dashRes, anomRes, recRes] = await Promise.all([
          api.get('analytics/dashboard/', {
            params: { year, month },
            signal: controller.signal,
          }),
          api.get('analytics/anomalies/', {
            params: { year, month },
            signal: controller.signal,
          }).catch(() => null),
          api.get('analytics/recommendations/', {
            params: { year, month },
            signal: controller.signal,
          }).catch(() => null),
        ])
        if (active) {
          setDashboard(dashRes.data)
          setIntelSummary({
            anomalies: anomRes?.data?.summary?.active_count || 0,
            savings: recRes?.data?.summary?.potential_monthly_savings || '0.00',
          })
        }
      } catch (requestError) {
        if (active && requestError.code !== 'ERR_CANCELED') {
          setError(getErrorMessage(requestError))
        }
      } finally {
        if (active) setLoading(false)
      }
    }

    loadDashboard()
    return () => {
      active = false
      controller.abort()
    }
  }, [period])

  function handlePeriodChange(event) {
    if (event.target.value) {
      setDashboard(null)
      setLoading(true)
      setPeriod(event.target.value)
    }
  }

  const previous = dashboard?.previous_month
  const change = Number(previous?.change_amount || 0)
  const monthComparison = previous?.change_percent === null
    ? 'No previous-month spending to compare'
    : `${change > 0 ? '+' : ''}${formatCurrency(change)} (${Number(previous?.change_percent) > 0 ? '+' : ''}${previous?.change_percent}%) vs ${previous?.label}`

  const spendingValue = dashboard ? formatCurrency(dashboard.monthly_expenses) : '—'
  const budgetValue = dashboard?.monthly_budget === null
    ? 'Not set'
    : dashboard
      ? formatCurrency(dashboard.monthly_budget)
      : '—'
  const remainingValue = dashboard?.remaining_budget === null
    ? 'Not set'
    : dashboard
      ? formatCurrency(dashboard.remaining_budget)
      : '—'
  const savingsValue = dashboard?.savings_amount === null
    ? 'Not set'
    : dashboard
      ? formatCurrency(dashboard.savings_amount)
      : '—'

  const totalCategoryAmount = Number(dashboard?.monthly_expenses || 0)
  const budgetUsedNum = dashboard?.spending_percent !== null && dashboard?.spending_percent !== undefined
    ? Math.min(100, Math.max(0, Number(dashboard.spending_percent)))
    : null
  const observationText = useMemo(() => buildObservation(dashboard), [dashboard])

  return (
    <div className="atelier-page">
      <header className="folio-header">
        <div>
          <span className="mono-tag">01 / Financial Perspective</span>
          <h1>
            Your money, <em>in perspective.</em>
          </h1>
        </div>
        <label className="period-control">
          <span>Month</span>
          <input aria-label="Dashboard month" onChange={handlePeriodChange} type="month" value={period} />
        </label>
      </header>

      {error && (
        <div className="form-error journal-alert" role="alert">
          <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
          <span>{error}</span>
        </div>
      )}

      {loading && !dashboard ? (
        <div className="journal-loading" role="status">
          <LoaderCircle aria-hidden="true" className="spin" size={18} strokeWidth={1.75} />
          <span>Compiling financial overview…</span>
        </div>
      ) : dashboard && (
        <>
          <section aria-label="Monthly financial summary" className="statement-band">
            <div className="statement-primary">
              <span className="statement-kicker">
                Total spending · {monthName(dashboard.period)}
              </span>
              <strong className="statement-figure">{spendingValue}</strong>
              <span className={`delta-pill${change > 0 ? ' is-up' : change < 0 ? ' is-down' : ''}`}>
                {previous?.change_percent !== null && (
                  change > 0 ? (
                    <ArrowUpRight aria-hidden="true" size={15} strokeWidth={1.85} />
                  ) : change < 0 ? (
                    <ArrowDownRight aria-hidden="true" size={15} strokeWidth={1.85} />
                  ) : null
                )}
                <span>{monthComparison}</span>
              </span>
            </div>

            <div className="statement-ruler">
              <div className="ruler-item">
                <div className="ruler-head">
                  <span>Monthly budget</span>
                  <strong>{budgetValue}</strong>
                </div>
                {budgetUsedNum !== null ? (
                  <div className="ruler-meter">
                    <div aria-hidden="true" className="ruler-track">
                      <span
                        className={`ruler-fill${Number(dashboard.spending_percent) >= 80 ? ' is-alert' : ''}`}
                        style={{ width: `${budgetUsedNum}%` }}
                      />
                    </div>
                    <small>{dashboard.spending_percent}% used</small>
                  </div>
                ) : (
                  <small className="ruler-note">No budget set for this month</small>
                )}
              </div>

              <div className="ruler-item">
                <div className="ruler-head">
                  <span>Remaining budget</span>
                  <strong>{remainingValue}</strong>
                </div>
                <small className="ruler-note">
                  {dashboard.monthly_budget === null
                    ? 'Create a budget to track your limit'
                    : 'Budget minus recorded spending'}
                </small>
              </div>

              <div className="ruler-item">
                <div className="ruler-head">
                  <span>Income after spending</span>
                  <strong>{savingsValue}</strong>
                </div>
                <small className="ruler-note">
                  {dashboard.monthly_income === null
                    ? 'Add monthly income in your profile'
                    : 'Income minus recorded spending'}
                </small>
              </div>
            </div>
          </section>

          <section aria-label="Editorial observation" className="observation-band">
            <span className="observation-pill">Observation</span>
            <p className="observation-quote">{observationText}</p>
            {intelSummary && (intelSummary.anomalies > 0 || Number(intelSummary.savings) > 0) && (
              <Link className="editorial-link observation-intel-link" to="/app/analytics?tab=intelligence">
                <span>
                  {intelSummary.anomalies > 0
                    ? `${intelSummary.anomalies} unusual alert${intelSummary.anomalies === 1 ? '' : 's'}`
                    : `Save ${formatCurrency(intelSummary.savings)}/mo`}
                </span>
                <ArrowRight aria-hidden="true" size={14} strokeWidth={1.75} />
              </Link>
            )}
          </section>

          <section className="dashboard-stage">
            <article className="trajectory-basin">
              <header className="section-rule-header">
                <div>
                  <span className="mono-tag">02 / Trajectory</span>
                  <h2>Six-month momentum</h2>
                </div>
                <span className="mono-meta">{monthName(dashboard.period)}</span>
              </header>

              {!hasTrendExpenses ? (
                <div className="editorial-empty">No expenses recorded in this six-month period.</div>
              ) : (
                <div aria-label="Monthly spending trend chart" className="trajectory-canvas" role="img">
                  <ResponsiveContainer height="100%" width="100%">
                    <AreaChart data={chartData} margin={{ top: 14, right: 12, left: 0, bottom: 0 }}>
                      <defs>
                        <linearGradient id="atelierSpendingFill" x1="0" x2="0" y1="0" y2="1">
                          <stop offset="0%" stopColor="#B54D35" stopOpacity={0.2} />
                          <stop offset="95%" stopColor="#F2EAE0" stopOpacity={0.0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid stroke="#DFCEB8" strokeDasharray="3 5" vertical={false} />
                      <XAxis
                        axisLine={{ stroke: '#DFCEB8' }}
                        dataKey="chartLabel"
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
                      <Tooltip content={<ChartTooltip />} />
                      <Area
                        activeDot={{ fill: '#471921', r: 5, stroke: '#FAF7F2', strokeWidth: 2 }}
                        dataKey="chartAmount"
                        fill="url(#atelierSpendingFill)"
                        name="Spending"
                        stroke="#B54D35"
                        strokeWidth={2.25}
                        type="monotone"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}
            </article>

            <article className="allocation-column">
              <header className="section-rule-header">
                <div>
                  <span className="mono-tag">03 / Allocation</span>
                  <h2>By category</h2>
                </div>
                {dashboard.spending_percent !== null && (
                  <span className={`allocation-badge${Number(dashboard.spending_percent) >= 80 ? ' is-alert' : ''}`}>
                    {dashboard.spending_percent}% used
                  </span>
                )}
              </header>

              {categoryData.length === 0 ? (
                <div className="editorial-empty">Category totals will appear after you record expenses.</div>
              ) : (
                <div className="allocation-stack">
                  <div aria-label="Category spending distribution chart" className="allocation-ring" role="img">
                    <ResponsiveContainer height="100%" width="100%">
                      <PieChart>
                        <Pie
                          data={categoryData}
                          dataKey="chartAmount"
                          innerRadius="64%"
                          nameKey="label"
                          outerRadius="90%"
                          paddingAngle={2}
                          stroke="#FAF7F2"
                          strokeWidth={2}
                        >
                          {categoryData.map((item, index) => (
                            <Cell fill={CHART_COLORS[index % CHART_COLORS.length]} key={item.category} />
                          ))}
                        </Pie>
                        <Tooltip content={<ChartTooltip />} />
                      </PieChart>
                    </ResponsiveContainer>
                    <div className="ring-center">
                      <span>Total</span>
                      <strong>{formatCurrency(dashboard.monthly_expenses)}</strong>
                    </div>
                  </div>

                  <ul className="allocation-ranked">
                    {dashboard.category_spending.map((item, index) => {
                      const share = totalCategoryAmount > 0
                        ? Math.round((Number(item.amount) / totalCategoryAmount) * 100)
                        : 0
                      const color = CHART_COLORS[index % CHART_COLORS.length]
                      return (
                        <li className="allocation-row" key={item.category}>
                          <div className="allocation-row-head">
                            <span className="allocation-label">
                              <i style={{ backgroundColor: color }} />
                              <span>{item.label}</span>
                              <em className="allocation-share">{share}%</em>
                            </span>
                            <span className="allocation-amount">
                              <strong>{formatCurrency(item.amount)}</strong>
                              {item.budget_amount && <small>of {formatCurrency(item.budget_amount)}</small>}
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
                </div>
              )}
            </article>

            <article className="entries-column">
              <header className="section-rule-header">
                <div>
                  <span className="mono-tag">04 / Recent</span>
                  <h2>Latest activity</h2>
                </div>
                <Link className="editorial-link" to="/app/transactions">
                  <span>Full ledger</span>
                  <ArrowRight aria-hidden="true" size={14} strokeWidth={1.75} />
                </Link>
              </header>

              {dashboard.recent_transactions.length === 0 ? (
                <div className="editorial-empty-row">
                  <p>No transactions recorded for this month.</p>
                  <Link className="editorial-link" to="/app/transactions">
                    <span>Record entry</span>
                    <ArrowRight aria-hidden="true" size={14} strokeWidth={1.75} />
                  </Link>
                </div>
              ) : (
                <ul className="entries-stream">
                  {dashboard.recent_transactions.map((expense) => {
                    const category = dashboard.category_spending.find((item) => item.category === expense.category)
                    return (
                      <li className="entry-row" key={expense.id}>
                        <div className="entry-main">
                          <strong>{expense.title}</strong>
                          <span className="entry-subline">
                            <time dateTime={expense.expense_date}>{formatShortDate(expense.expense_date)}</time>
                            <span> · {category?.label || expense.category}</span>
                          </span>
                        </div>
                        <strong className="entry-amount">{formatCurrency(expense.amount)}</strong>
                      </li>
                    )
                  })}
                </ul>
              )}
            </article>
          </section>
        </>
      )}
    </div>
  )
}
