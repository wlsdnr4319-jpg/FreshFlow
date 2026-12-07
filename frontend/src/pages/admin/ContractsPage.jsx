import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { addToAllContracts, changeContract, getCandidates, getPriceHistory, confirmContract, getClients, getContract, getContracts, updateDraftLines } from '../../api/admin'
import { useAuth } from '../../auth/AuthContext'
import { fmt, keyOf, matchesKorean, nameOf } from '../../utils/format'
import './ContractsPage.css'
import PriceHistoryChart from './PriceHistoryChart'

const pct = (rate) => `${Math.round(rate * 1000) / 10}%`
const won = (n) => (n == null ? '-' : `${fmt(n)}원`)
const period = (c) => `${c.start_date.slice(5)}~${c.end_date.slice(5)}`

const P7_FALLBACK_TOOLTIP = '검증 결과 가격 변동이 작아 최근 7일 평균(P7)이 모델보다 정확하여 P7을 적용합니다'

function priceDelta(pred, recent) {
  if (pred == null || !recent) return null
  const diff = Math.round(((pred - recent) / recent) * 1000) / 10
  return {
    cls: diff > 0 ? 'is-up' : diff < 0 ? 'is-down' : 'is-flat',
    text: diff > 0 ? `▲${diff}%` : diff < 0 ? `▼${Math.abs(diff)}%` : '0%',
  }
}

function bufferClass(rate) {
  if (rate >= 0.2) return 'is-buf-high'
  if (rate >= 0.15) return 'is-buf-mid'
  return ''
}

function PredictedCell({ pred, recent }) {
  if (pred == null) {
    return (
      <span className="contract-p7-fallback" title={P7_FALLBACK_TOOLTIP}>
        <span>{won(recent)}</span>
        <span className="badge badge-gray">P7 기준</span>
      </span>
    )
  }
  const delta = priceDelta(pred, recent)
  return (
    <>
      <span>{won(pred)}</span>
      {delta && <span className={`contract-delta ${delta.cls}`}>{delta.text}</span>}
    </>
  )
}

const LINE_FILTERS = [
  ['all', '전체', () => true],
  ['predicted', 'P̂2 예측 적용', (l) => l.pred_price != null],
  ['volatile', '변동 큼', (l) => l.volatile === 1],
  ['modified', 'admin 수정', (l) => l.unit_price !== l.suggested_price],
  ['stopped', '판매 중단', (l) => l.is_active === 0],
]

// 계약 줄 표: 오늘(초안은 시작일) 적용되는 줄만 보여 준다. action 은 줄마다 끝 칸에 넣을 버튼 (3·4단계)
function LineTable({ contract, action, onPick, query = '', lineFilter = 'all' }) {
  const allLines = contract.lines.filter((l) => l.current)
  const filterFn = (LINE_FILTERS.find(([k]) => k === lineFilter) ?? LINE_FILTERS[0])[2]
  const lines = allLines.filter((l) => matchesKorean(nameOf(l), query) && filterFn(l))
  const total = allLines.length
  const predCount = allLines.filter((l) => l.pred_price != null).length
  const p7Count = total - predCount
  const upCount = allLines.filter((l) => l.pred_price != null && l.pred_price > l.recent_price).length
  const downCount = allLines.filter((l) => l.pred_price != null && l.pred_price < l.recent_price).length
  const highBufCount = allLines.filter((l) => l.buffer_rate >= 0.15).length
  const filtered = query.trim() !== '' || lineFilter !== 'all'

  return (
    <div>
      {total > 0 && (
        <div className="contract-summary">
          <span>
            총 <strong>{total}종</strong>
          </span>
          <span>
            P̂2 예측 <strong>{predCount}종</strong>
          </span>
          <span>
            P7 기준 <strong>{p7Count}종</strong>
          </span>
          <span className="is-up">
            상승 예상 <strong>{upCount}종</strong>
          </span>
          <span className="is-down">
            하락 예상 <strong>{downCount}종</strong>
          </span>
          {highBufCount > 0 && (
            <span className="is-buf-mid">
              완충분 15%↑ <strong>{highBufCount}종</strong>
            </span>
          )}
          {filtered && (
            <span className="contract-summary-filtered">
              표시 {lines.length} / {total}종
            </span>
          )}
        </div>
      )}
      <div className="table-wrap contract-table-wrap">
        <table className="table contract-table">
          <thead>
            <tr>
              <th>품종</th>
              <th className="num" title="최근 7일 평균 경락가">최근 7일가(P7)</th>
              <th className="num" title="2주차 예측 도매가">2주차 예측가(P̂2)</th>
              <th className="num">완충분</th>
              <th className="num col-sub">기준원가</th>
              <th className="num col-sub">추천가</th>
              <th className="num col-price">계약가</th>
              {action && <th className="col-actions">처리</th>}
            </tr>
          </thead>
          <tbody>
            {lines.map((l) => (
              <tr key={keyOf(l)} className={l.is_active === 0 ? 'is-stopped' : undefined}>
                <td>
                  <button type="button" className="link-btn" onClick={() => onPick(l)}>
                    {nameOf(l)}
                  </button>
                  {l.is_active === 0 && <span className="badge badge-gray">판매 중단</span>}
                  {l.volatile === 1 && <span className="badge badge-red">변동 큼</span>}
                  {l.unit_price !== l.suggested_price && <span className="badge badge-blue">admin 수정</span>}
                  {l.reason && (
                    <div className="contract-item-reason">
                      {l.valid_from.slice(5)} {l.reason}
                    </div>
                  )}
                </td>
                <td className="num">{won(l.recent_price)}</td>
                <td className="num">
                  <PredictedCell pred={l.pred_price} recent={l.recent_price} />
                </td>
                <td className={`num ${bufferClass(l.buffer_rate)}`}>{pct(l.buffer_rate)}</td>
                <td className="num col-sub">{won(l.base_cost)}</td>
                <td className="num col-sub">{won(l.suggested_price)}</td>
                <td className="num col-price">
                  <strong>{won(l.unit_price)}</strong>
                </td>
                {action && <td className="col-actions">{action(l)}</td>}
              </tr>
            ))}
            {lines.length === 0 && (
              <tr>
                <td colSpan={action ? 8 : 7}>{allLines.length === 0 ? '계약 품종이 없습니다' : '조건에 맞는 품종이 없습니다'}</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// 계약 뒤에 바꾼 기록 (시작일보다 늦게 적용된 줄)
function ChangeLog({ contract }) {
  const changes = contract.lines.filter((l) => l.valid_from > contract.start_date)
  if (changes.length === 0) return null
  return (
    <details className="contract-log">
      <summary>수정 기록 {changes.length}건</summary>
      <ul>
        {changes.map((l) => (
          <li key={`${keyOf(l)}-${l.valid_from}`}>
            {l.valid_from} {nameOf(l)} · {l.is_active ? `계약가 ${won(l.unit_price)}` : '판매 중단'} · {l.reason} ({l.changed_by})
          </li>
        ))}
      </ul>
    </details>
  )
}

// 추가 후보 표 (43번). action = 줄마다 처리 칸, children = 표 위에 넣을 것 (지금 계약은 사유 칸)
function CandidatePanel({ title, list, action, onClose, children }) {
  return (
    <div className="contract-candidates">
      <h3>{title}</h3>
      {children}
      <table className="table">
        <thead>
          <tr>
            <th>품종</th>
            <th className="num" title="최근 7일 평균 경락가">최근 7일가(P7)</th>
            <th className="num" title="2주차 예측 도매가">2주차 예측가(P̂2)</th>
            <th className="num">완충분</th>
            <th className="num">추천가</th>
            <th>처리</th>
          </tr>
        </thead>
        <tbody>
          {list.map((p) => (
            <tr key={keyOf(p)}>
              <td>
                {nameOf(p)}
                {p.stopped && <span className="badge badge-gray">판매 중단</span>}
                {p.volatile === 1 && <span className="badge badge-red">변동 큼</span>}
              </td>
              <td className="num">{won(p.recent_price)}</td>
              <td className="num">
                <PredictedCell pred={p.pred_price} recent={p.recent_price} />
              </td>
              <td className="num">{pct(p.buffer_rate)}</td>
              <td className="num">{won(p.suggested_price)}</td>
              <td>{action(p)}</td>
            </tr>
          ))}
          {list.length === 0 && (
            <tr>
              <td colSpan="6">넣을 후보가 없습니다</td>
            </tr>
          )}
        </tbody>
      </table>
      <button type="button" className="btn btn-sm" onClick={onClose}>
        후보 닫기
      </button>
    </div>
  )
}

function ContractsPage() {
  const { account } = useAuth()
  const [params] = useSearchParams()
  const today = account.base_date // 기준 날짜 (API 41)
  const [clients, setClients] = useState(null)
  const [clientId, setClientId] = useState('')
  const [current, setCurrent] = useState(null) // 지금 확정 계약 상세 (없으면 null)
  const [next, setNext] = useState(null) // 다음 기간 계약 상세 (초안 또는 확정, 없으면 null)
  const [sectionTab, setSectionTab] = useState('current') // 'current' | 'next'
  const [q, setQ] = useState('')
  const [lineFilter, setLineFilter] = useState('all')
  const [editing, setEditing] = useState(null) // 계약가를 고치는 줄 { key, value }
  const [message, setMessage] = useState(null) // { ok: boolean, text: string }
  const [loadError, setLoadError] = useState('')
  const [version, setVersion] = useState(0) // 처리 뒤 올려서 계약을 다시 받는다
  const [candidates, setCandidates] = useState(null) // 추가 후보 { contractId, list, reason }, null = 닫힘
  const [history, setHistory] = useState(null) // 경락가 이력 { line, data }, null = 닫힘

  useEffect(() => {
    const targetClient = params.get('client')
    getClients()
      .then((list) => {
        setClients(list)
        setClientId((id) => {
          if (id) return id
          if (targetClient && list.some((c) => c.client_id === targetClient)) return targetClient
          return list[0]?.client_id || ''
        })
      })
      .catch((e) => setLoadError(e.message))
  }, [params])

  useEffect(() => {
    if (!clientId) return
    let ignore = false // 거래처를 빨리 바꿀 때 늦게 온 예전 응답은 버린다
    setLoadError('')
    getContracts({ clientId })
      .then(async (list) => {
        const cur = list.find((c) => c.status === '확정' && c.start_date <= today && today <= c.end_date)
        const activeDraft = !cur ? list.find((c) => c.status === '초안' && c.start_date <= today && today <= c.end_date) : null
        const nxt = activeDraft ?? list.find((c) => c.start_date > today)
        const [curDetail, nextDetail] = await Promise.all([cur && getContract(cur.contract_id), nxt && getContract(nxt.contract_id)])
        if (ignore) return
        setCurrent(curDetail ?? null)
        setNext(nextDetail ?? null)
        if (!curDetail && nextDetail) setSectionTab('next')
        else if (curDetail && !nextDetail) setSectionTab('current')
      })
      .catch((e) => {
        if (!ignore) setLoadError(e.message)
      })
    return () => {
      ignore = true
    }
  }, [clientId, today, version])

  // 처리 공통: task 가 돌려준 문구를 띄운다. 실패하면 입력칸을 그대로 둔다
  async function run(task) {
    try {
      setMessage({ ok: true, text: await task() })
      setEditing(null)
    } catch (e) {
      setMessage({ ok: false, text: e.message })
    }
    setVersion((v) => v + 1)
  }

  const lineKey = (l) => ({ item_code: l.item_code, kind_code: l.kind_code })
  const isPrice = (v) => Number.isInteger(Number(v)) && Number(v) > 0 // 원 단위 정수, 0보다 큼
  const lineId = (l) => `${l.contract_id}/${keyOf(l)}` // 지금 계약·초안에 같은 품종이 있어 계약 번호까지 붙인다

  // 후보 목록을 (다시) 받는다. 같은 계약이면 적어 둔 사유는 그대로 둔다
  async function loadCandidates(contractId) {
    const list = await getCandidates(contractId)
    setCandidates((c) => ({ contractId, list, reason: c?.contractId === contractId ? c.reason : '' }))
  }

  // 품종 이름을 누르면 최근 30일 경락가 (42번)
  function showHistory(l) {
    getPriceHistory(l.item_code, l.kind_code).then((data) => setHistory({ line: l, data }))
  }

  function savePrice(l) {
    run(async () => {
      await updateDraftLines(next.contract_id, [{ ...lineKey(l), unit_price: Number(editing.value) }])
      return `${nameOf(l)} 계약가를 ${won(Number(editing.value))}으로 바꿨습니다`
    })
  }

  function removeLine(l) {
    if (!window.confirm(`${nameOf(l)}을(를) 초안에서 뺄까요? 다시 넣으려면 추가 후보에서 고릅니다`)) return
    run(async () => {
      await updateDraftLines(next.contract_id, [{ ...lineKey(l), remove: true }])
      return `${nameOf(l)}을(를) 초안에서 뺐습니다`
    })
  }

  function confirmNext() {
    if (!window.confirm(`${next.contract_id} 초안을 확정할까요? 확정 뒤에는 줄을 고치거나 뺄 수 없습니다`)) return
    run(async () => {
      await confirmContract(next.contract_id)
      return `${next.contract_id}를 확정했습니다. ${next.start_date <= today ? '오늘' : next.start_date}부터 이 가격으로 주문을 받습니다`
    })
  }

  // 후보에서 고른 품종을 초안에 넣는다 (18번 add, 계약가는 추천가). 넣은 뒤 후보 목록도 새로 받는다
  function addToDraft(p) {
    run(async () => {
      await updateDraftLines(next.contract_id, [{ ...lineKey(p), add: true }])
      await loadCandidates(next.contract_id)
      return `${nameOf(p)}을(를) 추천가 ${won(p.suggested_price)}로 초안에 넣었습니다`
    })
  }

  // 초안 표 끝 칸: 계약가 고치기(그 줄에 입력칸) · 줄 빼기
  const draftAction = (l) =>
    editing?.key === lineId(l) ? (
      <span className="contract-edit">
        <input
          className="input"
          type="number"
          min="1"
          aria-label="새 계약가(원)"
          value={editing.value}
          onChange={(e) => setEditing({ ...editing, value: e.target.value })}
        />
        <button type="button" className="btn btn-primary btn-sm" disabled={!isPrice(editing.value)} onClick={() => savePrice(l)}>
          저장
        </button>
        <button type="button" className="btn btn-sm" onClick={() => setEditing(null)}>
          취소
        </button>
      </span>
    ) : (
      <span className="contract-edit">
        <button type="button" className="btn btn-sm" onClick={() => setEditing({ key: lineId(l), value: String(l.unit_price) })}>
          계약가 고치기
        </button>
        <button type="button" className="btn btn-sm btn-danger" onClick={() => removeLine(l)}>
          줄 빼기
        </button>
      </span>
    )
  
  function saveChange(l, change, doneText) {
    run(async () => {
      await changeContract(current.contract_id, { ...lineKey(l), ...change, reason: editing.reason.trim() })
      return `${nameOf(l)} ${doneText}. 오늘부터 적용되고, 이미 받은 주문은 그때 가격 그대로입니다`
    })
  }

  // 지금 확정 계약 표 끝 칸: 판매 중이면 '수정·중단', 중단이면 '재개'. 누르면 그 줄에 계약가·사유 칸이 열린다
  const currentAction = (l) => {
    if (editing?.key !== lineId(l)) {
      return (
        <button
          type="button"
          className="btn btn-sm"
          onClick={() => setEditing({ key: lineId(l), value: l.is_active ? String(l.unit_price) : '', reason: '' })}
        >
          {l.is_active ? '수정·중단' : '재개'}
        </button>
      )
    }
    const reasonOk = editing.reason.trim() !== ''
    return (
      <span className="contract-edit">
        <input
          className="input"
          type="number"
          min="1"
          aria-label="새 계약가(원)"
          placeholder={l.is_active ? undefined : '비우면 추천가'}
          value={editing.value}
          onChange={(e) => setEditing({ ...editing, value: e.target.value })}
        />
        <input
          className="input contract-reason"
          aria-label="사유"
          placeholder="사유 (필수)"
          value={editing.reason}
          onChange={(e) => setEditing({ ...editing, reason: e.target.value })}
        />
        {l.is_active === 1 ? (
          <>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={!reasonOk || !isPrice(editing.value)}
              onClick={() => saveChange(l, { unit_price: Number(editing.value) }, '계약가를 바꿨습니다')}
            >
              가격 저장
            </button>
            <button type="button" className="btn btn-danger btn-sm" disabled={!reasonOk} onClick={() => saveChange(l, { is_active: 0 }, '판매를 중단했습니다')}>
              판매 중단
            </button>
          </>
        ) : (
          <button
            type="button"
            className="btn btn-primary btn-sm"
            disabled={!reasonOk || (editing.value !== '' && !isPrice(editing.value))}
            onClick={() => saveChange(l, editing.value ? { unit_price: Number(editing.value) } : {}, '판매를 재개했습니다')}
          >
            재개
          </button>
        )}
        <button type="button" className="btn btn-sm" onClick={() => setEditing(null)}>
          취소
        </button>
      </span>
    )
  }

  // 지금 계약 후보: 이 계약에만 넣기·재개 (20번, 가격 없이 보내면 오늘 추천가)
  function addToCurrent(p) {
    run(async () => {
      await changeContract(current.contract_id, { ...lineKey(p), reason: candidates.reason.trim() })
      await loadCandidates(current.contract_id)
      return `${nameOf(p)}을(를) ${p.stopped ? '재개했습니다' : '이 계약에 넣었습니다'}. 오늘부터 주문할 수 있습니다`
    })
  }

  // 오늘 유효한 모든 확정 계약에 넣기 (21번). 이미 판매 중인 계약은 건너뛴다
  function addToAll(p) {
    if (!window.confirm(`${nameOf(p)}을(를) 지금 확정 계약이 있는 모든 거래처에 넣을까요? 계약가는 거래처별 추천가입니다`)) return
    run(async () => {
      const { added, skipped } = await addToAllContracts({ ...lineKey(p), reason: candidates.reason.trim() })
      await loadCandidates(current.contract_id)
      const resumed = added.filter((a) => a.resumed).length
      return `${nameOf(p)}: ${added.length}개 계약에 넣음 (그중 재개 ${resumed}개), 이미 판매 중인 ${skipped.length}개 계약은 건너뜀`
    })
  }

  const currentCandidateAction = (p) => {
    const reasonOk = candidates.reason.trim() !== ''
    return (
      <span className="contract-edit">
        <button type="button" className="btn btn-primary btn-sm" disabled={!reasonOk} onClick={() => addToCurrent(p)}>
          {p.stopped ? '이 계약 재개' : '이 계약에 넣기'}
        </button>
        <button type="button" className="btn btn-sm" disabled={!reasonOk} onClick={() => addToAll(p)}>
          모든 거래처에
        </button>
      </span>
    )
  }

  const draftCandidateAction = (p) => (
    <button type="button" className="btn btn-primary btn-sm" onClick={() => addToDraft(p)}>
      넣기
    </button>
  )

  if (loadError && !clients) return <p role="alert" className="banner banner-red">계약 정보를 불러오지 못했습니다: {loadError}</p>
  if (!clients) return <p>불러오는 중…</p>

  const currentCount = current ? current.lines.filter((l) => l.current).length : 0
  const nextCount = next ? next.lines.filter((l) => l.current).length : 0
  const isCurrentDraft = Boolean(next && next.start_date <= today)
  const nextLabel = isCurrentDraft ? '이번 기간 초안' : `다음 기간 ${next?.status ?? '계약'}`

  return (
    <div>
      {loadError && <p role="alert" className="banner banner-red">{loadError}</p>}

      <div className="contract-head">
        <select className="input" aria-label="거래처" value={clientId} onChange={(e) => {
            setClientId(e.target.value)
            setEditing(null)
            setMessage(null)
            setCandidates(null)
            setHistory(null)
          }}>
          {clients.map((c) => (
            <option key={c.client_id} value={c.client_id}>
              {c.name} ({c.client_id} · 수익률 {pct(c.applied_margin)})
            </option>
          ))}
        </select>
        {current && <span className="badge badge-green">지금 확정: {current.contract_id} ({period(current)})</span>}
        {next && (
          <span className={`badge ${next.status === '초안' ? 'badge-blue' : 'badge-green'}`}>
            {isCurrentDraft ? '이번 기간 초안' : `다음 ${next.status}`}: {next.contract_id} ({period(next)})
          </span>
        )}
      </div>

      <div className="contract-tabs" role="tablist" aria-label="계약 기간 구분">
        <button
          type="button"
          className={sectionTab === 'current' ? 'tab is-active' : 'tab'}
          aria-pressed={sectionTab === 'current'}
          onClick={() => setSectionTab('current')}
        >
          지금 확정 계약 ({currentCount}종)
        </button>
        <button
          type="button"
          className={sectionTab === 'next' ? 'tab is-active' : 'tab'}
          aria-pressed={sectionTab === 'next'}
          onClick={() => setSectionTab('next')}
        >
          {nextLabel} ({nextCount}종)
        </button>
      </div>

      <div className="contract-toolbar">
        {LINE_FILTERS.map(([key, label]) => (
          <button
            key={key}
            type="button"
            className={lineFilter === key ? 'btn btn-primary btn-sm' : 'btn btn-sm'}
            aria-pressed={lineFilter === key}
            onClick={() => setLineFilter(key)}
          >
            {label}
          </button>
        ))}
        <input
          className="input contract-search"
          type="search"
          placeholder="품종명·초성 검색 (예: 감자, ㄱㅈ)"
          aria-label="계약 품종 검색"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      </div>

      <details className="contract-formula">
        <summary>추천가 계산 기준 보기</summary>
        <p className="banner banner-blue">
          추천가 = MAX((P7 + P̂2 × (1 + 완충분)) ÷ 2 × (1 + 수익률), MAX(P7, P̂2) × 1.1)를 10원 단위로 반올림합니다. 모델을 쓰지 않는 품종은 P̂2 자리에 P7을 씁니다.
        </p>
      </details>

      {message && (
        <div role={message.ok ? 'status' : 'alert'} className={`banner contracts-msg ${message.ok ? 'banner-blue' : 'banner-red'}`}>
          <span>{message.text}</span>
          <button type="button" className="btn btn-sm" onClick={() => setMessage(null)}>
            닫기
          </button>
        </div>
      )}
      {history && <PriceHistoryChart line={history.line} data={history.data} onClose={() => setHistory(null)} />}

      {sectionTab === 'current' ? (
        <section className="contract-section">
          <h2>
            지금 확정 계약 {current && <span className="notice">{current.contract_id} · {period(current)}</span>}
          </h2>
          {current ? (
            <>
              <LineTable contract={current} action={currentAction} onPick={showHistory} query={q} lineFilter={lineFilter} />
              {candidates?.contractId === current.contract_id ? (
                <CandidatePanel
                  title="추가 후보 — 오늘 판매할 수 있는데 이 계약에서 판매 중이 아닌 품종"
                  list={candidates.list}
                  action={currentCandidateAction}
                  onClose={() => setCandidates(null)}
                >
                  <input
                    className="input contract-reason"
                    aria-label="추가 사유"
                    placeholder="사유 (필수, 예: 출하 시작)"
                    value={candidates.reason}
                    onChange={(e) => setCandidates({ ...candidates, reason: e.target.value })}
                  />
                </CandidatePanel>
              ) : (
                <button type="button" className="btn btn-sm contract-add" onClick={() => loadCandidates(current.contract_id)}>
                  + 품종 추가·재개
                </button>
              )}
              <ChangeLog contract={current} />
            </>
          ) : (
            <p className="notice">
              오늘 유효한 확정 계약이 없습니다. 이 거래처는 지금 주문할 수 없습니다.
              {isCurrentDraft && ' 오른쪽 [이번 기간 초안] 탭에서 초안을 확정해 주세요.'}
            </p>
          )}
        </section>
      ) : (
        <section className="contract-section">
          <h2>
            {nextLabel} {next && <span className="notice">{next.contract_id} · {period(next)}</span>}
            {next?.status === '초안' && (
              <button type="button" className="btn btn-primary btn-sm" onClick={confirmNext}>
                초안 확정
              </button>
            )}
          </h2>
          {next ? (
            <>
              <LineTable contract={next} action={next.status === '초안' ? draftAction : undefined} onPick={showHistory} query={q} lineFilter={lineFilter} />
              {next.status === '초안' &&
                (candidates?.contractId === next.contract_id ? (
                  <CandidatePanel
                    title="추가 후보 — 오늘 판매할 수 있는데 이 초안에 없는 품종"
                    list={candidates.list}
                    action={draftCandidateAction}
                    onClose={() => setCandidates(null)}
                  />
                ) : (
                  <button type="button" className="btn btn-sm contract-add" onClick={() => loadCandidates(next.contract_id)}>
                    + 품종 추가
                  </button>
                ))}
            </>
          ) : (
            <p className="notice">다음 기간 계약이 아직 없습니다. 시작 3일 전에 초안이 만들어집니다.</p>
          )}
        </section>
      )}
    </div>
  )
}

export default ContractsPage