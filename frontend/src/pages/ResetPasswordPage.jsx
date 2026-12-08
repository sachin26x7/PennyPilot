import { AlertCircle, ArrowLeft, ArrowRight, Check, Eye, EyeOff, KeyRound, LoaderCircle, Lock } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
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
  return 'Could not reset your password. Check the details and try again.'
}

export default function ResetPasswordPage() {
  const { uid: paramUid, token: paramToken } = useParams()
  const hasParams = Boolean(paramUid && paramToken)

  const [uid, setUid] = useState(paramUid || '')
  const [token, setToken] = useState(paramToken || '')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)
  const [error, setError] = useState('')
  const [doneMessage, setDoneMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    if (newPassword !== confirmPassword) {
      setError('The passwords do not match.')
      return
    }

    setSubmitting(true)
    try {
      const response = await api.post('auth/password-reset/confirm/', {
        uid: uid.trim(),
        token: token.trim(),
        new_password: newPassword,
      })
      setDoneMessage(
        response.data?.detail ||
          'Your password has been reset. You can now sign in with your new password.',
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
            <span className="mono-tag">04 / Reset Password</span>
            <h1>
              Set a new <em>password.</em>
            </h1>
            <p>Choose a strong password that is not based on your personal details.</p>
          </div>

          <section aria-labelledby="reset-title" className="recovery-sheet">
            <h2 className="sr-only" id="reset-title">Reset password</h2>

            {doneMessage ? (
              <div className="recovery-complete">
                <div className="settings-success" role="status">
                  <Check aria-hidden="true" size={16} strokeWidth={1.85} />
                  <span>{doneMessage}</span>
                </div>
                <Link className="button button--pill button--wide" to="/login">
                  <span>Sign in with new password</span>
                  <ArrowRight aria-hidden="true" size={16} strokeWidth={1.75} />
                </Link>
              </div>
            ) : (
              <form className="editorial-form" onSubmit={handleSubmit}>
                {error && (
                  <div className="form-error" role="alert">
                    <AlertCircle aria-hidden="true" size={16} strokeWidth={1.75} />
                    <span>{error}</span>
                  </div>
                )}

                {!hasParams && (
                  <div className="form-grid">
                    <div className="field">
                      <label htmlFor="reset-uid">Reset UID</label>
                      <div className="pill-input">
                        <span aria-hidden="true" className="pill-input-icon">
                          <KeyRound size={15} strokeWidth={1.75} />
                        </span>
                        <input
                          id="reset-uid"
                          onChange={(event) => setUid(event.target.value)}
                          placeholder="e.g. MQ"
                          required
                          value={uid}
                        />
                      </div>
                    </div>
                    <div className="field">
                      <label htmlFor="reset-token">Reset token</label>
                      <div className="pill-input">
                        <span aria-hidden="true" className="pill-input-icon">
                          <KeyRound size={15} strokeWidth={1.75} />
                        </span>
                        <input
                          id="reset-token"
                          onChange={(event) => setToken(event.target.value)}
                          placeholder="Paste token"
                          required
                          value={token}
                        />
                      </div>
                    </div>
                  </div>
                )}

                <div className="field">
                  <label htmlFor="reset-new-password">New password</label>
                  <div className="pill-input">
                    <span aria-hidden="true" className="pill-input-icon">
                      <Lock size={15} strokeWidth={1.75} />
                    </span>
                    <input
                      autoComplete="new-password"
                      id="reset-new-password"
                      onChange={(event) => setNewPassword(event.target.value)}
                      placeholder="Create a new password"
                      required
                      type={showPassword ? 'text' : 'password'}
                      value={newPassword}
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
                </div>

                <div className="field">
                  <label htmlFor="reset-confirm-password">Confirm new password</label>
                  <div className="pill-input">
                    <span aria-hidden="true" className="pill-input-icon">
                      <Lock size={15} strokeWidth={1.75} />
                    </span>
                    <input
                      autoComplete="new-password"
                      id="reset-confirm-password"
                      onChange={(event) => setConfirmPassword(event.target.value)}
                      placeholder="Re-enter new password"
                      required
                      type={showConfirm ? 'text' : 'password'}
                      value={confirmPassword}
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

                <button className="button button--pill button--wide" disabled={submitting} type="submit">
                  {submitting && <LoaderCircle aria-hidden="true" className="spin" size={16} strokeWidth={1.85} />}
                  <span>{submitting ? 'Updating password…' : 'Update password'}</span>
                </button>
              </form>
            )}
          </section>
        </main>
      </div>
    </div>
  )
}
