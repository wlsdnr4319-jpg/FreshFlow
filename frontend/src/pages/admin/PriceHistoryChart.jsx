import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmt, nameOf } from '../../utils/format'

const won = (v) => `${fmt(v)}원`
const tickStyle = { fill: 'var(--color-text-sub)', fontSize: 12 }

// API 42 경락가 이력 선그래프. 점선 기준선: P7(추천가 근거)·P3(시세 이탈 근거)·계약가
function PriceHistoryChart({ line, data, onClose }) {
  const refs = [
    { y: data.p7, name: 'P7', color: 'var(--color-primary)' },
    data.p3 != null && { y: data.p3, name: 'P3', color: 'var(--color-warning)' },
    line.is_active === 1 && { y: line.unit_price, name: '계약가', color: 'var(--color-down)' },
  ].filter(Boolean)

  return (
    <div className="contract-chart">
      <h3>
        {nameOf(line)} 경락가 <span className="notice">{data.market} · 최근 30일</span>
      </h3>
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={data.prices} margin={{ top: 8, right: 56, bottom: 0, left: 8 }}>
          <CartesianGrid vertical={false} stroke="var(--color-border)" />
          <XAxis dataKey="price_date" tickFormatter={(d) => d.slice(5)} tick={tickStyle} />
          <YAxis tickFormatter={fmt} tick={tickStyle} width={64} domain={['auto', 'auto']} />
          <Tooltip formatter={(v) => [won(v), '경락가']} labelFormatter={(d) => d} />
          <Line dataKey="price" stroke="var(--color-text)" strokeWidth={2} dot={false} isAnimationActive={false} />
          {refs.map((r) => (
            <ReferenceLine
              key={r.name}
              y={r.y}
              stroke={r.color}
              strokeDasharray="4 4"
              ifOverflow="extendDomain"
              label={{ value: r.name, position: 'right', fill: r.color, fontSize: 12 }}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
      <p className="notice">
        {refs.map((r) => `${r.name} ${won(r.y)}`).join(' · ')} — P7 = 최근 7일 평균(추천가 근거), P3 = 최근 3일 평균(× 1.1 이 계약가를 넘으면 시세 이탈 알림)
      </p>
      <button type="button" className="btn btn-sm" onClick={onClose}>
        그래프 닫기
      </button>
    </div>
  )
}

export default PriceHistoryChart