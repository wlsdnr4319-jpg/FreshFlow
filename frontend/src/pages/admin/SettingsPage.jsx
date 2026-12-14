import { useEffect, useState } from 'react'
import { getSettings, setBaseDate, updateSettings } from '../../api/settings'
import { useAuth } from '../../auth/AuthContext'
import { addDays } from '../../utils/format'
import './SettingsPage.css'

const RATES = [
  ['base_margin', '기본 수익률', '거래처 추천가에 붙는 기본 수익률 (거래처 조정값은 거래처 관리에서)'],
  ['min_margin', '최소 수익률', '시세 이탈 알림 기준. 지금 수익률이 이보다 낮아지면 알린다'],
  ['safety_rate', '안전 재고 비율', '발주량 추천 = 내일 예측 판매량 × (1 + 이 비율) − 쓸 수 있는 재고'],
]
// 서버는 소수 넷째 자리까지 저장한다 (0.0333) → 화면은 % 소수 둘째 자리까지 (3.33)
const toPct = (rate) => String(Math.round(rate * 10000) / 100) // 0.25 → '25'
const toRate = (pct) => Math.round(Number(pct) * 100) / 10000 // '25' → 0.25
const isPct = (v) => v !== '' && Number.isFinite(Number(v)) && Number(v) >= 0 && Number(v) <= 100

const weekday = (date) => '일월화수목금토'[new Date(date).getUTCDay()]

// 기준 날짜가 들어 있는 계약 기간: 첫 시작일부터 주기(14일)씩 끊는다
function currentPeriod({ contract_start, contract_cycle_days: cycle, base_date }) {
  const days = Math.round((new Date(base_date) - new Date(contract_start)) / 86400000)
  const start = addDays(contract_start, Math.floor(days / cycle) * cycle)
  return [start, addDays(start, cycle - 1)]
}

// SCR-10 설정 (API 13·14·15)
function SettingsPage() {
  const { reloadAccount } = useAuth()
  const [settings, setSettings] = useState(null)
  const [form, setForm] = useState(null) // 화면 % 값 { base_margin: '25', … }
  const [target, setTarget] = useState('') // 옮길 기준 날짜
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [version, setVersion] = useState(0) // 처리 뒤 올려서 설정을 다시 받는다

  useEffect(() => {
    let ignore = false
    getSettings()
      .then((s) => {
        if (ignore) return
        setSettings(s)
        setForm(Object.fromEntries(RATES.map(([key]) => [key, toPct(s[key])])))
        setTarget(addDays(s.base_date, 1))
      })
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [version])

  // 처리 공통: task 가 돌려준 문구를 띄우고 설정을 다시 받는다
  async function run(task) {
    setBusy(true)
    setError('')
    setMessage('')
    try {
      setMessage(await task())
      setVersion((v) => v + 1)
    } catch (e) {
      setError(e.message)
    }
    setBusy(false)
  }

  if (error && !settings) return <p className="banner banner-red">설정을 불러오지 못했습니다: {error}</p>
  if (!settings) return <p>불러오는 중…</p>

  const changed = RATES.filter(([key]) => toRate(form[key]) !== settings[key])
  const formOk = RATES.every(([key]) => isPct(form[key]))
  const [periodStart, periodEnd] = currentPeriod(settings)
  const tomorrow = addDays(settings.base_date, 1)

  function saveRates(e) {
    e.preventDefault()
    run(async () => {
      await updateSettings(Object.fromEntries(changed.map(([key]) => [key, toRate(form[key])])))
      return `${changed.map(([, label]) => label).join('·')}을(를) 저장했습니다. 다음에 만드는 계약·추천부터 반영됩니다`
    })
  }

  function moveDate(date) {
    const msg = `기준 날짜를 ${date} (${weekday(date)})로 옮길까요?\n소비기한이 지난 입고 건은 폐기되고, 되돌릴 수 없습니다.`
    if (!window.confirm(msg)) return
    run(async () => {
      const r = await setBaseDate(date)
      await reloadAccount() // 상단 기준일 칩을 새 날짜로
      const replay = r.orders_added || r.lots_added || r.orders_shipped || r.contracts_confirmed // 시연 DB 만
        ? `. 시연 데이터: 입고 ${r.lots_added}건, 주문 ${r.orders_added}건, 출고 ${r.orders_shipped}건${r.ship_failed ? `(재고 부족 ${r.ship_failed}건은 접수로 남김)` : ''}, 계약 자동 확정 ${r.contracts_confirmed}건`
        : ''
      return `기준 날짜를 ${r.base_date}로 옮겼습니다. 계약 초안 ${r.drafts_created}건 생성, 입고 ${r.lots_discarded}건(${r.discarded_qty}kg) 폐기${replay}`
    })
  }

  return (
    <div className="settings">
      {message && (
        <p role="status" className="banner banner-blue">
          {message}
        </p>
      )}
      {error && <p className="banner banner-red">{error}</p>}

      <section className="settings-card">
        <h2>기준 날짜</h2>
        <p className="notice">시연용 '오늘'입니다. 앞으로만 옮길 수 있습니다. 처음부터 다시 하려면 DB를 다시 적재합니다.</p>
        <p className="settings-date">
          {settings.base_date} ({weekday(settings.base_date)})
        </p>
        <div className="settings-row">
          <button type="button" className="btn btn-primary" disabled={busy} onClick={() => moveDate(tomorrow)}>
            하루 넘기기 ({tomorrow.slice(5)})
          </button>
          <span className="notice">또는</span>
          <input
            className="input"
            type="date"
            aria-label="옮길 기준 날짜"
            min={tomorrow}
            value={target}
            onChange={(e) => setTarget(e.target.value)}
          />
          <button type="button" className="btn" disabled={busy || !target || target < tomorrow} onClick={() => moveDate(target)}>
            이 날짜로
          </button>
        </div>
        <p className="notice">
          옮기면 서버가 바로 ① 소비기한이 지난 입고 건 폐기 ② 3일 안에 시작하는 계약의 초안 만들기를 합니다. 알림·예측·추천은 새 날짜로 다시
          계산됩니다.
        </p>
      </section>

      <form className="settings-card" onSubmit={saveRates}>
        <h2>기본 설정</h2>
        <div className="settings-grid">
          {RATES.map(([key, label, help]) => (
            <label key={key}>
              <span>{label}</span>
              <span className="settings-input">
                <input
                  className="input"
                  type="number"
                  min="0"
                  max="100"
                  step="0.01"
                  value={form[key]}
                  onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                />
                %
              </span>
              <span className="notice">{help}</span>
            </label>
          ))}
        </div>
        <p className="notice">
          계약 주기: {settings.contract_start}부터 {settings.contract_cycle_days}일마다 · 지금 기간 {periodStart} ~ {periodEnd}
        </p>
        <button type="submit" className="btn btn-primary" disabled={busy || !formOk || changed.length === 0}>
          설정 저장
        </button>
      </form>
    </div>
  )
}

export default SettingsPage
