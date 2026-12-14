import { useEffect, useState } from 'react'
import { downloadContractPdf, getMyContract, getMyContracts } from '../../api/user'
import { changeText, previousOf, priceChanges } from '../../utils/contracts'
import { saveBlob } from '../../utils/download'
import { CATEGORIES, fmt, keyOf, matchesKorean, nameOf } from '../../utils/format'
import './ContractsPage.css'

const LIST_SHOWN = 6 // 계약 목록은 최근 것 몇 개만 먼저
const STATE_BADGE = { '진행 중': 'badge-green', 예정: 'badge-blue', 종료: 'badge-gray' }
const mmdd = (date) => date.slice(5)
// 지난 계약 대비 보기
const MOVES = [
  ['', '전체'],
  ['up', '오른 품종'],
  ['down', '내린 품종'],
  ['new', '새 품종'],
]
const movedAs = (c) => (c.before == null ? 'new' : c.diff > 0 ? 'up' : c.diff < 0 ? 'down' : '')

// 품종 한 줄의 기간 중 변경 기록 → '12-03 4,200원 · 12-07 판매 중단'
const changesText = (history) =>
  history
    .slice(1)
    .map((h) => `${mmdd(h.valid_from)} ${h.is_active ? `${fmt(h.unit_price)}원` : '판매 중단'}`)
    .join(' · ')

// user 계약 내역: 위에 계약 목록, 고른 계약의 품종별 계약가·변경 기록, 계약서 PDF
function ContractsPage() {
  const [list, setList] = useState(null)
  const [showAll, setShowAll] = useState(false)
  const [selected, setSelected] = useState(null) // 고른 계약 번호
  const [detail, setDetail] = useState(null)
  const [prevDetail, setPrevDetail] = useState(null) // 고른 계약 바로 전 계약 상세 (가격 비교용)
  const [move, setMove] = useState('')
  const [category, setCategory] = useState('전체')
  const [q, setQ] = useState('')
  const [pdfBusy, setPdfBusy] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let ignore = false
    getMyContracts()
      .then((l) => {
        if (ignore) return
        setList(l)
        setSelected((l.find((c) => c.state === '진행 중') ?? l[0])?.contract_id ?? null)
      })
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [])

  useEffect(() => {
    if (!selected) return
    let ignore = false
    const prev = previousOf(list ?? [], selected)
    Promise.all([getMyContract(selected), prev ? getMyContract(prev.contract_id) : null])
      .then(([d, p]) => {
        if (ignore) return
        setDetail(d)
        setPrevDetail(p)
      })
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [selected, list])

  async function downloadPdf(contractId) {
    setError('')
    setPdfBusy(contractId)
    try {
      saveBlob(await downloadContractPdf(contractId), `계약서_${contractId}.pdf`)
    } catch (e) {
      setError(e.message)
    }
    setPdfBusy('')
  }

  if (error && !list) return <p role="alert" className="banner banner-red">계약 내역을 불러오지 못했습니다: {error}</p>
  if (!list) return <p>불러오는 중…</p>
  if (list.length === 0) return <p className="banner banner-amber">확정된 계약이 아직 없습니다.</p>

  const shownList = showAll ? list : list.slice(0, LIST_SHOWN)
  const current = detail?.contract_id === selected ? detail : null // 다른 계약을 고른 직후 예전 상세는 안 보인다
  // 지난 계약에 줄이 없으면(옛 데이터) 비교하지 않는다
  const hasPrev = prevDetail?.items.length > 0 && previousOf(list, selected)?.contract_id === prevDetail.contract_id
  const changes = priceChanges((current?.items ?? []).filter((it) => it.is_active), hasPrev ? prevDetail : null)
  const moveOf = (it) => (hasPrev && changes.has(keyOf(it)) ? movedAs(changes.get(keyOf(it))) : '')
  const moveCount = (m) => (current?.items ?? []).filter((it) => moveOf(it) === m).length
  const items = (current?.items ?? []).filter(
    (it) => (category === '전체' || it.category === category) && matchesKorean(nameOf(it), q) && (!move || moveOf(it) === move),
  )
  const changedCount = current?.items.filter((it) => it.history.length > 1).length ?? 0

  return (
    <div className="contracts">
      {error && (
        <p role="alert" className="banner banner-red">
          {error}
        </p>
      )}

      <section>
        <h2>계약 목록 <span className="notice">2주마다 새 계약 · 최근 계약부터</span></h2>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>계약번호</th>
                <th>계약 기간</th>
                <th>상태</th>
                <th className="num">품종 수</th>
                <th>계약서</th>
              </tr>
            </thead>
            <tbody>
              {shownList.map((c) => (
                <tr key={c.contract_id} className={c.contract_id === selected ? 'contracts-selected' : undefined}>
                  <td>
                    <button type="button" className="link-btn" aria-pressed={c.contract_id === selected} onClick={() => setSelected(c.contract_id)}>
                      {c.contract_id}
                    </button>
                  </td>
                  <td>
                    {c.start_date} ~ {c.end_date}
                  </td>
                  <td>
                    <span className={`badge ${STATE_BADGE[c.state]}`}>{c.state}</span>
                  </td>
                  <td className="num">{c.item_count ? `${c.item_count}개` : '-'}</td>
                  <td>
                    <button type="button" className="btn btn-sm" disabled={pdfBusy === c.contract_id} onClick={() => downloadPdf(c.contract_id)}>
                      {pdfBusy === c.contract_id ? '만드는 중…' : 'PDF 받기'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {list.length > LIST_SHOWN && (
          <button type="button" className="btn btn-sm contracts-more" onClick={() => setShowAll(!showAll)}>
            {showAll ? '최근 계약만 보기' : `지난 계약 ${list.length - LIST_SHOWN}건 더 보기`}
          </button>
        )}
      </section>

      <section>
        {!current ? (
          <p>불러오는 중…</p>
        ) : (
          <>
            <div className="contracts-head">
              <h2>
                {current.contract_id} <span className={`badge ${STATE_BADGE[current.state]}`}>{current.state}</span>
              </h2>
              <p className="notice">
                {current.start_date} ~ {current.end_date} · {current.as_of} 기준 계약가
                {changedCount > 0 && ` · 기간 중 가격이 바뀐 품종 ${changedCount}개`}
                {hasPrev && ` · 지난 계약(${prevDetail.start_date} ~ ${prevDetail.end_date}) 끝 값과 비교`}
              </p>
            </div>

            {current.items.length === 0 ? (
              <p className="banner banner-amber">이 계약에는 기록된 품종별 계약가가 없습니다.</p>
            ) : (
              <>
                <div className="contracts-filters">
                  {CATEGORIES.map((c) => (
                    <button key={c} type="button" className={c === category ? 'btn btn-primary' : 'btn'} aria-pressed={c === category} onClick={() => setCategory(c)}>
                      {c}
                    </button>
                  ))}
                  {hasPrev && (
                    <div className="contracts-moves" role="group" aria-label="지난 계약 대비">
                      {MOVES.map(([m, label]) => (
                        <button key={label} type="button" className={m === move ? 'btn btn-sm btn-primary' : 'btn btn-sm'} aria-pressed={m === move} onClick={() => setMove(m)}>
                          {label}
                          {m && ` ${moveCount(m)}`}
                        </button>
                      ))}
                    </div>
                  )}
                  <input
                    className="input"
                    type="search"
                    placeholder="품종명·초성 검색"
                    aria-label="품종 검색"
                    value={q}
                    onChange={(e) => setQ(e.target.value)}
                  />
                </div>
                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>분류</th>
                        <th>품종</th>
                        <th className="num">계약가(원/kg)</th>
                        {hasPrev && <th className="num">지난 계약 대비</th>}
                        <th>기간 중 변경</th>
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((it) => (
                        <tr key={keyOf(it)} className={it.is_active ? undefined : 'contracts-stopped'}>
                          <td className="notice">{it.category}</td>
                          <td>{nameOf(it)}</td>
                          <td className="num">{it.is_active ? fmt(it.unit_price) : <span className="badge badge-gray">판매 중단</span>}</td>
                          {hasPrev && (
                            <td className={`num contracts-move-${moveOf(it) || 'same'}`}>{it.is_active ? changeText(changes.get(keyOf(it))) : '-'}</td>
                          )}
                          <td className="notice">
                            {it.history.length > 1 ? `처음 ${fmt(it.history[0].unit_price)}원 → ${changesText(it.history)}` : '-'}
                          </td>
                        </tr>
                      ))}
                      {items.length === 0 && (
                        <tr>
                          <td colSpan={hasPrev ? 5 : 4}>찾는 품종이 없습니다</td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </>
        )}
      </section>
    </div>
  )
}

export default ContractsPage
