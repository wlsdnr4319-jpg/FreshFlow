import { useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Line,
  LineChart,
} from 'recharts'
import { fmt } from '../../utils/format'

const won = (v) => `${fmt(v)}원`
// 축·막대 끝 숫자는 짧게: 1억 이상은 '1.8억', 그 아래는 '2,400만'
const short = (v) => (v >= 1e8 ? `${(v / 1e8).toFixed(1)}억` : `${fmt(Math.round(v / 10000))}만`)
const textStyle = { color: 'var(--color-text)' } // 글자는 분류 색 말고 글자 색으로
const tickStyle = { fill: 'var(--color-text-sub)', fontSize: 12 }

// API 는 [{ period, key, sales_amount }] 한 줄씩 → 차트는 기간 한 줄에 분류별 칸
function pivot(sales) {
  const byPeriod = new Map()
  for (const r of sales) {
    const row = byPeriod.get(r.period) ?? { period: r.period }
    row[r.key] = r.sales_amount
    byPeriod.set(r.period, row)
  }
  // 받은 순서와 상관없이 과거 → 최근 (주문 목록은 최근 것부터 온다)
  return [...byPeriod.values()].sort((a, b) => a.period.localeCompare(b.period))
}

// 세로축 눈금을 0·500만·1,000만처럼 딱 떨어지게: 간격은 1·2·5 × 10ⁿ 중 하나
function niceTicks(max, count = 5) {
  if (!max) return [0]
  const raw = max / count
  const pow = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 5, 10].find((m) => m * pow >= raw) * pow
  return Array.from({ length: Math.ceil(max / step) + 1 }, (_, i) => i * step)
}

// series: [{ key, name, color }] — 분류별이면 분류 5개, 거래처별이면 거래처들
export function SalesChart({ sales, series }) {
  const [hidden, setHidden] = useState(() => new Set()) // 끈 선의 key
  const rows = pivot(sales)
  const shown = series.filter((s) => !hidden.has(s.key))
  const ticks = niceTicks(Math.max(0, ...rows.flatMap((r) => shown.map((s) => r[s.key] ?? 0))))

  function toggle(key) {
    setHidden((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  return (
    <>
      <ResponsiveContainer width="100%" height={280}>
        <LineChart data={rows} margin={{ top: 8, right: 8, left: 8, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--color-border)" />
          <XAxis
            dataKey="period"
            tickFormatter={(d) => d.slice(5)}
            tick={tickStyle}
            tickLine={false}
            axisLine={{ stroke: 'var(--color-border)' }}
          />
          <YAxis
            ticks={ticks}
            domain={[0, ticks.at(-1)]}
            tickFormatter={short}
            tick={tickStyle}
            tickLine={false}
            axisLine={false}
            width={56}
          />
          <Tooltip formatter={won} itemStyle={textStyle} />
          {series.map((s) => (
            <Line
              key={s.key}
              dataKey={s.key}
              name={s.name}
              stroke={s.color}
              strokeWidth={2}
              dot={false}
              hide={hidden.has(s.key)}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>

      <div className="chart-toggles">
        {series.map((s) => (
          <button
            key={s.key}
            type="button"
            className="btn"
            aria-pressed={!hidden.has(s.key)}
            onClick={() => toggle(s.key)}
          >
            <span className="swatch" style={{ background: s.color }} />
            {s.name}
          </button>
        ))}
      </div>

      <details>
        <summary>표로 보기</summary>
        <table className="table">
          <thead>
            <tr>
              <th>기간</th>
              {series.map((s) => (
                <th key={s.key} className="num">
                  {s.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.period}>
                <td>{r.period}</td>
                {series.map((s) => (
                  <td key={s.key} className="num">
                    {fmt(r[s.key] ?? 0)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </>
  )
}

export function ClientSalesChart({ clients }) {
  return (
    <ResponsiveContainer width="100%" height={clients.length * 48 + 16}>
      <BarChart data={clients} layout="vertical" margin={{ top: 8, right: 64, left: 8, bottom: 8 }}>
        <XAxis type="number" hide />
        <YAxis
          type="category"
          dataKey="name"
          tick={{ fill: 'var(--color-text)', fontSize: 13 }}
          tickLine={false}
          axisLine={false}
          width={80}
        />
        <Tooltip formatter={won} itemStyle={textStyle} cursor={{ fill: 'var(--color-bg)' }} />
        <Bar dataKey="sales_amount" name="매출" fill="var(--chart-1)" maxBarSize={24} radius={[0, 4, 4, 0]}>
          <LabelList dataKey="sales_amount" position="right" formatter={short} fill="var(--color-text)" fontSize={12} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}