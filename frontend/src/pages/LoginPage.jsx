import { AlertCircle, ArrowLeft, ArrowUpRight, Eye, EyeOff, LoaderCircle, Lock, ShieldCheck, User } from 'lucide-react'
import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/useAuth'
import Brand from '../components/Brand'

function getErrorMessage(error) {
  const data = error.response?.data
  if (typeof data?.detail === 'string') return data.detail
  if (Array.isArray(data?.non_field_errors)) return data.non_field_errors.join(' ')
  if (!error.response) return 'Cannot reach the server. Check your connection and try again.'
  return 'We could not sign you in. Check your details and try again.'
}

export default function LoginPage() {
  const { login } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const redirectTo = location.state?.from?.pathname || '/app'

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await login({ username: username.trim(), password })
      navigate(redirectTo, { replace: true })
    } catch (requestError) {
      setError(getErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="atelier-outer atelier-outer--auth">
      <div className="atelier-frame atelier-frame--login">
        <svg aria-hidden="true" className="login-arch-bg" fill="none" viewBox="0 0 1100 680">
          <circle cx="880" cy="140" r="320" stroke="#E3D5C3" strokeWidth="1" />
          <circle cx="880" cy="140" r="220" stroke="#CFAE8A" strokeDasharray="4 6" strokeWidth="1" />
          <line stroke="#EDE3D5" strokeWidth="1" x1="0" x2="1100" y1="490" y2="490" />
        </svg>

        <header className="atelier-bar">
          <Brand subtitle="Financial Journal" />
          <Link aria-label="Back to home" className="back-pill" to="/">
            <ArrowLeft aria-hidden="true" size={14} strokeWidth={1.75} />
            <span>Back to cover</span>
          </Link>
        </header>

        <main className="login-canvas">
          <section className="login-editorial">
            <span className="mono-tag">01 / Atelier Entry</span>
            <h1>
              Return to
              <br />
              <em>your ledger.</em>
            </h1>
            <p className="login-editorial-copy">
              Pick up right where your monthly figures left off — quiet,
              isolated, and calibrated in INR.
            </p>

            <div className="login-companion-strip">
              <div className="companion-meta">
                <ShieldCheck aria-hidden="true" size={16} strokeWidth={1.75} />
                <div>
                  <strong>Private workspace isolation</strong>
                  <small>New to PennyPilot? Start a fresh ledger in seconds.</small>
                </div>
              </div>
              <Link aria-label="Create an account" className="companion-action" to="/register">
                <ArrowUpRight aria-hidden="true" size={16} strokeWidth={1.75} />
              </Link>
            </div>
          </section>

          <section aria-labelledby="login-title" className="login-form-layer">
            <div className="login-form-head">
              <h2 id="login-title">Sign in</h2>
              <p>Enter your workspace credentials.</p>
            </div>

            <form className="editorial-form" onSubmit={handleSubmit}>
              {location.state?.notice && (
                <div className="form-error" role="status">
                  <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
                  <span>{location.state.notice}</span>
                </div>
              )}
              {error && (
                <div className="form-error" role="alert">
                  <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
                  <span>{error}</span>
                </div>
              )}

              <div className="field">
                <label className="sr-only" htmlFor="login-username">Username or email</label>
                <div className="pill-input">
                  <span aria-hidden="true" className="pill-input-icon">
                    <User size={16} strokeWidth={1.75} />
                  </span>
                  <input
                    autoComplete="username"
                    id="login-username"
                    onChange={(event) => setUsername(event.target.value)}
                    placeholder="Username or email"
                    required
                    value={username}
                  />
                </div>
              </div>

              <div className="field">
                <label className="sr-only" htmlFor="login-password">Password</label>
                <div className="pill-input">
                  <span aria-hidden="true" className="pill-input-icon">
                    <Lock size={16} strokeWidth={1.75} />
                  </span>
                  <input
                    autoComplete="current-password"
                    id="login-password"
                    onChange={(event) => setPassword(event.target.value)}
                    placeholder="Password"
                    required
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                  />
                  <button
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="pill-input-toggle"
                    onClick={() => setShowPassword((visible) => !visible)}
                    type="button"
                  >
                    {showPassword ? <EyeOff size={16} strokeWidth={1.75} /> : <Eye size={16} strokeWidth={1.75} />}
                  </button>
                </div>
                <div className="login-aux-row">
                  <Link className="login-forgot-link" to="/forgot-password">
                    Forgot password?
                  </Link>
                </div>
              </div>

              <button className="button button--pill button--wide" disabled={submitting} type="submit">
                {submitting && <LoaderCircle aria-hidden="true" className="spin" size={16} strokeWidth={1.85} />}
                <span>{submitting ? 'Signing in…' : 'Sign in'}</span>
              </button>
            </form>

            <p className="login-switch">
              Don’t have an account? <Link to="/register">Create one</Link>
            </p>
          </section>
        </main>
      </div>
    </div>
  )
}
