import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { getOrderStats } from '../../api/user'
import { useAuth } from '../../auth/AuthContext'
import { saveCsv } from '../../utils/download'
import { addDays, CATEGORIES, fmt, keyOf, matchesKorean, nameOf } from '../../utils/format'
import './StatsPage.css'

const PERIODS = [
  ['최근 4주', 28],
  ['최근 3개월', 91],
  ['최근 6개월', 182],
  ['최근 1년', 365], // API 50 은 366일까지
]
const SORTS = [
  ['total_amount', '금액'],
  ['total_qty', '수량'],
  ['order_count', '주문 횟수'],
  ['last_date', '최근 주문'],
]
const tickStyle = { fill: 'var(--color-text-sub)', fontSize: 12 }
const won = (n) => (n >= 10000 ? `${fmt(Math.round(n / 10000))}만` : fmt(n))

// user 구매 통계: 기간 안 품종별 주문 횟수·수량·금액, 월별 금액
function StatsPage() {
  const { account } = useAuth()
  const [days, setDays] = useState(91)
  const [stats, setStats] = useState(null)
  const [category, setCategory] = useState('전체')
  const [q, setQ] = useState('')
  const [sort, setSort] = useState('total_amount')
  const [error, setError] = useState('')
  const from = addDays(account.base_date, -(days - 1))
  const to = account.base_date

  useEffect(() => {
    let ignore = false
    getOrderStats({ from, to })
      .then((s) => !ignore && setStats(s))
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [from, to])

  if (error && !stats) return <p role="alert" className="banner banner-red">통계를 불러오지 못했습니다: {error}</p>
  if (!stats) return <p>불러오는 중…</p>

  const current = stats.from_date === from ? stats : null // 기간을 바꾼 직후 예전 값은 흐리게
  const rows = stats.items
    .filter((it) => (category === '전체' || it.category === category) && matchesKorean(nameOf(it), q))
    .sort((a, b) => (sort === 'last_date' ? b.last_date.localeCompare(a.last_date) : b[sort] - a[sort]))
  const share = (it) => (stats.total_amount ? ((it.total_amount / stats.total_amount) * 100).toFixed(1) : '0.0')
  const months = stats.months.map((m) => ({ month: `${Number(m.month.slice(5))}월`, amount: m.amount }))

  function downloadCsv() {
    saveCsv(
      [
        ['분류', '품종', '주문 횟수', '총 수량(kg)', '총 금액(원)', '비중(%)', '마지막 주문일', '마지막 수량(kg)'],
        ...rows.map((it) => [it.category, nameOf(it), it.order_count, it.total_qty, it.total_amount, share(it), it.last_date, it.last_qty]),
      ],
      `구매통계_${stats.from_date}_${stats.to_date}.csv`,
    )
  }

  return (
    <div className={current ? 'stats' : 'stats is-loading'}>
      <div className="stats-periods" role="group" aria-label="기간">
        {PERIODS.map(([label, n]) => (
          <button key={label} type="button" className={n === days ? 'btn btn-sm btn-primary' : 'btn btn-sm'} aria-pressed={n === days} onClick={() => setDays(n)}>
            {label}
          </button>
        ))}
        <span className="notice">
          {stats.from_date} ~ {stats.to_date} · 취소 제외
        </span>
      </div>

      <div className="summary-cards">
        {[
          ['주문', `${fmt(stats.order_count)}건`],
          ['총 금액', `${fmt(stats.total_amount)}원`],
          ['주문한 품종', `${stats.items.length}개`],
        ].map(([title, value]) => (
          <section key={title} className="summary-card">
            <h2>{title}</h2>
            <p className="summary-value">{value}</p>
          </section>
        ))}
      </div>

      {months.length > 1 && (
        <section className="stats-chart">
          <h2>월별 주문 금액</h2>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={months} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="var(--color-border)" />
              <XAxis dataKey="month" tick={tickStyle} tickLine={false} axisLine={{ stroke: 'var(--color-border)' }} />
              <YAxis tickFormatter={won} tick={tickStyle} tickLine={false} axisLine={false} width={56} />
              <Tooltip formatter={(v) => [`${fmt(v)}원`, '주문 금액']} cursor={{ fill: 'var(--color-surface-sub)' }} />
              <Bar dataKey="amount" fill="var(--chart-1)" radius={[4, 4, 0, 0]} maxBarSize={48} />
            </BarChart>
          </ResponsiveContainer>
        </section>
      )}

      <section>
        <div className="stats-filters">
          {CATEGORIES.map((c) => (
            <button key={c} type="button" className={c === category ? 'btn btn-primary' : 'btn'} aria-pressed={c === category} onClick={() => setCategory(c)}>
              {c}
            </button>
          ))}
          <label className="stats-sort">
            정렬
            <select className="input" value={sort} onChange={(e) => setSort(e.target.value)}>
              {SORTS.map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <input className="input" type="search" placeholder="품종명·초성 검색" aria-label="품종 검색" value={q} onChange={(e) => setQ(e.target.value)} />
          <button type="button" className="btn btn-sm" disabled={rows.length === 0} onClick={downloadCsv}>
            CSV 받기
          </button>
        </div>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>품종</th>
                <th className="hide-mobile">분류</th>
                <th className="num">주문 횟수</th>
                <th className="num">총 수량</th>
                <th className="num">총 금액(원)</th>
                <th className="num hide-mobile">비중</th>
                <th className="num">마지막 주문</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((it) => (
                <tr key={keyOf(it)}>
                  <td>{nameOf(it)}</td>
                  <td className="notice hide-mobile">{it.category}</td>
                  <td className="num">{it.order_count}번</td>
                  <td className="num">{fmt(it.total_qty)}kg</td>
                  <td className="num">{fmt(it.total_amount)}</td>
                  <td className="num hide-mobile">
                    <span className="stats-share" style={{ '--share': `${share(it)}%` }}>
                      {share(it)}%
                    </span>
                  </td>
                  <td className="num notice">
                    {it.last_date.slice(5)} · {fmt(it.last_qty)}kg
                  </td>
                </tr>
              ))}
              {rows.length === 0 && (
                <tr>
                  <td colSpan="7">{stats.items.length ? '찾는 품종이 없습니다' : '이 기간에 주문이 없습니다'}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

export default StatsPage
