import React from 'react'
import { Activity, AlertTriangle, ArrowRight, Boxes, CheckCircle2, Network, Search, ShieldCheck, Timer } from 'lucide-react'
import { Button } from '../components/ui.jsx'

const problems = [
  { icon: Timer, title: 'Every hour of downtime is expensive', text: 'A single failed bearing or pump assembly can stop a production line while teams search phone calls and spreadsheets for a spare.' },
  { icon: Search, title: 'The right part is often invisible', text: 'Compatible stock may sit in another factory, a retired machine or a nearby repair shop — outside normal supplier catalogues.' },
  { icon: AlertTriangle, title: 'Taking a donor’s last spare can create a new outage', text: 'Recovery must respect maintenance windows, criticality, owner consent and a committed replacement before dispatch.' },
]

const solution = [
  { icon: Boxes, title: 'Unified private inventory & passport', text: 'Companies publish only the fields they approve. Passports show condition, usage hours, evidence and return terms; unknown values stay unknown.' },
  { icon: Network, title: 'Direct and multi-factory rescue chains', text: 'The planner compares feasible direct stock and conditional chains using part cost, delivery, downtime rate and ETA.' },
  { icon: ShieldCheck, title: 'Donor protection by design', text: 'Reserve stock, criticality, owner approval and independent company consent gate every chain. Potential sources never become purchasable without evidence.' },
  { icon: Activity, title: 'Recovery, not just discovery', text: 'Demo payments, seller-managed delivery, receipt OTP, inspection, returns and automatic alternate search keep the workflow moving.' },
]

export default function Landing({ onLogin, onRegister, onEmergency }) {
  return (
    <div className="landing">
      <header className="landing-nav">
        <div className="brand brand-light"><Activity size={22} /> PART PULSE</div>
        <div className="landing-nav-actions">
          <Button variant="ghost" icon={ArrowRight} onClick={onLogin}>Sign in</Button>
          <Button onClick={onRegister}>Register company</Button>
        </div>
      </header>

      <main>
        <section className="hero">
          <div className="hero-copy">
            <span className="eyebrow">INDUSTRIAL SPARE PART RECOVERY NETWORK · DEMO</span>
            <h1>Restore production before downtime becomes a shortage.</h1>
            <p>PART PULSE helps factories find compatible spare parts beyond their usual suppliers, validate them with human approval, and coordinate protected multi-factory rescue chains.</p>
            <div className="hero-actions">
              <Button size="lg" icon={ArrowRight} onClick={onEmergency}>Open emergency recovery</Button>
              <Button size="lg" variant="secondary" onClick={onRegister}>Create company account</Button>
            </div>
            <p className="hero-note">Prototype only. No real payments, government verification, GPS, OTP delivery or industrial safety certification.</p>
          </div>
          <div className="hero-visual" aria-label="Recovery network diagram">
            <div className="node node-request"><span>A</span><strong>Broken down factory</strong><small>Request + downtime rate</small></div>
            <div className="node-line" />
            <div className="node node-donor"><span>B</span><strong>Nearby donor</strong><small>Last spare · protected</small></div>
            <div className="node-line" />
            <div className="node node-replacement"><span>C</span><strong>Replacement supplier</strong><small>Committed + reserved</small></div>
            <div className="chain-caption"><ShieldCheck size={16} /> No dispatch until donor protection checks pass</div>
          </div>
        </section>

        <section className="landing-section">
          <div className="section-title">
            <span className="eyebrow">THE PROBLEM</span>
            <h2>Machine breakdowns are a coordination failure as much as a parts problem.</h2>
          </div>
          <div className="card-grid">
            {problems.map(({ icon: Icon, title, text }) => (
              <article className="feature-card" key={title}><Icon size={22} /><h3>{title}</h3><p>{text}</p></article>
            ))}
          </div>
        </section>

        <section className="landing-section landing-section-alt">
          <div className="section-title">
            <span className="eyebrow">THE PART PULSE APPROACH</span>
            <h2>Find, validate and move the right part safely.</h2>
          </div>
          <div className="card-grid">
            {solution.map(({ icon: Icon, title, text }) => (
              <article className="feature-card" key={title}><Icon size={22} /><h3>{title}</h3><p>{text}</p></article>
            ))}
          </div>
        </section>

        <section className="landing-cta">
          <div><CheckCircle2 size={28} /><h2>Ready to try a demo recovery?</h2><p>Use seeded companies Factory A, Factory B and Factory C, or register a new demo company for admin approval.</p></div>
          <Button size="lg" onClick={onEmergency}>Enter recovery workspace</Button>
        </section>
      </main>
      <footer className="landing-footer">PART PULSE · Local demonstration only · Not for actual industrial decisions</footer>
    </div>
  )
}
