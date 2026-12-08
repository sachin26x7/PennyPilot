import { AlertCircle, ArrowLeft, Check, LoaderCircle, Mail } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import Brand from '../components/Brand'

function getErrorMessage(error) {
  const data = error.response?.data
  if (typeof data?.detail === 'string') return data.detail
  if (data && typeof data === 'object') {
    const messages = Object.values(data).flat().filter((value) => typeof value === 'string')
    if (messages.length) return messages.join(' ')
  }
  if (!error.response) return 'Cannot reach the server. Check your connection and try again.'
  return 'Could not process your request. Check your email address and try again.'
}

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [error, setError] = useState('')
  const [sentMessage, setSentMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSentMessage('')
    setSubmitting(true)
    try {
      const response = await api.post('auth/password-reset/', {
        email: email.trim(),
      })
      setSentMessage(
        response.data?.detail ||
          'If an account with that email exists, password reset instructions have been sent.',
      )
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="atelier-outer atelier-outer--auth atelier-outer--recovery">
      <div className="atelier-frame atelier-frame--recovery">
        <svg aria-hidden="true" className="recovery-arch-bg" fill="none" viewBox="0 0 1100 640">
          <circle cx="550" cy="540" r="380" stroke="#E3D5C3" strokeWidth="1" />
          <circle cx="550" cy="540" r="270" stroke="#CFAE8A" strokeDasharray="4 6" strokeWidth="1" />
        </svg>

        <header className="atelier-bar">
          <Brand subtitle="Financial Journal" />
          <Link aria-label="Back to sign in" className="back-pill" to="/login">
            <ArrowLeft aria-hidden="true" size={14} strokeWidth={1.75} />
            <span>Back to sign in</span>
          </Link>
        </header>

        <main className="recovery-stage">
          <div className="recovery-header">
            <span className="mono-tag">03 / Account Recovery</span>
            <h1>
              Recover your <em>access.</em>
            </h1>
            <p>Enter the email address associated with your PennyPilot ledger.</p>
          </div>

          <section aria-labelledby="forgot-title" className="recovery-sheet">
            <h2 className="sr-only" id="forgot-title">Forgot password</h2>

            <form className="editorial-form" onSubmit={handleSubmit}>
              {error && (
                <div className="form-error" role="alert">
                  <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
                  <span>{error}</span>
                </div>
              )}

              {sentMessage && (
                <div className="settings-success" role="status">
                  <Check aria-hidden="true" size={16} strokeWidth={1.85} />
                  <div>
                    <span>{sentMessage}</span>
                  </div>
                </div>
              )}

              <div className="field">
                <label htmlFor="forgot-email">Email address</label>
                <div className="pill-input">
                  <span aria-hidden="true" className="pill-input-icon">
                    <Mail size={16} strokeWidth={1.75} />
                  </span>
                  <input
                    autoComplete="email"
                    id="forgot-email"
                    onChange={(event) => setEmail(event.target.value)}
                    placeholder="you@example.com"
                    required
                    type="email"
                    value={email}
                  />
                </div>
              </div>

              <button className="button button--pill button--wide" disabled={submitting} type="submit">
                {submitting && <LoaderCircle aria-hidden="true" className="spin" size={16} strokeWidth={1.85} />}
                <span>{submitting ? 'Sending instructions…' : 'Send reset instructions'}</span>
              </button>
            </form>

            <footer className="recovery-footer">
              <Link className="recovery-secondary-link" to="/login">
                Return to sign in
              </Link>
            </footer>
          </section>
        </main>
      </div>
    </div>
  )
}
