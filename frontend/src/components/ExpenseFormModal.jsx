import { AlertCircle, Camera, LoaderCircle, Sparkles, Upload, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api/client'

function localDateValue() {
  const today = new Date()
  const month = String(today.getMonth() + 1).padStart(2, '0')
  const day = String(today.getDate()).padStart(2, '0')
  return `${today.getFullYear()}-${month}-${day}`
}

function getErrorMessage(error) {
  const data = error.response?.data
  if (data && typeof data === 'object') {
    const messages = Object.values(data).flat().filter((value) => typeof value === 'string')
    if (messages.length) return messages.join(' ')
  }
  if (!error.response) return 'Cannot reach the server. Check your connection and try again.'
  return 'The transaction could not be saved. Check the fields and try again.'
}

export default function ExpenseFormModal({
  expense,
  categories,
  paymentMethods,
  initialScanOpen = false,
  onClose,
  onSaved,
}) {
  const [form, setForm] = useState(() => ({
    title: expense?.title || '',
    amount: expense?.amount || '',
    category: expense?.category || categories[0]?.value || '',
    expense_date: expense?.expense_date || localDateValue(),
    payment_method: expense?.payment_method || paymentMethods[0]?.value || '',
    description: expense?.description || '',
    merchant_name: expense?.merchant_name || '',
  }))
  const [categoryTouched, setCategoryTouched] = useState(Boolean(expense))
  const [autoSuggestion, setAutoSuggestion] = useState(null)
  const [scanOpen, setScanOpen] = useState(initialScanOpen)
  const [receiptText, setReceiptText] = useState('')
  const [receiptFile, setReceiptFile] = useState(null)
  const [scanning, setScanning] = useState(false)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    function handleKeyDown(event) {
      if (event.key === 'Escape' && !saving) onClose()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onClose, saving])

  useEffect(() => {
    if (expense || categoryTouched) return undefined
    const titleVal = form.title.trim()
    const merchantVal = form.merchant_name.trim()
    if (titleVal.length < 3 && merchantVal.length < 3) return undefined

    let active = true
    const timer = window.setTimeout(() => {
      api.post('expenses/suggest-category/', {
        title: titleVal,
        merchant_name: merchantVal,
        description: form.description.trim(),
      })
        .then((res) => {
          if (!active) return
          const data = res.data
          if (data?.suggested_category && data.confidence >= 0.45) {
            setAutoSuggestion(data)
            setForm((current) => ({ ...current, category: data.suggested_category }))
          }
        })
        .catch(() => {})
    }, 380)

    return () => {
      active = false
      window.clearTimeout(timer)
    }
  }, [expense, categoryTouched, form.title, form.merchant_name, form.description])

  function updateField(event) {
    const { name, value } = event.target
    if (name === 'category') {
      setCategoryTouched(true)
      setAutoSuggestion(null)
    }
    setForm((current) => ({ ...current, [name]: value }))
  }

  async function handleSuggestNow() {
    setError('')
    try {
      const res = await api.post('expenses/suggest-category/', {
        title: form.title,
        merchant_name: form.merchant_name,
        description: form.description,
      })
      if (res.data?.suggested_category) {
        setAutoSuggestion(res.data)
        setForm((current) => ({ ...current, category: res.data.suggested_category }))
      }
    } catch {
      // Ignore transient suggestion failure
    }
  }

  async function handleReceiptScan() {
    setError('')
    if (!receiptFile && !receiptText.trim()) {
      setError('Upload a receipt image/text file or paste receipt/UPI text.')
      return
    }
    setScanning(true)
    try {
      let response
      if (receiptFile) {
        const body = new FormData()
        body.append('file', receiptFile)
        response = await api.post('expenses/ocr-receipt/', body, {
          headers: { 'Content-Type': 'multipart/form-data' },
        })
      } else {
        response = await api.post('expenses/ocr-receipt/', {
          receipt_text: receiptText,
        })
      }
      const parsed = response.data
      setForm((current) => ({
        ...current,
        title: parsed.title || current.title,
        merchant_name: parsed.merchant_name || current.merchant_name,
        amount: parsed.amount || current.amount,
        expense_date: parsed.expense_date || current.expense_date,
        category: parsed.category || current.category,
        payment_method: parsed.payment_method || current.payment_method,
        description: parsed.description || current.description,
      }))
      setCategoryTouched(true)
      setScanOpen(false)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setScanning(false)
    }
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSaving(true)
    try {
      if (expense) {
        await api.patch(`expenses/${expense.id}/`, form)
      } else {
        await api.post('expenses/', form)
      }
      onSaved()
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }

  function handleBackdropClick(event) {
    if (event.target === event.currentTarget && !saving) onClose()
  }

  return (
    <div className="modal-backdrop" onMouseDown={handleBackdropClick}>
      <section
        aria-labelledby="expense-dialog-title"
        aria-modal="true"
        className="dialog-card"
        role="dialog"
      >
        <header className="dialog-header">
          <div>
            <span className="mono-tag">{expense ? 'Edit entry' : 'New ledger entry'}</span>
            <h2 id="expense-dialog-title">{expense ? 'Edit transaction' : 'Record transaction'}</h2>
          </div>
          <button
            aria-label="Close dialog"
            className="icon-button"
            disabled={saving}
            onClick={onClose}
            type="button"
          >
            <X aria-hidden="true" size={18} strokeWidth={1.75} />
          </button>
        </header>

        <form className="dialog-form" onSubmit={handleSubmit}>
          {error && (
            <div className="form-error" role="alert">
              <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
              <span>{error}</span>
            </div>
          )}

          {!expense && (
            <div className="receipt-drawer">
              <div className="receipt-drawer-head">
                <button
                  className="inline-text-action receipt-toggle"
                  onClick={() => setScanOpen((prev) => !prev)}
                  type="button"
                >
                  <Camera aria-hidden="true" size={14} strokeWidth={1.75} />
                  <span>{scanOpen ? 'Hide receipt scanner' : 'Scan receipt image or paste UPI alert'}</span>
                </button>
              </div>
              {scanOpen && (
                <div className="receipt-scan-body">
                  <div className="receipt-upload-row">
                    <label className="button button--outline button--pill button--xs receipt-file-btn">
                      <Upload aria-hidden="true" size={13} />
                      <span>{receiptFile ? receiptFile.name : 'Choose receipt image / .txt'}</span>
                      <input
                        accept="image/jpeg,image/png,image/webp,application/pdf,.txt,text/plain"
                        className="sr-only"
                        onChange={(e) => setReceiptFile(e.target.files?.[0] || null)}
                        type="file"
                      />
                    </label>
                    {receiptFile && (
                      <button
                        className="inline-text-action"
                        onClick={() => setReceiptFile(null)}
                        type="button"
                      >
                        Clear file
                      </button>
                    )}
                  </div>
                  <textarea
                    aria-label="Paste receipt or UPI SMS text"
                    onChange={(e) => setReceiptText(e.target.value)}
                    placeholder="Or paste receipt / UPI SMS text (e.g. Paid INR 480.00 to Swiggy via UPI on 2026-12-08)…"
                    rows="2"
                    value={receiptText}
                  />
                  <button
                    className="button button--pill button--xs"
                    disabled={scanning}
                    onClick={handleReceiptScan}
                    type="button"
                  >
                    {scanning && <LoaderCircle aria-hidden="true" className="spin" size={13} />}
                    <span>{scanning ? 'Extracting…' : 'Extract fields'}</span>
                  </button>
                </div>
              )}
            </div>
          )}
          <div className="field">
            <label htmlFor="expense-title">Title</label>
            <input
              autoFocus
              id="expense-title"
              maxLength="160"
              name="title"
              onChange={updateField}
              placeholder="e.g. Weekly groceries"
              required
              value={form.title}
            />
          </div>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="expense-amount">Amount (INR)</label>
              <input
                id="expense-amount"
                min="0.01"
                name="amount"
                onChange={updateField}
                placeholder="0.00"
                required
                step="0.01"
                type="number"
                value={form.amount}
              />
            </div>
            <div className="field">
              <label htmlFor="expense-date">Date</label>
              <input
                id="expense-date"
                name="expense_date"
                onChange={updateField}
                required
                type="date"
                value={form.expense_date}
              />
            </div>
          </div>
          <div className="form-grid">
            <div className="field">
              <div className="label-row">
                <label htmlFor="expense-category">Category</label>
                <button
                  className="inline-text-action inline-text-action--xs"
                  onClick={handleSuggestNow}
                  type="button"
                >
                  <Sparkles aria-hidden="true" size={11} />
                  <span>Auto-suggest</span>
                </button>
              </div>
              <select id="expense-category" name="category" onChange={updateField} required value={form.category}>
                {categories.map((category) => (
                  <option key={category.value} value={category.value}>{category.label}</option>
                ))}
              </select>
              {autoSuggestion && (
                <small className="auto-cat-hint">
                  Auto-selected {autoSuggestion.label} ({Math.round(autoSuggestion.confidence * 100)}%)
                </small>
              )}
            </div>
            <div className="field">
              <label htmlFor="expense-payment">Payment method</label>
              <select
                id="expense-payment"
                name="payment_method"
                onChange={updateField}
                required
                value={form.payment_method}
              >
                {paymentMethods.map((method) => (
                  <option key={method.value} value={method.value}>{method.label}</option>
                ))}
              </select>
            </div>
          </div>
          <div className="field">
            <label htmlFor="expense-merchant">
              Merchant <span className="field-hint">(optional)</span>
            </label>
            <input
              id="expense-merchant"
              maxLength="160"
              name="merchant_name"
              onChange={updateField}
              placeholder="e.g. Fresh Market"
              value={form.merchant_name}
            />
          </div>
          <div className="field">
            <label htmlFor="expense-description">
              Description <span className="field-hint">(optional)</span>
            </label>
            <textarea
              id="expense-description"
              name="description"
              onChange={updateField}
              placeholder="Add any helpful notes…"
              rows="3"
              value={form.description}
            />
          </div>
          <footer className="dialog-actions">
            <button className="button button--pill button--outline" disabled={saving} onClick={onClose} type="button">
              Cancel
            </button>
            <button
              className="button button--pill"
              disabled={saving || !categories.length || !paymentMethods.length}
              type="submit"
            >
              {saving && <LoaderCircle aria-hidden="true" className="spin" size={16} strokeWidth={1.85} />}
              <span>{saving ? 'Saving…' : expense ? 'Save changes' : 'Add transaction'}</span>
            </button>
          </footer>
        </form>
      </section>
    </div>
  )
}
