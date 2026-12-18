
import React, { useState } from 'react'
import {
  Activity, AlertTriangle, ArrowRight,
  Boxes, CheckCircle2, Network, Search,
  ShieldCheck, Timer, Menu, X, Factory,
  ChevronRight, PackageCheck
} from 'lucide-react'
import { Button } from '../components/ui.jsx'
import './Landing.css'

const problems = [
  {
    icon: Timer,
    title: 'Expensive downtime',
    text: 'Machine failures interrupt production while teams search for compatible spare parts.'
  },
  {
    icon: Search,
    title: 'Invisible spare parts',
    text: 'Compatible components may exist in unused machines, factories or repair shops.'
  },
  {
    icon: AlertTriangle,
    title: 'Supplier shortages',
    text: 'Taking a donor’s last spare can create another breakdown risk.'
  }
]

const solutions = [
  {
    icon: Boxes,
    image: '/images/spare-parts.jpg',
    title: 'Intelligent part discovery',
    text: 'Discover compatible components through inventory, machine records and verified evidence.'
  },
  {
    icon: Network,
    image: '/images/warehouse.jpg',
    title: 'Multi-factory rescue chains',
    text: 'Connect factories and replacement suppliers through conditional recovery plans.'
  },
  {
    icon: ShieldCheck,
    image: '/images/inspection.jpg',
    title: 'Donor protection',
    text: 'Protect reserve stock through inspection, compatibility checks and company approvals.'
  }
]

const steps = [
  {
    icon: AlertTriangle,
    title: 'Report breakdown',
    text: 'Submit machine details and spare part requirements.'
  },
  {
    icon: Search,
    title: 'Discover parts',
    text: 'Find direct stock and potential hidden sources.'
  },
  {
    icon: ShieldCheck,
    title: 'Validate recovery',
    text: 'Check compatibility, evidence and donor protection.'
  },
  {
    icon: PackageCheck,
    title: 'Restore operations',
    text: 'Coordinate delivery, inspection and alternative recovery.'
  }
]

function FeatureImage({ src, alt, Icon }) {
  const [failed, setFailed] = useState(false)

  return (
    <div className="pp-feature-image">
      {failed ? (
        <div className="pp-image-fallback">
          <Icon size={48} />
        </div>
      ) : (
        <img
          src={src}
          alt={alt}
          loading="lazy"
          onError={() => setFailed(true)}
        />
      )}
    </div>
  )
}

export default function Landing({
  onLogin,
  onRegister,
  onEmergency
}) {
  const [menuOpen, setMenuOpen] = useState(false)

  const closeMenu = () => setMenuOpen(false)

  return (
    <div className="landing pp-landing">

      <header className="pp-nav">
        <a href="#home" className="pp-brand">
          <span className="pp-brand-icon">
            <Activity size={24} />
          </span>
          <span>PART <em>PULSE</em></span>
        </a>

        <button
          className="pp-menu-toggle"
          aria-label="Toggle navigation"
          aria-expanded={menuOpen}
          aria-controls="pp-navigation"
          onClick={() => setMenuOpen(!menuOpen)}
        >
          {menuOpen ? <X /> : <Menu />}
        </button>

        <nav
          id="pp-navigation"
          className={`pp-nav-links ${menuOpen ? 'open' : ''}`}
          aria-label="Main navigation"
        >
          <a href="#home" onClick={closeMenu}>Home</a>
          <a href="#features" onClick={closeMenu}>Features</a>
          <a href="#workflow" onClick={closeMenu}>How it works</a>
          <a href="#about" onClick={closeMenu}>About</a>
        </nav>

        <div className="pp-nav-actions">
          <Button variant="ghost" onClick={onLogin}>
            Sign in
          </Button>
          <Button onClick={onRegister}>
            Register company
          </Button>
        </div>
      </header>

      <main>

        <section id="home" className="pp-hero">

          <div className="pp-hero-copy">
            <div className="pp-kicker">
              <span className="pp-status-dot" />
              INDUSTRIAL RECOVERY NETWORK
            </div>

            <h1>
              Less downtime.
              <br />
              <span>More uptime.</span>
            </h1>

            <p>
              Discover compatible industrial spare parts,
              connect verified factories and coordinate
              protected recovery chains when production
              cannot wait.
            </p>

            <div className="pp-hero-actions">
              <Button
                size="lg"
                icon={ArrowRight}
                onClick={onEmergency}
              >
                Start emergency recovery
              </Button>

              <Button
                size="lg"
                variant="secondary"
                onClick={onRegister}
              >
                Join the network
              </Button>
            </div>

            <div className="pp-trust">
              <span>
                <ShieldCheck size={17} />
                Donor protection
              </span>
              <span>
                <CheckCircle2 size={17} />
                Human approval
              </span>
              <span>
                <Network size={17} />
                Connected factories
              </span>
            </div>

            <small className="pp-demo-note">
              Hackathon prototype · Simulated external services
            </small>
          </div>

          <div className="pp-network">
            <div className="pp-network-heading">
              <Network size={21} />
              <div>
                <strong>Recovery network</strong>
                <small>Illustrative rescue chain</small>
              </div>
              <span className="pp-demo-label">DEMO</span>
            </div>

            <div className="pp-node pp-node-a">
              <span className="pp-node-icon">
                <Factory size={23} />
              </span>
              <div>
                <small>FACTORY A</small>
                <strong>Machine breakdown</strong>
                <p>Emergency spare request</p>
              </div>
              <span className="pp-node-status">Request</span>
            </div>

            <div className="pp-connector" />

            <div className="pp-node pp-node-b">
              <span className="pp-node-icon">
                <Boxes size={23} />
              </span>
              <div>
                <small>FACTORY B</small>
                <strong>Nearby donor</strong>
                <p>Last spare · Protected stock</p>
              </div>
              <span className="pp-node-status">Donor</span>
            </div>

            <div className="pp-connector" />

            <div className="pp-node pp-node-c">
              <span className="pp-node-icon">
                <PackageCheck size={23} />
              </span>
              <div>
                <small>FACTORY C</small>
                <strong>Replacement supplier</strong>
                <p>Conditional replenishment</p>
              </div>
              <span className="pp-node-status">Supply</span>
            </div>

            <div className="pp-network-footer">
              <ShieldCheck size={19} />
              Dispatch requires verified donor protection
              and participating-company approval.
            </div>
          </div>
        </section>

        <section className="pp-section pp-problems">
          <div className="pp-section-heading">
            <span className="pp-section-label">
              THE CHALLENGE
            </span>
            <h2>When machines stop, production stops.</h2>
            <p>
              Industrial recovery requires more than
              a conventional spare parts catalogue.
            </p>
          </div>

          <div className="pp-grid">
            {problems.map(({ icon: Icon, title, text }) => (
              <article className="pp-problem-card" key={title}>
                <div className="pp-card-icon">
                  <Icon size={26} />
                </div>
                <h3>{title}</h3>
                <p>{text}</p>
              </article>
            ))}
          </div>
        </section>

        <section id="features" className="pp-section pp-features">
          <div className="pp-section-heading">
            <span className="pp-section-label">
              OUR SOLUTION
            </span>
            <h2>Recovery beyond traditional supply chains.</h2>
            <p>
              Discover hidden resources and coordinate
              evidence-based industrial recovery.
            </p>
          </div>

          <div className="pp-grid">
            {solutions.map(({ icon: Icon, image, title, text }) => (
              <article className="pp-feature-card" key={title}>
                <FeatureImage
                  src={image}
                  alt={title + ' illustration'}
                  Icon={Icon}
                />
                <div className="pp-feature-content">
                  <div className="pp-card-icon">
                    <Icon size={25} />
                  </div>
                  <h3>{title}</h3>
                  <p>{text}</p>
                  <a href="#workflow">
                    Explore workflow
                    <ChevronRight size={17} />
                  </a>
                </div>
              </article>
            ))}
          </div>
        </section>

        <section id="workflow" className="pp-section pp-workflow">
          <div className="pp-section-heading">
            <span className="pp-section-label">
              HOW IT WORKS
            </span>
            <h2>From breakdown to recovery.</h2>
            <p>
              Four coordinated stages in the recovery process.
            </p>
          </div>

          <div className="pp-step-grid">
            {steps.map(({ icon: Icon, title, text }, index) => (
              <article className="pp-step" key={title}>
                <span className="pp-step-number">
                  0{index + 1}
                </span>
                <Icon size={30} />
                <h3>{title}</h3>
                <p>{text}</p>
              </article>
            ))}
          </div>
        </section>

        <section id="about" className="pp-about">
          <div>
            <span className="pp-section-label">
              ABOUT PART PULSE
            </span>
            <h2>Built for industrial resilience.</h2>
            <p>
              PART PULSE is a failure-resilient industrial
              spare part recovery network that combines
              inventory discovery, compatibility validation,
              conditional rescue chains and alternative
              recovery planning.
            </p>
            <p>
              Try the prototype using Factory A, Factory B
              and Factory C, or register a new demo company.
            </p>
            <Button
              size="lg"
              icon={ArrowRight}
              onClick={onEmergency}
            >
              Enter recovery workspace
            </Button>
          </div>

          <FeatureImage
            src="/images/factory.jpg"
            alt="Industrial factory illustration"
            Icon={Factory}
          />
        </section>

      </main>

      <footer className="pp-footer">
        <div className="pp-footer-top">
          <div>
            <div className="pp-brand">
              <Activity size={24} />
              PART PULSE
            </div>
            <p>Failure-resilient industrial recovery network.</p>
          </div>

          <nav aria-label="Footer navigation">
            <a href="#home">Home</a>
            <a href="#features">Features</a>
            <a href="#workflow">How it works</a>
            <a href="#about">About</a>
          </nav>
        </div>

        <div className="pp-footer-bottom">
          Hackathon demonstration only. No real payments,
          government verification, GPS, OTP delivery or
          industrial safety certification.
          Not for actual industrial decisions.
        </div>
      </footer>

    </div>
  )
}
