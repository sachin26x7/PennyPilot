import { Link } from 'react-router-dom'

export default function Brand({ to = '/', variant = 'default', subtitle = 'Personal Ledger' }) {
  return (
    <Link
      aria-label="PennyPilot home"
      className={`brand${variant === 'inverse' ? ' brand--inverse' : ''}`}
      to={to}
    >
      <span aria-hidden="true" className="brand-monogram">
        <svg fill="none" height="28" viewBox="0 0 28 28" width="28">
          <rect className="brand-monogram-frame" height="26" rx="4" strokeWidth="1.5" width="26" x="1" y="1" />
          <path
            className="brand-monogram-glyph"
            d="M7.5 19.5V8.5L14 14.75L20.5 8.5V19.5"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth="1.75"
          />
          <path className="brand-monogram-rule" d="M7.5 22H20.5" strokeLinecap="round" strokeWidth="1.4" />
        </svg>
      </span>
      <span className="brand-wordmark">
        <strong>PennyPilot</strong>
        <small>{subtitle}</small>
      </span>
    </Link>
  )
}
