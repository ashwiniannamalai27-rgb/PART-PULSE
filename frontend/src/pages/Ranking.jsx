import React, { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { BarChart3, CheckCircle2 } from 'lucide-react'
import { api } from '../api.js'
import { EmptyState, Loading, Section, StatCard } from '../components/ui.jsx'

export default function Ranking() {
  const [ranking, setRanking] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get('ranking').then((data) => setRanking(data.ranking || []))
      .catch((err) => setError(err.message)).finally(() => setLoading(false))
  }, [])

  const chartData = ranking.map((item) => ({ name: item.name, rating: item.rating, quality: item.quality, delivery: item.delivery, returns: item.return_rate }))

  return (
    <div className="page-stack">
      <div className="page-heading"><div><span className="eyebrow">VERIFIED COMPANY PREFERENCES</span><h1>Company ranking</h1><p className="muted">Based only on verified buyer recommendations and acceptance events from stored sample transactions.</p></div></div>
      {error && <div className="banner banner-error" role="alert">{error}</div>}
      <div className="stat-grid">
        <StatCard icon={CheckCircle2} label="Verified sellers" value={ranking.length} />
        <StatCard icon={BarChart3} label="Verified events" value={ranking.reduce((sum, item) => sum + (item.verified_events || 0), 0)} />
      </div>
      <Section title="Quality, delivery and return indicators" subtitle="No product demand forecasting, bulk aggregation or production recommendations.">
        {loading ? <Loading /> : !chartData.length ? <EmptyState title="No verified feedback yet" description="Ranking appears after buyers accept orders and submit verified recommendations." /> : (
          <div className="chart-wrap"><ResponsiveContainer width="100%" height={360}>
            <BarChart data={chartData} margin={{ top: 20, right: 20, left: 0, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="name" /><YAxis domain={[0, 5]} />
              <Tooltip /><Legend />
              <Bar dataKey="rating" fill="#0f766e" name="Overall rating" />
              <Bar dataKey="quality" fill="#2563eb" name="Quality" />
              <Bar dataKey="delivery" fill="#f59e0b" name="Delivery" />
            </BarChart>
          </ResponsiveContainer></div>
        )}
      </Section>
      <Section title="Ranking table">
        {!ranking.length ? <EmptyState title="No ranking data" /> : <div className="list-stack">{ranking.map((item) => (
          <div className="list-row" key={`${item.company_id}-${item.seller_id}`}>
            <div><strong>{item.name}</strong><p className="muted">{item.verified_events} verified event(s)</p></div>
            <div className="row-right"><span>Overall {item.rating}</span><span>Quality {item.quality}</span><span>Delivery {item.delivery}</span><span>Returns {item.return_rate}</span></div>
          </div>
        ))}</div>}
      </Section>
    </div>
  )
}
