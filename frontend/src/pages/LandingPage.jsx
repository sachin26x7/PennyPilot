import { ArrowRight, ArrowUpRight, ShieldCheck } from 'lucide-react'
import { Link } from 'react-router-dom'
import Brand from '../components/Brand'

export default function LandingPage() {
  return (
    <div className="atelier-outer atelier-outer--cover">
      <div className="atelier-frame atelier-frame--cover">
        <header className="atelier-bar">
          <Brand subtitle="Financial Journal" />
          <nav aria-label="Account" className="pill-cluster">
            <Link to="/login">Sign in</Link>
            <Link className="pill-cluster-cta" to="/register">Get started</Link>
          </nav>
        </header>

        <main className="cover-stage">
          <div className="cover-monument">
            <span className="mono-tag">Issue 01 · Personal Financial Intelligence</span>
            <h1>
              Your money,
              <br />
              <em>in perspective.</em>
            </h1>
          </div>

          <div aria-hidden="true" className="cover-sculpture">
            <svg fill="none" viewBox="0 0 920 132">
              <path
                d="M140 122 A 320 220 0 0 1 780 122"
                stroke="#E3D5C3"
                strokeWidth="1.25"
              />
              <path
                d="M230 122 A 230 160 0 0 1 690 122"
                stroke="#CFAE8A"
                strokeDasharray="4 6"
                strokeWidth="1.25"
              />
              <path
                d="M80 106 C 210 104, 290 64, 410 72 C 520 79, 600 30, 730 36 C 790 39, 830 24, 864 14"
                stroke="#B54D35"
                strokeLinecap="round"
                strokeWidth="2.5"
              />
              <circle cx="410" cy="72" fill="#FAF7F2" r="5" stroke="#B54D35" strokeWidth="2.25" />
              <circle cx="632" cy="44" fill="#FAF7F2" r="4.5" stroke="#471921" strokeWidth="2.25" />
              <circle cx="864" cy="14" fill="#471921" r="5.5" />
              <line stroke="#E3D5C3" strokeWidth="1" x1="40" x2="880" y1="122" y2="122" />
            </svg>
          </div>

          <div className="cover-lower">
            <div className="cover-thesis">
              <p>
                A thoughtful workspace to record daily expenses, observe monthly
                spending patterns, and keep your budget grounded in real figures.
              </p>
              <div className="cover-thesis-actions">
                <Link className="button button--pill" to="/register">
                  <span>Create your account</span>
                  <ArrowRight aria-hidden="true" size={16} strokeWidth={1.75} />
                </Link>
                <Link className="button button--pill button--outline" to="/login">
                  <span>I already have an account</span>
                </Link>
              </div>
              <p className="cover-privacy">
                <ShieldCheck aria-hidden="true" size={15} strokeWidth={1.75} />
                <span>Your account and financial records are kept separate from other users.</span>
              </p>
            </div>

            <aside aria-label="What you can do" className="cover-specimen">
              <div className="specimen-head">
                <span className="mono-tag">Workspace Index</span>
                <Link className="specimen-link" to="/register">
                  <span>Explore</span>
                  <ArrowUpRight aria-hidden="true" size={14} strokeWidth={1.75} />
                </Link>
              </div>
              <ol className="specimen-list">
                <li>
                  <span>01</span>
                  <div>
                    <strong>Track expenses in one place</strong>
                    <small>Categories, payment methods, and merchant notes</small>
                  </div>
                </li>
                <li>
                  <span>02</span>
                  <div>
                    <strong>See where your spending goes</strong>
                    <small>Six-month trajectory and category proportions</small>
                  </div>
                </li>
                <li>
                  <span>03</span>
                  <div>
                    <strong>Get thoughtful, data-led guidance</strong>
                    <small>Live monthly budget limits and observations</small>
                  </div>
                </li>
              </ol>
            </aside>
          </div>
        </main>
      </div>

      <footer className="atelier-surround-footer">
        <span>PennyPilot · Personal Finance Journal</span>
        <span>Private Ledger · Indian Rupee (INR)</span>
      </footer>
    </div>
  )
}
