import { AlertCircle, Check, LoaderCircle, Mail, User, Wallet } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api/client'
import { useAuth } from '../auth/useAuth'

function getErrorMessage(error) {
  const data = error.response?.data
  if (data && typeof data === 'object') {
    const messages = Object.values(data).flat().filter((value) => typeof value === 'string')
    if (messages.length) return messages.join(' ')
  }
  if (!error.response) return 'Cannot reach the server. Check your connection and try again.'
  return 'Your profile could not be saved. Check the fields and try again.'
}

function initials(account) {
  const user = account?.user
  const first = user?.first_name?.trim().charAt(0)
  const last = user?.last_name?.trim().charAt(0)
  return `${first || user?.username?.charAt(0) || 'U'}${last || ''}`.toUpperCase()
}

export default function ProfilePage() {
  const { account, updateAccount } = useAuth()
  const [form, setForm] = useState(() => ({
    first_name: account.user.first_name || '',
    last_name: account.user.last_name || '',
    email: account.user.email || '',
    monthly_income: account.profile.monthly_income ?? '',
  }))
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  const displayName =
    [account.user.first_name, account.user.last_name].filter(Boolean).join(' ') ||
    account.user.username

  function updateField(event) {
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }))
    setSaved(false)
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSaved(false)
    setSubmitting(true)
    try {
      const response = await api.patch('auth/me/', {
        first_name: form.first_name.trim(),
        last_name: form.last_name.trim(),
        email: form.email.trim(),
        monthly_income: form.monthly_income === '' ? null : form.monthly_income,
      })
      updateAccount(response.data)
      setSaved(true)
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="atelier-page">
      <header className="folio-header">
        <div>
          <span className="mono-tag">03 / Account & Preferences</span>
          <h1>
            Profile & <em>settings.</em>
          </h1>
          <p className="folio-subtitle">Manage your personal identity and monthly income context.</p>
        </div>
      </header>

      <section aria-labelledby="profile-details-title" className="profile-atelier">
        <div className="profile-crown">
          <div className="profile-crown-identity">
            <span aria-hidden="true" className="profile-avatar-lg">{initials(account)}</span>
            <div>
              <h2 id="profile-details-title">{displayName}</h2>
              <p>@{account.user.username}</p>
            </div>
          </div>
          <div className="profile-crown-tags">
            <span className="crown-pill">{account.profile.currency} Ledger</span>
            <span className="crown-pill">Private Account</span>
          </div>
        </div>

        <form className="profile-sheet" onSubmit={handleSubmit}>
          {error && (
            <div className="form-error" role="alert">
              <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
              <span>{error}</span>
            </div>
          )}
          {saved && (
            <div className="settings-success" role="status">
              <Check aria-hidden="true" size={16} strokeWidth={1.85} />
              <span>Your profile has been saved.</span>
            </div>
          )}

          <div className="profile-section">
            <span className="mono-tag">Personal identity</span>
            <div className="form-grid form-grid--3">
              <div className="field">
                <label htmlFor="profile-first-name">First name</label>
                <div className="pill-input">
                  <span aria-hidden="true" className="pill-input-icon">
                    <User size={15} strokeWidth={1.75} />
                  </span>
                  <input
                    autoComplete="given-name"
                    id="profile-first-name"
                    name="first_name"
                    onChange={updateField}
                    value={form.first_name}
                  />
                </div>
              </div>
              <div className="field">
                <label htmlFor="profile-last-name">Last name</label>
                <div className="pill-input">
                  <span aria-hidden="true" className="pill-input-icon">
                    <User size={15} strokeWidth={1.75} />
                  </span>
                  <input
                    autoComplete="family-name"
                    id="profile-last-name"
                    name="last_name"
                    onChange={updateField}
                    value={form.last_name}
                  />
                </div>
              </div>
              <div className="field">
                <label htmlFor="profile-email">Email address</label>
                <div className="pill-input">
                  <span aria-hidden="true" className="pill-input-icon">
                    <Mail size={15} strokeWidth={1.75} />
                  </span>
                  <input
                    autoComplete="email"
                    id="profile-email"
                    name="email"
                    onChange={updateField}
                    required
                    type="email"
                    value={form.email}
                  />
                </div>
              </div>
            </div>
          </div>

          <div className="profile-section">
            <span className="mono-tag">Financial context</span>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="profile-income">Monthly income</label>
                <div className="pill-input">
                  <span aria-hidden="true" className="pill-input-icon">
                    <Wallet size={15} strokeWidth={1.75} />
                  </span>
                  <input
                    id="profile-income"
                    inputMode="decimal"
                    min="0"
                    name="monthly_income"
                    onChange={updateField}
                    placeholder="Optional"
                    step="0.01"
                    type="number"
                    value={form.monthly_income}
                  />
                </div>
                <span className="field-hint">
                  Used for personal spending context. Leave blank if you prefer not to provide it.
                </span>
              </div>
              <div className="field">
                <label htmlFor="profile-currency">Currency</label>
                <div className="pill-input pill-input--readonly">
                  <input id="profile-currency" readOnly value={account.profile.currency} />
                </div>
                <span className="field-hint">Currently fixed to Indian Rupee (INR).</span>
              </div>
            </div>
          </div>

          <div className="profile-actions">
            <button className="button button--pill" disabled={submitting} type="submit">
              {submitting ? (
                <LoaderCircle aria-hidden="true" className="spin" size={16} strokeWidth={1.85} />
              ) : (
                <Check aria-hidden="true" size={16} strokeWidth={1.85} />
              )}
              <span>{submitting ? 'Saving…' : 'Save changes'}</span>
            </button>
          </div>
        </form>
      </section>
    </div>
  )
}
