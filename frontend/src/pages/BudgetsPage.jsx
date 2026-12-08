import {
  AlertCircle,
  Check,
  CirclePlus,
  LoaderCircle,
  Pencil,
  Trash2,
  Wallet,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../api/client'

function currentPeriod() {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
}

function monthBounds(period) {
  const [year, month] = period.split('-').map(Number)
  const lastDay = new Date(year, month, 0).getDate()
  return {
    year,
    month,
    date_from: `${year}-${String(month).padStart(2, '0')}-01`,
    date_to: `${year}-${String(month).padStart(2, '0')}-${String(lastDay).padStart(2, '0')}`,
  }
}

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
  if (data && typeof data === 'object') {
    const messages = Object.values(data).flat().filter((value) => typeof value === 'string')
    if (messages.length) return messages.join(' ')
  }
  if (!error.response) return 'Cannot reach the server. Check your connection and try again.'
  return 'Could not save changes. Check the values and try again.'
}

function alertLabel(alert) {
  if (alert === 'exceeded') return 'Exceeded'
  if (alert === 'warning') return 'Near limit'
  return 'On track'
}

export default function BudgetsPage() {
  const [period, setPeriod] = useState(currentPeriod)
  const [budget, setBudget] = useState(null)
  const [categories, setCategories] = useState([])
  const [incomeSources, setIncomeSources] = useState([])
  const [incomes, setIncomes] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  // Monthly budget form state
  const [monthlyAmount, setMonthlyAmount] = useState('')
  const [editingMonthly, setEditingMonthly] = useState(false)
  const [savingMonthly, setSavingMonthly] = useState(false)

  // Category budget form state
  const [catCategory, setCatCategory] = useState('')
  const [catAmount, setCatAmount] = useState('')
  const [editingCategoryId, setEditingCategoryId] = useState(null)
  const [editingCategoryAmount, setEditingCategoryAmount] = useState('')
  const [savingCategory, setSavingCategory] = useState(false)

  // Income entry form state
  const [showIncomeForm, setShowIncomeForm] = useState(false)
  const [incomeForm, setIncomeForm] = useState({
    title: '',
    amount: '',
    source: 'salary',
    income_date: '',
  })
  const [savingIncome, setSavingIncome] = useState(false)

  const categoryLabels = useMemo(
    () => Object.fromEntries(categories.map((item) => [item.value, item.label])),
    [categories],
  )
  const sourceLabels = useMemo(
    () => Object.fromEntries(incomeSources.map((item) => [item.value, item.label])),
    [incomeSources],
  )

  const loadPeriodData = useCallback(async (signal) => {
    const { year, month, date_from, date_to } = monthBounds(period)
    try {
      const [metaRes, budgetsRes, incomesRes] = await Promise.all([
        api.get('categories/', { signal }),
        api.get('budgets/', { params: { year, month }, signal }),
        api.get('incomes/', { params: { date_from, date_to, page_size: 50 }, signal }),
      ])
      const cats = metaRes.data.categories || []
      const sources = metaRes.data.income_sources || []
      setCategories(cats)
      setIncomeSources(sources)

      const foundBudget = budgetsRes.data.results?.[0] || null
      setBudget(foundBudget)
      setMonthlyAmount(foundBudget ? foundBudget.amount : '')
      setEditingMonthly(false)
      setIncomes(incomesRes.data.results || [])
      setIncomeForm((prev) => ({
        ...prev,
        source: prev.source || sources[0]?.value || 'salary',
        income_date: prev.income_date || date_from,
      }))
      setError('')
    } catch (requestError) {
      if (requestError.code !== 'ERR_CANCELED') {
        setError(getErrorMessage(requestError))
      }
    } finally {
      setLoading(false)
    }
  }, [period])

  useEffect(() => {
    const controller = new AbortController()
    const { year, month, date_from, date_to } = monthBounds(period)
    let active = true
    Promise.all([
      api.get('categories/', { signal: controller.signal }),
      api.get('budgets/', { params: { year, month }, signal: controller.signal }),
      api.get('incomes/', { params: { date_from, date_to, page_size: 50 }, signal: controller.signal }),
    ])
      .then(([metaRes, budgetsRes, incomesRes]) => {
        if (!active) return
        const cats = metaRes.data.categories || []
        const sources = metaRes.data.income_sources || []
        setCategories(cats)
        setIncomeSources(sources)

        const foundBudget = budgetsRes.data.results?.[0] || null
        setBudget(foundBudget)
        setMonthlyAmount(foundBudget ? foundBudget.amount : '')
        setEditingMonthly(false)
        setIncomes(incomesRes.data.results || [])
        setIncomeForm((prev) => ({
          ...prev,
          source: prev.source || sources[0]?.value || 'salary',
          income_date: prev.income_date || date_from,
        }))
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

  const availableCategories = useMemo(() => {
    const used = new Set((budget?.category_budgets || []).map((item) => item.category))
    return categories.filter((item) => !used.has(item.value))
  }, [budget, categories])

  const effectiveCatCategory = availableCategories.some((c) => c.value === catCategory)
    ? catCategory
    : (availableCategories[0]?.value || '')

  function handlePeriodChange(event) {
    if (event.target.value) {
      setLoading(true)
      setError('')
      setNotice('')
      setPeriod(event.target.value)
    }
  }

  function notifyUpdated() {
    window.dispatchEvent(new Event('expense-analyzer:budgets-updated'))
  }

  async function handleSaveMonthlyBudget(event) {
    event.preventDefault()
    const { year, month } = monthBounds(period)
    setError('')
    setNotice('')
    setSavingMonthly(true)
    try {
      if (budget) {
        const res = await api.patch(`budgets/${budget.id}/`, { amount: monthlyAmount })
        setBudget(res.data)
        setNotice('Monthly budget updated.')
      } else {
        const res = await api.post('budgets/', { year, month, amount: monthlyAmount })
        setBudget(res.data)
        setNotice('Monthly budget created.')
      }
      setEditingMonthly(false)
      notifyUpdated()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSavingMonthly(false)
    }
  }

  async function handleDeleteMonthlyBudget() {
    if (!budget || !window.confirm('Delete this monthly budget and its category limits?')) return
    setError('')
    setNotice('')
    try {
      await api.delete(`budgets/${budget.id}/`)
      setBudget(null)
      setMonthlyAmount('')
      setNotice('Monthly budget deleted.')
      notifyUpdated()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function handleAddCategoryBudget(event) {
    event.preventDefault()
    if (!budget || !effectiveCatCategory) return
    setError('')
    setNotice('')
    setSavingCategory(true)
    try {
      await api.post(`budgets/${budget.id}/categories/`, {
        category: effectiveCatCategory,
        amount: catAmount,
      })
      setCatAmount('')
      setNotice('Category budget added.')
      await loadPeriodData()
      notifyUpdated()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSavingCategory(false)
    }
  }

  async function handleUpdateCategoryBudget(catBudgetId) {
    if (!budget) return
    setError('')
    setNotice('')
    setSavingCategory(true)
    try {
      await api.patch(`budgets/${budget.id}/categories/${catBudgetId}/`, {
        amount: editingCategoryAmount,
      })
      setEditingCategoryId(null)
      setNotice('Category limit updated.')
      await loadPeriodData()
      notifyUpdated()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSavingCategory(false)
    }
  }

  async function handleDeleteCategoryBudget(catBudget) {
    if (!budget) return
    setError('')
    setNotice('')
    try {
      await api.delete(`budgets/${budget.id}/categories/${catBudget.id}/`)
      setNotice('Category budget removed.')
      await loadPeriodData()
      notifyUpdated()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  async function handleCreateIncome(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    setSavingIncome(true)
    try {
      await api.post('incomes/', incomeForm)
      setIncomeForm((prev) => ({ ...prev, title: '', amount: '' }))
      setShowIncomeForm(false)
      setNotice('Income entry recorded.')
      await loadPeriodData()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSavingIncome(false)
    }
  }

  async function handleDeleteIncome(entry) {
    if (!window.confirm(`Delete income "${entry.title}"?`)) return
    setError('')
    setNotice('')
    try {
      await api.delete(`incomes/${entry.id}/`)
      setNotice('Income entry deleted.')
      await loadPeriodData()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  const totalIncome = useMemo(
    () => incomes.reduce((sum, item) => sum + Number(item.amount || 0), 0),
    [incomes],
  )

  return (
    <div className="atelier-page">
      <header className="folio-header">
        <div>
          <span className="mono-tag">05 / Budget Architecture</span>
          <h1>
            Budgets & <em>income.</em>
          </h1>
          <p className="folio-subtitle">Define monthly limits, track category thresholds, and record monthly income.</p>
        </div>
        <label className="period-control">
          <span>Month</span>
          <input
            aria-label="Budget month"
            onChange={handlePeriodChange}
            type="month"
            value={period}
          />
        </label>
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

      {loading && !categories.length ? (
        <div className="journal-loading" role="status">
          <LoaderCircle aria-hidden="true" className="spin" size={18} strokeWidth={1.75} />
          <span>Loading budgets and income…</span>
        </div>
      ) : (
        <div className="budgets-stage">
          {/* Left Column: Monthly Budget + Category Budgets */}
          <section className="budgets-main">
            <div className="budget-hero-card">
              <div className="budget-hero-head">
                <div>
                  <span className="mono-tag">Monthly Cap</span>
                  <h2>{budget ? formatCurrency(budget.amount) : 'No monthly budget set'}</h2>
                </div>
                {budget && (
                  <div className="budget-hero-controls">
                    <span className={`alert-pill alert-pill--${budget.summary.alert}`}>
                      {alertLabel(budget.summary.alert)} · {budget.summary.utilization_percent}%
                    </span>
                    <button
                      aria-label="Edit monthly budget"
                      className="icon-button"
                      onClick={() => setEditingMonthly((open) => !open)}
                      type="button"
                    >
                      <Pencil size={15} strokeWidth={1.75} />
                    </button>
                    <button
                      aria-label="Delete monthly budget"
                      className="icon-button icon-button--danger"
                      onClick={handleDeleteMonthlyBudget}
                      type="button"
                    >
                      <Trash2 size={15} strokeWidth={1.75} />
                    </button>
                  </div>
                )}
              </div>

              {budget && !editingMonthly ? (
                <div className="budget-progress-block">
                  <div aria-hidden="true" className="ruler-track">
                    <span
                      className={`ruler-fill${budget.summary.alert !== 'on_track' ? ' is-alert' : ''}`}
                      style={{ width: `${Math.min(100, Number(budget.summary.utilization_percent))}%` }}
                    />
                  </div>
                  <div className="budget-stats-inline">
                    <span>Spent: <strong>{formatCurrency(budget.summary.spent)}</strong></span>
                    <span>Remaining: <strong>{formatCurrency(budget.summary.remaining)}</strong></span>
                  </div>
                </div>
              ) : (
                <form className="inline-budget-form" onSubmit={handleSaveMonthlyBudget}>
                  <div className="pill-input pill-input--compact">
                    <span aria-hidden="true" className="pill-input-icon">
                      <Wallet size={15} strokeWidth={1.75} />
                    </span>
                    <input
                      aria-label="Monthly budget amount"
                      min="1"
                      onChange={(event) => setMonthlyAmount(event.target.value)}
                      placeholder="Enter monthly budget (INR)"
                      required
                      step="0.01"
                      type="number"
                      value={monthlyAmount}
                    />
                  </div>
                  <button className="button button--pill" disabled={savingMonthly} type="submit">
                    {savingMonthly ? 'Saving…' : budget ? 'Update' : 'Set monthly budget'}
                  </button>
                  {budget && (
                    <button
                      className="ribbon-reset"
                      onClick={() => setEditingMonthly(false)}
                      type="button"
                    >
                      Cancel
                    </button>
                  )}
                </form>
              )}
            </div>

            <div className="category-budgets-block">
              <header className="section-rule-header">
                <div>
                  <span className="mono-tag">Category Limits</span>
                  <h2>Allocated categories</h2>
                </div>
                <span className="mono-meta">{budget?.category_budgets?.length || 0} configured</span>
              </header>

              {!budget ? (
                <p className="editorial-empty">Set a monthly budget above to allocate limits to individual categories.</p>
              ) : (
                <>
                  {availableCategories.length > 0 && (
                    <form className="category-add-row" onSubmit={handleAddCategoryBudget}>
                      <select
                        aria-label="Category"
                        onChange={(event) => setCatCategory(event.target.value)}
                        value={effectiveCatCategory}
                      >
                        {availableCategories.map((item) => (
                          <option key={item.value} value={item.value}>{item.label}</option>
                        ))}
                      </select>
                      <input
                        aria-label="Category budget amount"
                        min="1"
                        onChange={(event) => setCatAmount(event.target.value)}
                        placeholder="Limit (INR)"
                        required
                        step="0.01"
                        type="number"
                        value={catAmount}
                      />
                      <button className="button button--pill" disabled={savingCategory} type="submit">
                        <CirclePlus aria-hidden="true" size={15} strokeWidth={1.75} />
                        <span>Add limit</span>
                      </button>
                    </form>
                  )}

                  {budget.category_budgets.length === 0 ? (
                    <p className="editorial-empty">No category limits set for this month yet.</p>
                  ) : (
                    <ul className="category-budget-list">
                      {budget.category_budgets.map((item) => {
                        const pct = Math.min(100, Number(item.summary.utilization_percent))
                        const isEditing = editingCategoryId === item.id
                        return (
                          <li className="category-budget-row" key={item.id}>
                            <div className="cat-budget-top">
                              <div className="cat-budget-title">
                                <strong>{categoryLabels[item.category] || item.category}</strong>
                                <span className={`alert-pill alert-pill--${item.summary.alert}`}>
                                  {item.summary.utilization_percent}%
                                </span>
                              </div>
                              <div className="cat-budget-actions">
                                {isEditing ? (
                                  <div className="cat-edit-inline">
                                    <input
                                      aria-label="Edit limit"
                                      min="1"
                                      onChange={(event) => setEditingCategoryAmount(event.target.value)}
                                      step="0.01"
                                      type="number"
                                      value={editingCategoryAmount}
                                    />
                                    <button
                                      className="ribbon-reset"
                                      disabled={savingCategory}
                                      onClick={() => handleUpdateCategoryBudget(item.id)}
                                      type="button"
                                    >
                                      Save
                                    </button>
                                    <button
                                      className="ribbon-reset"
                                      onClick={() => setEditingCategoryId(null)}
                                      type="button"
                                    >
                                      Cancel
                                    </button>
                                  </div>
                                ) : (
                                  <>
                                    <span className="cat-budget-figures">
                                      {formatCurrency(item.summary.spent)} / {formatCurrency(item.amount)}
                                    </span>
                                    <button
                                      aria-label={`Edit ${categoryLabels[item.category] || item.category}`}
                                      className="icon-button"
                                      onClick={() => {
                                        setEditingCategoryId(item.id)
                                        setEditingCategoryAmount(item.amount)
                                      }}
                                      type="button"
                                    >
                                      <Pencil size={14} strokeWidth={1.75} />
                                    </button>
                                    <button
                                      aria-label={`Delete ${categoryLabels[item.category] || item.category}`}
                                      className="icon-button icon-button--danger"
                                      onClick={() => handleDeleteCategoryBudget(item)}
                                      type="button"
                                    >
                                      <Trash2 size={14} strokeWidth={1.75} />
                                    </button>
                                  </>
                                )}
                              </div>
                            </div>
                            <div aria-hidden="true" className="allocation-bar-track">
                              <span
                                className="allocation-bar-fill"
                                style={{
                                  backgroundColor: item.summary.alert === 'exceeded'
                                    ? '#A32C2C'
                                    : item.summary.alert === 'warning'
                                      ? '#B54D35'
                                      : '#471921',
                                  width: `${Math.max(pct, 2)}%`,
                                }}
                              />
                            </div>
                          </li>
                        )
                      })}
                    </ul>
                  )}
                </>
              )}
            </div>
          </section>

          {/* Right Column: Monthly Income Ledger */}
          <aside className="income-column">
            <header className="section-rule-header">
              <div>
                <span className="mono-tag">Monthly Income</span>
                <h2>{formatCurrency(totalIncome)}</h2>
              </div>
              <button
                className="button button--pill button--outline"
                onClick={() => setShowIncomeForm((open) => !open)}
                type="button"
              >
                <CirclePlus aria-hidden="true" size={15} strokeWidth={1.75} />
                <span>{showIncomeForm ? 'Close' : 'Log income'}</span>
              </button>
            </header>

            {showIncomeForm && (
              <form className="income-form-box" onSubmit={handleCreateIncome}>
                <div className="field">
                  <label htmlFor="income-title">Source title</label>
                  <input
                    id="income-title"
                    onChange={(event) => setIncomeForm((p) => ({ ...p, title: event.target.value }))}
                    placeholder="e.g. Monthly salary"
                    required
                    value={incomeForm.title}
                  />
                </div>
                <div className="form-grid">
                  <div className="field">
                    <label htmlFor="income-amount">Amount (INR)</label>
                    <input
                      id="income-amount"
                      min="0.01"
                      onChange={(event) => setIncomeForm((p) => ({ ...p, amount: event.target.value }))}
                      placeholder="0.00"
                      required
                      step="0.01"
                      type="number"
                      value={incomeForm.amount}
                    />
                  </div>
                  <div className="field">
                    <label htmlFor="income-date">Date</label>
                    <input
                      id="income-date"
                      onChange={(event) => setIncomeForm((p) => ({ ...p, income_date: event.target.value }))}
                      required
                      type="date"
                      value={incomeForm.income_date}
                    />
                  </div>
                </div>
                <div className="field">
                  <label htmlFor="income-source">Category</label>
                  <select
                    id="income-source"
                    onChange={(event) => setIncomeForm((p) => ({ ...p, source: event.target.value }))}
                    value={incomeForm.source}
                  >
                    {incomeSources.map((src) => (
                      <option key={src.value} value={src.value}>{src.label}</option>
                    ))}
                  </select>
                </div>
                <button className="button button--pill button--wide" disabled={savingIncome} type="submit">
                  {savingIncome ? 'Recording…' : 'Save income entry'}
                </button>
              </form>
            )}

            {incomes.length === 0 ? (
              <p className="editorial-empty">
                No dated income entries recorded for this month. Profile monthly income serves as fallback.
              </p>
            ) : (
              <ul className="entries-stream">
                {incomes.map((entry) => (
                  <li className="entry-row" key={entry.id}>
                    <div className="entry-main">
                      <strong>{entry.title}</strong>
                      <span className="entry-subline">
                        {entry.income_date} · {sourceLabels[entry.source] || entry.source}
                      </span>
                    </div>
                    <div className="income-row-right">
                      <strong className="entry-amount">+{formatCurrency(entry.amount)}</strong>
                      <button
                        aria-label={`Delete ${entry.title}`}
                        className="icon-button icon-button--danger"
                        onClick={() => handleDeleteIncome(entry)}
                        type="button"
                      >
                        <Trash2 size={14} strokeWidth={1.75} />
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </aside>
        </div>
      )}
    </div>
  )
}
