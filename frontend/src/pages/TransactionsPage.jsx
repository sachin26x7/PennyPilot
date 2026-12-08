import {
  AlertCircle,
  ArrowDownUp,
  ArrowLeft,
  Camera,
  ChevronLeft,
  ChevronRight,
  CirclePlus,
  FileSpreadsheet,
  LoaderCircle,
  Pencil,
  ReceiptText,
  Search,
  Trash2,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import ExpenseFormModal from '../components/ExpenseFormModal'
import { triggerBlobDownload } from '../utils/download'

const EMPTY_FILTERS = {
  category: '',
  payment_method: '',
  date_from: '',
  date_to: '',
  ordering: '-date',
}

function formatCurrency(value) {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  }).format(Number(value))
}

function formatDate(value) {
  const [year, month, day] = value.split('-').map(Number)
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(new Date(year, month - 1, day))
}

function getErrorMessage(error) {
  const data = error.response?.data
  if (data && typeof data === 'object') {
    const messages = Object.values(data).flat().filter((value) => typeof value === 'string')
    if (messages.length) return messages.join(' ')
  }
  if (!error.response) return 'Cannot reach the server. Check your connection and try again.'
  return 'Transactions could not be loaded. Please try again.'
}

export default function TransactionsPage() {
  const [search, setSearch] = useState('')
  const [filters, setFilters] = useState(EMPTY_FILTERS)
  const [page, setPage] = useState(1)
  const [reloadKey, setReloadKey] = useState(0)
  const [data, setData] = useState({ count: 0, next: null, previous: null, results: [] })
  const [categories, setCategories] = useState([])
  const [paymentMethods, setPaymentMethods] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [categoryError, setCategoryError] = useState('')
  const [exportingCsv, setExportingCsv] = useState(false)
  const [dialog, setDialog] = useState(null)

  const categoryLabels = useMemo(
    () => Object.fromEntries(categories.map((item) => [item.value, item.label])),
    [categories],
  )
  const paymentLabels = useMemo(
    () => Object.fromEntries(paymentMethods.map((item) => [item.value, item.label])),
    [paymentMethods],
  )

  useEffect(() => {
    let active = true
    api.get('categories/')
      .then(({ data: result }) => {
        if (active) {
          setCategories(result.categories)
          setPaymentMethods(result.payment_methods)
          setCategoryError('')
        }
      })
      .catch((requestError) => {
        if (active) setCategoryError(getErrorMessage(requestError))
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    const timer = window.setTimeout(async () => {
      setLoading(true)
      setError('')
      const params = { ...filters, page }
      if (search.trim()) params.search = search.trim()
      Object.keys(params).forEach((key) => {
        if (params[key] === '') delete params[key]
      })

      try {
        const response = await api.get('expenses/', {
          params,
          signal: controller.signal,
        })
        if (active) setData(response.data)
      } catch (requestError) {
        if (active && requestError.code !== 'ERR_CANCELED') {
          setError(getErrorMessage(requestError))
        }
      } finally {
        if (active) setLoading(false)
      }
    }, search ? 250 : 0)

    return () => {
      active = false
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [filters, page, reloadKey, search])

  function updateFilter(event) {
    const { name, value } = event.target
    setFilters((current) => ({ ...current, [name]: value }))
    setPage(1)
  }

  function clearFilters() {
    setSearch('')
    setFilters(EMPTY_FILTERS)
    setPage(1)
  }

  function afterSave() {
    setDialog(null)
    setPage(1)
    setReloadKey((key) => key + 1)
    window.dispatchEvent(new Event('expense-analyzer:budgets-updated'))
  }

  async function handleExportCsv() {
    setExportingCsv(true)
    setError('')
    const params = { ...filters }
    if (search.trim()) params.search = search.trim()
    Object.keys(params).forEach((key) => {
      if (params[key] === '' || key === 'ordering') delete params[key]
    })
    try {
      const response = await api.get('reports/export/csv/', {
        params,
        responseType: 'blob',
      })
      triggerBlobDownload(response.data, 'monevia-expenses.csv')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setExportingCsv(false)
    }
  }

  async function deleteExpense(expense) {
    if (!window.confirm(`Delete "${expense.title}"? This cannot be undone.`)) return
    setError('')
    try {
      await api.delete(`expenses/${expense.id}/`)
      if (data.results.length === 1 && page > 1) setPage((current) => current - 1)
      else setReloadKey((key) => key + 1)
      window.dispatchEvent(new Event('expense-analyzer:budgets-updated'))
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    }
  }

  const pageCount = Math.max(1, Math.ceil(data.count / 25))
  const hasActiveFilters = Boolean(
    search || filters.category || filters.payment_method || filters.date_from || filters.date_to,
  )

  return (
    <div className="atelier-page">
      <header className="folio-header">
        <div>
          <span className="mono-tag">02 / Activity Ledger</span>
          <h1>
            Financial <em>ledger.</em>
          </h1>
          <p className="folio-subtitle">Search, filter, and maintain your recorded expenses.</p>
        </div>
        <div className="folio-header-actions">
          <button
            className="button button--outline button--pill button--compact"
            disabled={exportingCsv}
            onClick={handleExportCsv}
            type="button"
          >
            {exportingCsv ? (
              <LoaderCircle aria-hidden="true" className="spin" size={14} strokeWidth={1.75} />
            ) : (
              <FileSpreadsheet aria-hidden="true" size={15} strokeWidth={1.75} />
            )}
            <span>Export CSV</span>
          </button>
          <button
            className="button button--outline button--pill button--compact"
            disabled={!categories.length || !paymentMethods.length}
            onClick={() => setDialog({ mode: 'create', scan: true })}
            type="button"
          >
            <Camera aria-hidden="true" size={15} strokeWidth={1.75} />
            <span>Scan receipt</span>
          </button>
          <button
            className="button button--pill"
            disabled={!categories.length || !paymentMethods.length}
            onClick={() => setDialog({ mode: 'create' })}
            type="button"
          >
            <CirclePlus aria-hidden="true" size={16} strokeWidth={1.75} />
            <span>Add transaction</span>
          </button>
        </div>
      </header>

      <section aria-label="Transaction filters" className="ledger-console">
        <div className="pill-input pill-input--search">
          <span aria-hidden="true" className="pill-input-icon">
            <Search size={16} strokeWidth={1.75} />
          </span>
          <input
            aria-label="Search transactions"
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search by title, merchant, or description…"
            type="search"
            value={search}
          />
        </div>
        <div className="ledger-filters">
          <label className="ribbon-field">
            <span>Category</span>
            <select name="category" onChange={updateFilter} value={filters.category}>
              <option value="">All categories</option>
              {categories.map((category) => (
                <option key={category.value} value={category.value}>{category.label}</option>
              ))}
            </select>
          </label>
          <label className="ribbon-field">
            <span>Payment</span>
            <select name="payment_method" onChange={updateFilter} value={filters.payment_method}>
              <option value="">All methods</option>
              {paymentMethods.map((method) => (
                <option key={method.value} value={method.value}>{method.label}</option>
              ))}
            </select>
          </label>
          <label className="ribbon-field">
            <span>From</span>
            <input aria-label="Date from" name="date_from" onChange={updateFilter} type="date" value={filters.date_from} />
          </label>
          <label className="ribbon-field">
            <span>To</span>
            <input aria-label="Date to" name="date_to" onChange={updateFilter} type="date" value={filters.date_to} />
          </label>
          <label className="ribbon-field ribbon-field--sort">
            <span>
              <ArrowDownUp aria-hidden="true" size={12} strokeWidth={1.75} />
              Sort
            </span>
            <select name="ordering" onChange={updateFilter} value={filters.ordering}>
              <option value="-date">Newest date</option>
              <option value="date">Oldest date</option>
              <option value="-amount">Highest amount</option>
              <option value="amount">Lowest amount</option>
            </select>
          </label>
          <button className="ribbon-reset" onClick={clearFilters} type="button">
            Clear filters
          </button>
        </div>
      </section>

      {(error || categoryError) && (
        <div className="form-error journal-alert" role="alert">
          <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
          <span>{error || categoryError}</span>
        </div>
      )}

      <section aria-label="Transactions" className="ledger-sheet">
        <header className="ledger-sheet-header">
          <div className="ledger-sheet-meta">
            <h2>All entries</h2>
            <span className="mono-count">
              {data.count} {data.count === 1 ? 'record' : 'records'}
            </span>
          </div>
          <Link className="editorial-link" to="/app">
            <ArrowLeft aria-hidden="true" size={14} strokeWidth={1.75} />
            <span>Back to overview</span>
          </Link>
        </header>

        {loading ? (
          <div className="journal-loading" role="status">
            <LoaderCircle aria-hidden="true" className="spin" size={18} strokeWidth={1.75} />
            <span>Loading ledger entries…</span>
          </div>
        ) : data.results.length === 0 ? (
          <div className="ledger-empty">
            <span aria-hidden="true" className="ledger-empty-icon">
              <ReceiptText size={20} strokeWidth={1.75} />
            </span>
            <h3>{hasActiveFilters ? 'No matching transactions' : 'No transactions yet'}</h3>
            <p>
              {hasActiveFilters
                ? 'Try adjusting your search query or clearing active filters.'
                : 'Record an expense to begin building your spending history.'}
            </p>
            {data.count === 0 && !hasActiveFilters && (
              <button
                className="button button--pill"
                disabled={!categories.length || !paymentMethods.length}
                onClick={() => setDialog({ mode: 'create' })}
                type="button"
              >
                <CirclePlus aria-hidden="true" size={16} strokeWidth={1.75} />
                <span>Add your first transaction</span>
              </button>
            )}
          </div>
        ) : (
          <>
            <div className="table-scroll">
              <table className="ledger-table">
                <thead>
                  <tr>
                    <th scope="col">Date</th>
                    <th scope="col">Transaction</th>
                    <th scope="col">Category</th>
                    <th scope="col">Payment</th>
                    <th className="ledger-num" scope="col">Amount</th>
                    <th scope="col"><span className="sr-only">Actions</span></th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((expense) => (
                    <tr key={expense.id}>
                      <td className="ledger-date">{formatDate(expense.expense_date)}</td>
                      <td>
                        <strong className="ledger-title">{expense.title}</strong>
                        {expense.merchant_name && (
                          <span className="ledger-subtitle">{expense.merchant_name}</span>
                        )}
                      </td>
                      <td>
                        <span className="ledger-tag">
                          {categoryLabels[expense.category] || expense.category}
                        </span>
                      </td>
                      <td className="ledger-payment">
                        {paymentLabels[expense.payment_method] || expense.payment_method}
                      </td>
                      <td className="ledger-num ledger-amount">{formatCurrency(expense.amount)}</td>
                      <td>
                        <div className="ledger-actions">
                          <button
                            aria-label={`Edit ${expense.title}`}
                            className="icon-button"
                            onClick={() => setDialog({ mode: 'edit', expense })}
                            type="button"
                          >
                            <Pencil aria-hidden="true" size={15} strokeWidth={1.75} />
                          </button>
                          <button
                            aria-label={`Delete ${expense.title}`}
                            className="icon-button icon-button--danger"
                            onClick={() => deleteExpense(expense)}
                            type="button"
                          >
                            <Trash2 aria-hidden="true" size={15} strokeWidth={1.75} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <footer className="ledger-pagination">
              <span className="mono-meta">Page {page} of {pageCount}</span>
              <div className="ledger-pagination-controls">
                <button
                  aria-label="Previous page"
                  className="icon-button"
                  disabled={!data.previous || loading}
                  onClick={() => setPage((current) => current - 1)}
                  type="button"
                >
                  <ChevronLeft aria-hidden="true" size={16} strokeWidth={1.75} />
                </button>
                <button
                  aria-label="Next page"
                  className="icon-button"
                  disabled={!data.next || loading}
                  onClick={() => setPage((current) => current + 1)}
                  type="button"
                >
                  <ChevronRight aria-hidden="true" size={16} strokeWidth={1.75} />
                </button>
              </div>
            </footer>
          </>
        )}
      </section>

      {dialog && (
        <ExpenseFormModal
          categories={categories}
          expense={dialog.expense}
          initialScanOpen={Boolean(dialog.scan)}
          onClose={() => setDialog(null)}
          onSaved={afterSave}
          paymentMethods={paymentMethods}
        />
      )}
    </div>
  )
}
