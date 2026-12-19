
import React, { useEffect, useState } from 'react'
import {
  Activity, AlertTriangle, ArrowRight,
  Boxes, CheckCircle2, Network, Search,
  ShieldCheck, Timer, Factory, ChevronRight,
  PackageCheck, PackageSearch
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
  onEmergency,
  onSearch,
  marketplace
}) {
  const [searchValue, setSearchValue] = useState('')
  const heroSlides = [
    { image: '/images/factory.jpg', position: 'center 48%', label: 'Industrial operations' },
    { image: '/images/production.jpg', position: 'center 52%', label: 'Production recovery' },
    { image: '/images/warehouse.jpg', position: 'center 58%', label: 'Connected inventory' },
  ]
  const [heroIndex, setHeroIndex] = useState(0)
  const [heroPaused, setHeroPaused] = useState(false)

  useEffect(() => {
    if (heroPaused) return undefined
    const timer = window.setInterval(() => {
      setHeroIndex((current) => (current + 1) % heroSlides.length)
    }, 6500)
    return () => window.clearInterval(timer)
  }, [heroPaused, heroSlides.length])

  function moveHero(direction) {
    setHeroIndex((current) => (current + direction + heroSlides.length) % heroSlides.length)
  }

  const heroSlide = heroSlides[heroIndex]

  return (
    <div className="landing pp-landing">

      <main>

        <section
          id="home"
          className="pp-hero pp-hero-slider"
          style={{
            '--hero-image': `url("${heroSlide.image}")`,
            '--hero-position': heroSlide.position,
          }}
        >

          <div className="pp-hero-copy">
            <div className="pp-kicker">
              <span className="pp-status-dot" />
              INDUSTRIAL RECOVERY NETWORK
            </div>

            <h1>
              Find industrial parts.
              <br />
              <span>Keep work moving.</span>
            </h1>

            <p>
              Search published spare parts by name or model,
              compare suppliers and browse public company
              profiles. Sign in only when an action needs it.
            </p>

            <form
              className="pp-home-search"
              onSubmit={event => {
                event.preventDefault()
                onSearch?.(searchValue.trim())
              }}
            >
              <Search size={21} aria-hidden="true" />
              <input
                aria-label="Search by part name or model number"
                placeholder="Search part name or model number"
                value={searchValue}
                onChange={event => setSearchValue(event.target.value)}
              />
              <Button type="submit" icon={Search}>Search parts</Button>
            </form>

            <div className="pp-hero-actions">
              <Button
                size="lg"
                icon={PackageSearch}
                variant="secondary"
                onClick={() => onSearch?.('')}
              >
                Browse spare parts
              </Button>

              <Button
                size="lg"
                icon={ArrowRight}
                onClick={onEmergency}
              >
                Find a missing part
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
              Demo marketplace · Listings and company profiles are sample data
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

          <div className="pp-hero-controls" aria-label="Hero carousel controls">
            <button type="button" aria-label="Previous hero slide" onClick={() => moveHero(-1)}>←</button>
            <div className="pp-hero-dots" role="tablist" aria-label="Hero slides">
              {heroSlides.map((slide, index) => (
                <button
                  key={slide.label}
                  type="button"
                  role="tab"
                  aria-selected={heroIndex === index}
                  aria-label={`Show ${slide.label}`}
                  className={heroIndex === index ? 'active' : ''}
                  onClick={() => setHeroIndex(index)}
                />
              ))}
            </div>
            <button type="button" aria-label={heroPaused ? 'Play hero carousel' : 'Pause hero carousel'} onClick={() => setHeroPaused((current) => !current)}>
              {heroPaused ? '▶' : 'Ⅱ'}
            </button>
            <button type="button" aria-label="Next hero slide" onClick={() => moveHero(1)}>→</button>
          </div>
        </section>

        {marketplace}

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

    </div>
  )
}
