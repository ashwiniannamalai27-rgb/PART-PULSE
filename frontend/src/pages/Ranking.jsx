import React, { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Award, BarChart3, CheckCircle2 } from 'lucide-react'
import { api } from '../api.js'
import { EmptyState, Loading, Section, StatCard } from '../components/ui.jsx'

export default function Ranking() {
  const [ranking, setRanking] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get('ranking')
      .then((data) => setRanking(data.ranking || []))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false))
  }, [])

  const chartData = ranking.map((item) => ({
    name: item.name,
    rating: item.rating,
    quality: item.quality,
    delivery: item.delivery,
    returns: item.return_rate,
  }))

  const totalEvents = ranking.reduce((sum, item) => sum + (item.verified_events || 0), 0)

  return (
    <div className="page-stack pp-ranking-page">
      <style>{`
        .pp-ranking-page {
          display: flex;
          flex-direction: column;
          gap: 24px;
        }

        /* Header */
        .pp-ranking-header {
          padding-bottom: 18px;
          border-bottom: 1px solid #e2e8f0;
        }

        .pp-ranking-header .eyebrow {
          display: inline-block;
          margin-bottom: 6px;
          color: #0f766e;
          font-size: 11px;
          font-weight: 800;
          letter-spacing: 1.5px;
        }

        .pp-ranking-header h1 {
          margin: 0 0 8px 0;
          font-size: clamp(24px, 3vw, 32px);
          line-height: 1.2;
          color: #071825;
        }

        .pp-ranking-header p {
          margin: 0;
          max-width: 720px;
          color: #64748b;
          font-size: 14px;
          line-height: 1.6;
        }

        /* KPI Grid */
        .pp-ranking-stats {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
          gap: 16px;
        }

        /* Chart wrapper */
        .pp-chart-card {
          background: #ffffff;
          border: 1px solid #e2e8f0;
          border-radius: 14px;
          padding: 16px 12px 8px;
          box-shadow: 0 2px 10px rgba(7, 24, 37, 0.03);
        }

        /* Ranking table / list */
        .pp-ranking-table-wrap {
          width: 100%;
          overflow-x: auto;
          background: #ffffff;
          border: 1px solid #e2e8f0;
          border-radius: 14px;
          box-shadow: 0 2px 10px rgba(7, 24, 37, 0.03);
        }

        .pp-ranking-table {
          width: 100%;
          border-collapse: collapse;
          min-width: 640px;
        }

        .pp-ranking-table thead th {
          text-align: left;
          padding: 13px 16px;
          font-size: 11.5px;
          font-weight: 700;
          text-transform: uppercase;
          letter-spacing: 0.6px;
          color: #64748b;
          background: #f8fafc;
          border-bottom: 1px solid #e2e8f0;
        }

        .pp-ranking-table thead th.num,
        .pp-ranking-table tbody td.num {
          text-align: right;
        }

        .pp-ranking-table tbody tr {
          border-bottom: 1px solid #f1f5f9;
          transition: background 0.15s ease;
        }

        .pp-ranking-table tbody tr:last-child {
          border-bottom: none;
        }

        .pp-ranking-table tbody tr:hover {
          background: #f0fdfa;
        }

        .pp-ranking-table tbody td {
          padding: 14px 16px;
          vertical-align: middle;
          font-size: 14px;
          color: #0f172a;
        }

        .pp-rank-badge {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          width: 28px;
          height: 28px;
          border-radius: 8px;
          font-size: 12px;
          font-weight: 800;
          background: #f1f5f9;
          color: #475569;
        }

        .pp-rank-badge.top {
          background: #ccfbf1;
          color: #0f766e;
        }

        .pp-company-cell {
          display: flex;
          flex-direction: column;
          gap: 3px;
        }

        .pp-company-cell strong {
          font-size: 14.5px;
          color: #071825;
        }

        .pp-company-cell span {
          font-size: 12px;
          color: #64748b;
        }

        .pp-metric-pill {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          min-width: 54px;
          padding: 4px 10px;
          border-radius: 999px;
          font-size: 12.5px;
          font-weight: 700;
        }

        .pp-metric-overall {
          background: #f0fdfa;
          color: #0f766e;
          border: 1px solid #99f6e4;
        }

        .pp-metric-quality {
          background: #eff6ff;
          color: #1d4ed8;
          border: 1px solid #bfdbfe;
        }

        .pp-metric-delivery {
          background: #fffbeb;
          color: #b45309;
          border: 1px solid #fde68a;
        }

        .pp-metric-returns {
          background: #fef2f2;
          color: #b91c1c;
          border: 1px solid #fecaca;
        }

        @media (max-width: 640px) {
          .pp-chart-card {
            padding: 12px 6px 6px;
          }
        }
      `}</style>

      <div className="pp-ranking-header">
        <span className="eyebrow">VERIFIED COMPANY PREFERENCES</span>
        <h1>Company ranking</h1>
        <p>
          Based only on verified buyer recommendations and acceptance events from stored sample transactions.
        </p>
      </div>

      {error && (
        <div className="banner banner-error" role="alert">
          {error}
        </div>
      )}

      <div className="pp-ranking-stats">
        <StatCard icon={CheckCircle2} label="Verified sellers" value={ranking.length} />
        <StatCard icon={BarChart3} label="Verified events" value={totalEvents} />
        <StatCard
          icon={Award}
          label="Top seller"
          value={ranking.length ? ranking[0].name : '—'}
        />
      </div>

      <Section
        title="Quality, delivery and return indicators"
        subtitle="No product demand forecasting, bulk aggregation or production recommendations."
      >
        {loading ? (
          <Loading />
        ) : !chartData.length ? (
          <EmptyState
            title="No verified feedback yet"
            description="Ranking appears after buyers accept orders and submit verified recommendations."
          />
        ) : (
          <div className="pp-chart-card">
            <ResponsiveContainer width="100%" height={360}>
              <BarChart data={chartData} margin={{ top: 20, right: 20, left: 0, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fill: '#475569', fontSize: 12 }} />
                <YAxis domain={[0, 5]} tick={{ fill: '#475569', fontSize: 12 }} />
                <Tooltip
                  contentStyle={{
                    borderRadius: '10px',
                    border: '1px solid #e2e8f0',
                    boxShadow: '0 8px 24px rgba(7,24,37,0.08)',
                  }}
                />
                <Legend wrapperStyle={{ paddingTop: '12px' }} />
                <Bar dataKey="rating" fill="#0f766e" name="Overall rating" radius={[4, 4, 0, 0]} />
                <Bar dataKey="quality" fill="#2563eb" name="Quality" radius={[4, 4, 0, 0]} />
                <Bar dataKey="delivery" fill="#f59e0b" name="Delivery" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Section>

      <Section title="Ranking table" subtitle="Verified seller metrics aligned side-by-side.">
        {!ranking.length ? (
          <EmptyState title="No ranking data" />
        ) : (
          <div className="pp-ranking-table-wrap">
            <table className="pp-ranking-table">
              <thead>
                <tr>
                  <th style={{ width: '64px' }}>Rank</th>
                  <th>Company</th>
                  <th className="num">Overall</th>
                  <th className="num">Quality</th>
                  <th className="num">Delivery</th>
                  <th className="num">Returns</th>
                </tr>
              </thead>
              <tbody>
                {ranking.map((item, idx) => (
                  <tr key={`${item.company_id}-${item.seller_id}`}>
                    <td>
                      <span className={`pp-rank-badge ${idx === 0 ? 'top' : ''}`}>
                        #{idx + 1}
                      </span>
                    </td>
                    <td>
                      <div className="pp-company-cell">
                        <strong>{item.name}</strong>
                        <span>{item.verified_events} verified event(s)</span>
                      </div>
                    </td>
                    <td className="num">
                      <span className="pp-metric-pill pp-metric-overall">{item.rating}</span>
                    </td>
                    <td className="num">
                      <span className="pp-metric-pill pp-metric-quality">{item.quality}</span>
                    </td>
                    <td className="num">
                      <span className="pp-metric-pill pp-metric-delivery">{item.delivery}</span>
                    </td>
                    <td className="num">
                      <span className="pp-metric-pill pp-metric-returns">{item.return_rate}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  )
}