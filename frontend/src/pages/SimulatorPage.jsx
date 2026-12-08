import {
  AlertCircle,
  BookmarkPlus,
  Check,
  LoaderCircle,
  SlidersHorizontal,
  Sparkles,
  Target,
  Trash2,
} from 'lucide-react'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { api } from '../api/client'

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
  if (data && typeof data === 'object') {
    const messages = Object.values(data).flat().filter((value) => typeof value === 'string')
    if (messages.length) return messages.join(' ')
  }
  if (!error.response) return 'Cannot reach the server. Check your connection and try again.'
  return 'Could not run simulation. Please try again.'
}

function SimTooltip({ active, payload, label }) {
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

export default function SimulatorPage() {
  const location = useLocation()
  const [goals, setGoals] = useState([])
  const [scenarios, setScenarios] = useState([])
  const [simulation, setSimulation] = useState(null)
  const [incomeInput, setIncomeInput] = useState('')
  const [selectedGoalId, setSelectedGoalId] = useState('')
  const [customGoalAmount, setCustomGoalAmount] = useState('100000')
  const [adjustments, setAdjustments] = useState({})
  const [initialPreset] = useState(() => ({
    adjustments: location.state?.presetAdjustments || {},
    sourceTitle: location.state?.sourceTitle || '',
  }))
  const [showAllCats, setShowAllCats] = useState(false)

  // Save scenario & goal forms
  const [scenarioName, setScenarioName] = useState('')
  const [showGoalForm, setShowGoalForm] = useState(false)
  const [goalForm, setGoalForm] = useState({
    title: '',
    target_amount: '',
    current_saved: '0',
    goal_type: 'long_term',
  })

  // AI Explanation state
  const [explanation, setExplanation] = useState('')
  const [explaining, setExplaining] = useState(false)

  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    const presetAdjustments = initialPreset.adjustments
    const sourceTitle = initialPreset.sourceTitle
    const hasPreset = Object.keys(presetAdjustments).length > 0

    Promise.all([
      api.get('goals/', { signal: controller.signal }),
      api.get('scenarios/', { signal: controller.signal }),
      api.post(
        'analytics/simulate/',
        {
          goal_amount: '100000',
          ...(hasPreset ? { category_adjustments: presetAdjustments } : {}),
        },
        { signal: controller.signal },
      ),
    ])
      .then(([goalsRes, scenariosRes, simRes]) => {
        if (!active) return
        const gList = goalsRes.data.results || goalsRes.data || []
        const sList = scenariosRes.data.results || scenariosRes.data || []
        setGoals(gList)
        setScenarios(sList)
        setSimulation(simRes.data)
        if (hasPreset) {
          setAdjustments(presetAdjustments)
          setNotice(
            sourceTitle
              ? `Loaded "${sourceTitle}" adjustments into the simulator.`
              : 'Loaded recommended category cuts into the simulator.',
          )
        }
        if (simRes.data?.income?.monthly_income) {
          setIncomeInput(simRes.data.income.monthly_income)
        }
        if (gList.length) {
          setSelectedGoalId(String(gList[0].id))
        }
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
  }, [initialPreset])

  // Live debounced backend Python recalculation whenever controls change
  useEffect(() => {
    if (loading) return undefined
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      const payload = { category_adjustments: adjustments }
      if (incomeInput !== '') payload.monthly_income = incomeInput
      if (selectedGoalId) {
        payload.savings_goal_id = Number(selectedGoalId)
      } else if (customGoalAmount && Number(customGoalAmount) > 0) {
        payload.goal_amount = customGoalAmount
      }
      api.post('analytics/simulate/', payload, { signal: controller.signal })
        .then((res) => {
          setSimulation(res.data)
          setError('')
        })
        .catch((requestError) => {
          if (requestError.code !== 'ERR_CANCELED') {
            setError(getErrorMessage(requestError))
          }
        })
    }, 180)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [adjustments, customGoalAmount, incomeInput, loading, selectedGoalId])

  function updateReduction(category, value) {
    setExplanation('')
    setAdjustments((prev) => ({
      ...prev,
      [category]: {
        ...(prev[category] || {}),
        reduction_percent: Number(value),
      },
    }))
  }

  async function handleSaveScenario(event) {
    event.preventDefault()
    if (!scenarioName.trim()) return
    setSaving(true)
    setError('')
    setNotice('')
    try {
      const payload = {
        name: scenarioName.trim(),
        category_adjustments: adjustments,
      }
      if (incomeInput !== '') payload.monthly_income = incomeInput
      if (selectedGoalId) {
        payload.savings_goal = Number(selectedGoalId)
      } else if (customGoalAmount) {
        payload.goal_amount = customGoalAmount
      }
      const res = await api.post('scenarios/', payload)
      setScenarios((prev) => [res.data, ...prev])
      setScenarioName('')
      setNotice('Scenario saved for comparison.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }

  async function handleDeleteScenario(id) {
    setError('')
    try {
      await api.delete(`scenarios/${id}/`)
      setScenarios((prev) => prev.filter((item) => item.id !== id))
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  function applyScenario(scenario) {
    setAdjustments(scenario.category_adjustments || {})
    if (scenario.monthly_income !== null && scenario.monthly_income !== undefined) {
      setIncomeInput(scenario.monthly_income)
    }
    if (scenario.savings_goal) {
      setSelectedGoalId(String(scenario.savings_goal))
    } else if (scenario.goal_amount) {
      setSelectedGoalId('')
      setCustomGoalAmount(scenario.goal_amount)
    }
    setNotice(`Loaded scenario "${scenario.name}".`)
  }

  async function handleCreateGoal(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    try {
      const res = await api.post('goals/', goalForm)
      setGoals((prev) => [res.data, ...prev])
      setSelectedGoalId(String(res.data.id))
      setGoalForm({ title: '', target_amount: '', current_saved: '0', goal_type: 'long_term' })
      setShowGoalForm(false)
      setNotice('Savings goal created.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function handleExplainScenario() {
    setExplaining(true)
    setError('')
    try {
      const payload = { category_adjustments: adjustments }
      if (incomeInput !== '') payload.monthly_income = incomeInput
      if (selectedGoalId) {
        payload.savings_goal_id = Number(selectedGoalId)
      } else if (customGoalAmount && Number(customGoalAmount) > 0) {
        payload.goal_amount = customGoalAmount
      }
      const res = await api.post('analytics/simulate/explain/', payload)
      setExplanation(res.data.explanation)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setExplaining(false)
    }
  }

  const visibleCategories = (simulation?.categories || []).filter(
    (item) => showAllCats || Number(item.baseline_spending) > 0 || item.current_budget !== null || item.reduction_percent > 0,
  )

  return (
    <div className="atelier-page">
      <header className="folio-header">
        <div>
          <span className="mono-tag">08 / What-If Financial Simulator</span>
          <h1>
            Scenario <em>simulator.</em>
          </h1>
        </div>

        <button
          className="button button--pill button--outline"
          disabled={explaining || !simulation}
          onClick={handleExplainScenario}
          type="button"
        >
          {explaining ? (
            <LoaderCircle aria-hidden="true" className="spin" size={15} strokeWidth={1.75} />
          ) : (
            <Sparkles aria-hidden="true" size={15} strokeWidth={1.75} />
          )}
          <span>{explaining ? 'Explaining…' : 'AI explain scenario'}</span>
        </button>
      </header>

      {error && (
        <div className="form-error journal-alert" role="alert">
          <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div className="settings-success journal-alert" role="status">
          <Check aria-hidden="true" size={16} strokeWidth={1.85} />
          <span>{notice}</span>
        </div>
      )}

      {explanation && (
        <div className="observation-band" role="region" aria-label="AI scenario explanation">
          <span className="observation-pill">AI Analysis</span>
          <p className="sim-explanation-copy">{explanation}</p>
        </div>
      )}

      {loading && !simulation ? (
        <div className="journal-loading" role="status">
          <LoaderCircle aria-hidden="true" className="spin" size={18} strokeWidth={1.75} />
          <span>Initializing financial simulator…</span>
        </div>
      ) : simulation && (
        <div className="sim-stage">
          {/* Left: Goal Controls & Category Reduction Sliders */}
          <section className="sim-controls">
            <div className="sim-panel-box">
              <div className="sim-box-head">
                <span className="mono-tag">
                  <Target aria-hidden="true" size={12} strokeWidth={1.75} /> Goal & Income
                </span>
                <button
                  className="ribbon-reset"
                  onClick={() => setShowGoalForm((v) => !v)}
                  type="button"
                >
                  {showGoalForm ? 'Cancel' : '+ New goal'}
                </button>
              </div>

              {showGoalForm ? (
                <form className="sim-goal-form" onSubmit={handleCreateGoal}>
                  <div className="form-grid">
                    <div className="field">
                      <label htmlFor="goal-title">Goal title</label>
                      <input
                        id="goal-title"
                        onChange={(e) => setGoalForm((p) => ({ ...p, title: e.target.value }))}
                        placeholder="e.g. Emergency fund"
                        required
                        value={goalForm.title}
                      />
                    </div>
                    <div className="field">
                      <label htmlFor="goal-type">Type</label>
                      <select
                        id="goal-type"
                        onChange={(e) => setGoalForm((p) => ({ ...p, goal_type: e.target.value }))}
                        value={goalForm.goal_type}
                      >
                        <option value="long_term">Long-term goal</option>
                        <option value="monthly">Monthly goal</option>
                      </select>
                    </div>
                  </div>
                  <div className="form-grid">
                    <div className="field">
                      <label htmlFor="goal-target">Target (INR)</label>
                      <input
                        id="goal-target"
                        min="1"
                        onChange={(e) => setGoalForm((p) => ({ ...p, target_amount: e.target.value }))}
                        required
                        step="0.01"
                        type="number"
                        value={goalForm.target_amount}
                      />
                    </div>
                    <div className="field">
                      <label htmlFor="goal-saved">Already saved</label>
                      <input
                        id="goal-saved"
                        min="0"
                        onChange={(e) => setGoalForm((p) => ({ ...p, current_saved: e.target.value }))}
                        step="0.01"
                        type="number"
                        value={goalForm.current_saved}
                      />
                    </div>
                  </div>
                  <button className="button button--pill" type="submit">Save goal</button>
                </form>
              ) : (
                <div className="form-grid">
                  <div className="field">
                    <label htmlFor="sim-goal-select">Savings goal</label>
                    <select
                      id="sim-goal-select"
                      onChange={(e) => setSelectedGoalId(e.target.value)}
                      value={selectedGoalId}
                    >
                      <option value="">Custom target amount</option>
                      {goals.map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.title} ({formatCurrency(g.target_amount)})
                        </option>
                      ))}
                    </select>
                  </div>

                  {selectedGoalId ? (
                    <div className="field">
                      <label htmlFor="sim-income">Monthly income (INR)</label>
                      <input
                        id="sim-income"
                        min="0"
                        onChange={(e) => setIncomeInput(e.target.value)}
                        placeholder="Optional"
                        step="0.01"
                        type="number"
                        value={incomeInput}
                      />
                    </div>
                  ) : (
                    <div className="field">
                      <label htmlFor="sim-custom-goal">Target amount (INR)</label>
                      <input
                        id="sim-custom-goal"
                        min="1"
                        onChange={(e) => setCustomGoalAmount(e.target.value)}
                        step="0.01"
                        type="number"
                        value={customGoalAmount}
                      />
                    </div>
                  )}
                </div>
              )}

              {!selectedGoalId && !showGoalForm && (
                <div className="field sim-income-fallback">
                  <label htmlFor="sim-income-custom">Monthly income (INR)</label>
                  <input
                    id="sim-income-custom"
                    min="0"
                    onChange={(e) => setIncomeInput(e.target.value)}
                    placeholder="Optional"
                    step="0.01"
                    type="number"
                    value={incomeInput}
                  />
                </div>
              )}
            </div>

            <div className="sim-sliders-box">
              <div className="sim-box-head">
                <span className="mono-tag">
                  <SlidersHorizontal aria-hidden="true" size={12} strokeWidth={1.75} /> Category Cuts
                </span>
                <button
                  className="ribbon-reset"
                  onClick={() => setShowAllCats((v) => !v)}
                  type="button"
                >
                  {showAllCats ? 'Active only' : 'Show all categories'}
                </button>
              </div>

              {visibleCategories.length === 0 ? (
                <p className="editorial-empty">
                  Record expenses or configure budgets to simulate category spending cuts.
                </p>
              ) : (
                <ul className="sim-slider-list">
                  {visibleCategories.map((cat) => (
                    <li className="sim-slider-row" key={cat.category}>
                      <div className="sim-slider-top">
                        <strong>{cat.label}</strong>
                        <span>
                          {formatCurrency(cat.baseline_spending)} →{' '}
                          <b>{formatCurrency(cat.proposed_spending)}</b> ({cat.reduction_percent}% cut)
                        </span>
                      </div>
                      <input
                        aria-label={`${cat.label} reduction percentage`}
                        className="sim-range"
                        max="75"
                        min="0"
                        onChange={(e) => updateReduction(cat.category, e.target.value)}
                        step="5"
                        type="range"
                        value={cat.reduction_percent}
                      />
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          {/* Right: Live Results, Cumulative Curve & Scenario Comparison */}
          <section className="sim-results">
            <div className="sim-metrics-band">
              <div className="sim-metric">
                <span>Proposed spend</span>
                <strong>{formatCurrency(simulation.summary.proposed_total_spending)}</strong>
                <small>from {formatCurrency(simulation.summary.baseline_total_spending)}</small>
              </div>
              <div className="sim-metric">
                <span>Monthly savings gained</span>
                <strong>+{formatCurrency(simulation.summary.expense_reduction_savings)}</strong>
                <small>
                  {simulation.summary.proposed_monthly_savings !== null
                    ? `Net: ${formatCurrency(simulation.summary.proposed_monthly_savings)}/mo`
                    : 'From category cuts'}
                </small>
              </div>
              <div className="sim-metric">
                <span>Time to goal</span>
                <strong>
                  {simulation.goal_projection.proposed_months_to_goal !== null
                    ? `${simulation.goal_projection.proposed_months_to_goal} mo`
                    : 'Not reachable'}
                </strong>
                <small>
                  {simulation.goal_projection.months_saved > 0
                    ? `${simulation.goal_projection.months_saved} months faster`
                    : simulation.goal_projection.baseline_months_to_goal !== null
                      ? `Baseline: ${simulation.goal_projection.baseline_months_to_goal} mo`
                      : 'Increase savings or income'}
                </small>
              </div>
            </div>

            <div className="trajectory-basin">
              <header className="section-rule-header">
                <div>
                  <span className="mono-tag">Cumulative Savings Path</span>
                  <h2>Baseline vs proposed</h2>
                </div>
                <span className="mono-meta">Target {formatCurrency(simulation.goal_projection.target_amount)}</span>
              </header>

              <div aria-label="Savings simulation trajectory chart" className="sim-chart" role="img">
                <ResponsiveContainer height="100%" width="100%">
                  <LineChart data={simulation.projection_curve} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#DFCEB8" strokeDasharray="3 5" vertical={false} />
                    <XAxis
                      axisLine={{ stroke: '#DFCEB8' }}
                      dataKey="label"
                      tick={{ fill: '#8C595E', fontFamily: 'monospace', fontSize: 10 }}
                      tickLine={false}
                    />
                    <YAxis
                      axisLine={false}
                      tick={{ fill: '#8C595E', fontFamily: 'monospace', fontSize: 10 }}
                      tickFormatter={(val) => new Intl.NumberFormat('en-IN', { notation: 'compact' }).format(val)}
                      tickLine={false}
                      width={44}
                    />
                    <Tooltip content={<SimTooltip />} />
                    <Legend wrapperStyle={{ fontSize: '11px', fontFamily: 'monospace' }} />
                    {simulation.goal_projection.target_amount && (
                      <ReferenceLine
                        stroke="#471921"
                        strokeDasharray="3 3"
                        y={Number(simulation.goal_projection.target_amount)}
                      />
                    )}
                    <Line
                      dataKey="baseline_cumulative"
                      dot={false}
                      name="Baseline"
                      stroke="#CFAE8A"
                      strokeWidth={2}
                      type="monotone"
                    />
                    <Line
                      dataKey="proposed_cumulative"
                      dot={false}
                      name="Proposed"
                      stroke="#B54D35"
                      strokeWidth={2.5}
                      type="monotone"
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="sim-scenarios-box">
              <form className="sim-save-row" onSubmit={handleSaveScenario}>
                <input
                  aria-label="Scenario name"
                  onChange={(e) => setScenarioName(e.target.value)}
                  placeholder="Name scenario (e.g. Trim dining 20%)"
                  required
                  value={scenarioName}
                />
                <button className="button button--pill" disabled={saving} type="submit">
                  <BookmarkPlus aria-hidden="true" size={15} strokeWidth={1.75} />
                  <span>{saving ? 'Saving…' : 'Save scenario'}</span>
                </button>
              </form>

              {scenarios.length > 0 && (
                <ul className="sim-scenarios-list">
                  {scenarios.map((sc) => (
                    <li className="sim-scenario-row" key={sc.id}>
                      <button className="sim-scenario-load" onClick={() => applyScenario(sc)} type="button">
                        <strong>{sc.name}</strong>
                        <small>
                          Spend {formatCurrency(sc.simulation.summary.proposed_total_spending)} · Save +{formatCurrency(sc.simulation.summary.expense_reduction_savings)}/mo
                          {sc.simulation.goal_projection.proposed_months_to_goal !== null
                            ? ` · ${sc.simulation.goal_projection.proposed_months_to_goal} mo`
                            : ''}
                        </small>
                      </button>
                      <button
                        aria-label={`Delete ${sc.name}`}
                        className="icon-button icon-button--danger"
                        onClick={() => handleDeleteScenario(sc.id)}
                        type="button"
                      >
                        <Trash2 size={14} strokeWidth={1.75} />
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  )
}
