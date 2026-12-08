import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Check,
  Eye,
  EyeOff,
  KeyRound,
  LoaderCircle,
  Lock,
  Mail,
  MailCheck,
  User,
} from 'lucide-react'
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
  return 'We could not complete the request. Review your details and try again.'
}

export default function RegisterPage() {
  const { register, verifyEmail, resendVerification } = useAuth()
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
  const [notice, setNotice] = useState('')
  const [verificationEmail, setVerificationEmail] = useState('')
  const [verificationCode, setVerificationCode] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [resending, setResending] = useState(false)

  function updateField(event) {
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    if (!verificationEmail && form.password !== form.password_confirm) {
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
      if (verificationEmail) {
        await verifyEmail({ email: verificationEmail, code: verificationCode })
        navigate('/app', { replace: true })
        return
      }

      const response = await register(details)
      setVerificationEmail(response.email || details.email)
      setNotice(response.detail || 'A verification code has been sent to your email.')
    } catch (requestError) {
      if (requestError.response?.status === 503 && requestError.response?.data?.email) {
        setVerificationEmail(requestError.response.data.email)
      }
      setError(getErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleResend() {
    setError('')
    setNotice('')
    setResending(true)
    try {
      const response = await resendVerification(verificationEmail)
      setNotice(response.detail || 'A new verification code has been sent.')
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setResending(false)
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
              <span className="mono-tag mono-tag--inverse">
                {verificationEmail ? '02 / Email Verification' : '02 / New Edition'}
              </span>
              <h1>
                {verificationEmail ? (
                  <>Confirm your <em>email address.</em></>
                ) : (
                  <>Begin your <em>financial journal.</em></>
                )}
              </h1>
            </div>
            <div className="register-steps-strip">
              <span>{verificationEmail ? '01 · Identity saved' : '01 · Personal identity'}</span>
              <span className={verificationEmail ? 'is-active-step' : ''}>
                {verificationEmail ? '02 · Verify email ●' : '02 · Account credentials'}
              </span>
              <span>03 · Private INR workspace</span>
            </div>
          </div>
        </section>

        <main className="register-overlap-sheet">
          {verificationEmail ? (
            <section aria-labelledby="register-verify-title" className="register-sheet-inner register-verify-grid">
              <aside className="register-verify-aside">
                <div className="verify-icon-seal" aria-hidden="true">
                  <MailCheck size={20} strokeWidth={1.75} />
                </div>
                <span className="mono-tag">Verification Dispatch</span>
                <h3>One final confirmation</h3>
                <p className="verify-recipient-copy">
                  Use the six-digit verification code sent to:
                </p>
                <div className="verify-email-chip">{verificationEmail}</div>

                {notice && (
                  <div className="verify-status-note" role="status">
                    <Check aria-hidden="true" size={14} strokeWidth={2} />
                    <span>{notice}</span>
                  </div>
                )}

                <ul className="verify-checklist">
                  <li>Check your inbox or spam folder if the message takes a moment.</li>
                  <li>Entering the code activates your private INR ledger immediately.</li>
                </ul>
                <p className="register-switch">
                  Already verified? <Link to="/login">Sign in instead</Link>
                </p>

                <button
                  className="inline-text-action verify-edit-email"
                  onClick={() => {
                    setVerificationEmail('')
                    setVerificationCode('')
                    setError('')
                    setNotice('')
                  }}
                  type="button"
                >
                  Use a different email address
                </button>
              </aside>

              <div className="register-verify-panel">
                <div className="verify-panel-head">
                  <h2 id="register-verify-title">Enter verification code</h2>
                  <p>Type the 6-digit code from your email to open your workspace.</p>
                </div>

                <form className="editorial-form" onSubmit={handleSubmit}>
                  {error && (
                    <div className="form-error" role="alert">
                      <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
                      <span>{error}</span>
                    </div>
                  )}

                  <div className="field">
                    <label htmlFor="verification-code">Six-digit code</label>
                    <div className="pill-input pill-input--otp">
                      <span aria-hidden="true" className="pill-input-icon">
                        <KeyRound size={16} strokeWidth={1.75} />
                      </span>
                      <input
                        autoComplete="one-time-code"
                        autoFocus
                        id="verification-code"
                        inputMode="numeric"
                        maxLength={6}
                        onChange={(event) => setVerificationCode(event.target.value.replace(/\D/g, '').slice(0, 6))}
                        pattern="[0-9]{6}"
                        placeholder="000000"
                        required
                        value={verificationCode}
                      />
                    </div>
                  </div>

                  <button
                    className="button button--pill button--wide"
                    disabled={submitting || verificationCode.length < 6}
                    type="submit"
                  >
                    {submitting && <LoaderCircle aria-hidden="true" className="spin" size={16} strokeWidth={1.85} />}
                    <span>{submitting ? 'Verifying code…' : 'Verify & open journal'}</span>
                    {!submitting && <ArrowRight aria-hidden="true" size={16} strokeWidth={1.75} />}
                  </button>
                </form>

                <div className="verify-panel-foot">
                  <span>Didn’t receive a code?</span>
                  <button
                    className="register-resend"
                    disabled={resending}
                    onClick={handleResend}
                    type="button"
                  >
                    {resending ? 'Sending…' : 'Resend code'}
                  </button>
                </div>
              </div>
            </section>
          ) : (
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

              {notice && (
                <div className="settings-success" role="status">
                  <span>{notice}</span>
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
          )}
        </main>
      </div>
    </div>
  )
}
