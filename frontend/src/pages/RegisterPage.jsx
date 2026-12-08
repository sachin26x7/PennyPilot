import { AlertCircle, ArrowLeft, ArrowRight, Eye, EyeOff, LoaderCircle, Lock, Mail, User } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import Brand from '../components/Brand'

function getErrorMessage(error) {
  const data = error.response?.data
  if (data && typeof data === 'object') {
    const messages = Object.values(data).flat().filter((value) => typeof value === 'string')
    if (messages.length) return messages.join(' ')
  }
  if (!error.response) return 'Cannot reach the server. Check your connection and try again.'
  return 'We could not create your account. Review your details and try again.'
}

export default function RegisterPage() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({
    username: '',
    email: '',
    first_name: '',
    last_name: '',
    password: '',
    password_confirm: '',
  })
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function updateField(event) {
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    if (form.password !== form.password_confirm) {
      setError('The passwords do not match.')
      return
    }

    setSubmitting(true)
    const { password_confirm: _passwordConfirm, ...rawDetails } = form
    const details = {
      ...rawDetails,
      username: rawDetails.username.trim(),
      email: rawDetails.email.trim(),
      first_name: rawDetails.first_name.trim(),
      last_name: rawDetails.last_name.trim(),
    }
    try {
      await register(details)
      navigate('/app', { replace: true })
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="atelier-outer atelier-outer--auth atelier-outer--register">
      <div className="atelier-frame atelier-frame--register">
        <section className="register-crown">
          <svg aria-hidden="true" className="register-crown-geometry" fill="none" viewBox="0 0 1100 220">
            <circle cx="960" cy="40" r="170" stroke="currentColor" strokeWidth="1" />
            <circle cx="960" cy="40" r="110" stroke="currentColor" strokeDasharray="4 6" strokeWidth="1" />
          </svg>

          <header className="register-crown-bar">
            <Brand subtitle="Financial Journal" variant="inverse" />
            <Link aria-label="Back to home" className="back-pill back-pill--inverse" to="/">
              <ArrowLeft aria-hidden="true" size={14} strokeWidth={1.75} />
              <span>Back to cover</span>
            </Link>
          </header>

          <div className="register-crown-copy">
            <div>
              <span className="mono-tag mono-tag--inverse">02 / New Edition</span>
              <h1>
                Begin your <em>financial journal.</em>
              </h1>
            </div>
            <div className="register-steps-strip">
              <span>01 · Personal identity</span>
              <span>02 · Account credentials</span>
              <span>03 · Private INR workspace</span>
            </div>
          </div>
        </section>

        <main className="register-overlap-sheet">
          <section aria-labelledby="register-title" className="register-sheet-inner">
            <div className="register-sheet-head">
              <h2 id="register-title">Create your account</h2>
              <p>Everything you record remains isolated to your private ledger.</p>
            </div>

            <form className="editorial-form" onSubmit={handleSubmit}>
              {error && (
                <div className="form-error" role="alert">
                  <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
                  <span>{error}</span>
                </div>
              )}

              <div className="form-grid">
                <div className="field">
                  <label htmlFor="register-first-name">
                    First name <span className="field-hint">(optional)</span>
                  </label>
                  <div className="pill-input">
                    <span aria-hidden="true" className="pill-input-icon">
                      <User size={15} strokeWidth={1.75} />
                    </span>
                    <input
                      autoComplete="given-name"
                      id="register-first-name"
                      name="first_name"
                      onChange={updateField}
                      placeholder="Alex"
                      value={form.first_name}
                    />
                  </div>
                </div>
                <div className="field">
                  <label htmlFor="register-last-name">
                    Last name <span className="field-hint">(optional)</span>
                  </label>
                  <div className="pill-input">
                    <span aria-hidden="true" className="pill-input-icon">
                      <User size={15} strokeWidth={1.75} />
                    </span>
                    <input
                      autoComplete="family-name"
                      id="register-last-name"
                      name="last_name"
                      onChange={updateField}
                      placeholder="Reed"
                      value={form.last_name}
                    />
                  </div>
                </div>
              </div>

              <div className="form-grid">
                <div className="field">
                  <label htmlFor="register-username">Username</label>
                  <div className="pill-input">
                    <span aria-hidden="true" className="pill-input-icon">
                      <User size={15} strokeWidth={1.75} />
                    </span>
                    <input
                      autoComplete="username"
                      id="register-username"
                      name="username"
                      onChange={updateField}
                      placeholder="Choose a username"
                      required
                      value={form.username}
                    />
                  </div>
                </div>
                <div className="field">
                  <label htmlFor="register-email">Email address</label>
                  <div className="pill-input">
                    <span aria-hidden="true" className="pill-input-icon">
                      <Mail size={15} strokeWidth={1.75} />
                    </span>
                    <input
                      autoComplete="email"
                      id="register-email"
                      name="email"
                      onChange={updateField}
                      placeholder="you@example.com"
                      required
                      type="email"
                      value={form.email}
                    />
                  </div>
                </div>
              </div>

              <div className="form-grid">
                <div className="field">
                  <label htmlFor="register-password">Password</label>
                  <div className="pill-input">
                    <span aria-hidden="true" className="pill-input-icon">
                      <Lock size={15} strokeWidth={1.75} />
                    </span>
                    <input
                      autoComplete="new-password"
                      id="register-password"
                      name="password"
                      onChange={updateField}
                      placeholder="Create a strong password"
                      required
                      type={showPassword ? 'text' : 'password'}
                      value={form.password}
                    />
                    <button
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      className="pill-input-toggle"
                      onClick={() => setShowPassword((visible) => !visible)}
                      type="button"
                    >
                      {showPassword ? <EyeOff size={15} strokeWidth={1.75} /> : <Eye size={15} strokeWidth={1.75} />}
                    </button>
                  </div>
                  <span className="field-hint">Avoid personal details in your password.</span>
                </div>

                <div className="field">
                  <label htmlFor="register-password-confirm">Confirm password</label>
                  <div className="pill-input">
                    <span aria-hidden="true" className="pill-input-icon">
                      <Lock size={15} strokeWidth={1.75} />
                    </span>
                    <input
                      autoComplete="new-password"
                      id="register-password-confirm"
                      name="password_confirm"
                      onChange={updateField}
                      placeholder="Re-enter password"
                      required
                      type={showConfirm ? 'text' : 'password'}
                      value={form.password_confirm}
                    />
                    <button
                      aria-label={showConfirm ? 'Hide confirm password' : 'Show confirm password'}
                      className="pill-input-toggle"
                      onClick={() => setShowConfirm((visible) => !visible)}
                      type="button"
                    >
                      {showConfirm ? <EyeOff size={15} strokeWidth={1.75} /> : <Eye size={15} strokeWidth={1.75} />}
                    </button>
                  </div>
                </div>
              </div>

              <div className="register-actions-bar">
                <p className="register-switch">
                  Already registered? <Link to="/login">Sign in</Link>
                </p>
                <button className="button button--pill" disabled={submitting} type="submit">
                  {submitting && <LoaderCircle aria-hidden="true" className="spin" size={16} strokeWidth={1.85} />}
                  <span>{submitting ? 'Creating account…' : 'Create account'}</span>
                  {!submitting && <ArrowRight aria-hidden="true" size={16} strokeWidth={1.75} />}
                </button>
              </div>
            </form>
          </section>
        </main>
      </div>
    </div>
  )
}
