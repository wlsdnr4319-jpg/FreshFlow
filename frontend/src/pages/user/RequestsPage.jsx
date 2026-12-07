import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { createItemRequest, getItemRequests, getRequestableItems } from '../../api/user'
import { CATEGORIES, keyOf, matchesKorean, nameOf } from '../../utils/format'
import './RequestsPage.css'

const STATUS_BADGE = { 요청: 'badge-amber', 반영: 'badge-green', 거절: 'badge-gray' }
const MEMO_MAX = 200
const when = (dt) => dt.slice(0, 16).replace('T', ' ')

// user 품종 추가 요청: 지금 계약에 없는(공급 가능한) 품종을 골라 요청, 내 요청과 담당자 답
function RequestsPage() {
  const [params] = useSearchParams() // 주문하기 검색에서 오면 ?q=검색어
  const [items, setItems] = useState(null)
  const [mine, setMine] = useState([])
  const [category, setCategory] = useState('전체')
  const [q, setQ] = useState(() => params.get('q') ?? '')
  const [target, setTarget] = useState(null) // 요청 창에 띄운 품종
  const [memo, setMemo] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [version, setVersion] = useState(0)
  const dialog = useRef(null)

  useEffect(() => {
    let ignore = false
    Promise.all([getRequestableItems(), getItemRequests()])
      .then(([r, m]) => {
        if (ignore) return
        setItems(r)
        setMine(m)
      })
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [version])

  function open(it) {
    setTarget(it)
    setMemo('')
    setError('')
    dialog.current.showModal()
  }

  async function submit() {
    setBusy(true)
    setError('')
    try {
      await createItemRequest({ item_code: target.item_code, kind_code: target.kind_code, memo: memo.trim() || null })
      dialog.current.close()
      setNotice(`${nameOf(target)} 추가를 요청했습니다. 담당자가 반영하면 주문하기에 나타납니다.`)
      setVersion((v) => v + 1)
    } catch (e) {
      setError(e.message)
    }
    setBusy(false)
  }

  if (error && !items) return <p role="alert" className="banner banner-red">불러오지 못했습니다: {error}</p>
  if (!items) return <p>불러오는 중…</p>

  const shown = items.filter((it) => (category === '전체' || it.category === category) && matchesKorean(nameOf(it), q))
  const pending = mine.filter((r) => r.status === '요청').length

  return (
    <div className="requests">
      <p className="notice">
        지금 계약에 없는 품종을 담당자에게 요청합니다. 반영되면 이번 계약에 추가되어 바로 주문할 수 있습니다. 목록은 지금 공급할 수 있는 품종만 보여 줍니다.
      </p>
      {notice && (
        <p role="status" className="banner banner-blue">
          {notice}
        </p>
      )}

      <section>
        <h2>
          내 요청 <span className="notice">{pending ? `처리 대기 ${pending}건` : '처리 대기 없음'}</span>
        </h2>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>요청일</th>
                <th>품종</th>
                <th className="hide-mobile">남긴 말</th>
                <th>상태</th>
                <th>담당자 답</th>
              </tr>
            </thead>
            <tbody>
              {mine.map((r) => (
                <tr key={r.request_id}>
                  <td className="notice">{when(r.requested_at)}</td>
                  <td>{nameOf(r)}</td>
                  <td className="notice hide-mobile">{r.memo ?? '-'}</td>
                  <td>
                    <span className={`badge ${STATUS_BADGE[r.status]}`}>{r.status === '요청' ? '확인 중' : r.status}</span>
                  </td>
                  <td className="notice">{r.reply ?? (r.handled_at ? '-' : '')}</td>
                </tr>
              ))}
              {mine.length === 0 && (
                <tr>
                  <td colSpan="5">아직 요청한 품종이 없습니다</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section>
        <h2>
          요청할 수 있는 품종 <span className="notice">{items.length}개</span>
        </h2>
        <div className="requests-filters">
          {CATEGORIES.map((c) => (
            <button key={c} type="button" className={c === category ? 'btn btn-primary' : 'btn'} aria-pressed={c === category} onClick={() => setCategory(c)}>
              {c}
            </button>
          ))}
          <input className="input" type="search" placeholder="품종명·초성 검색" aria-label="품종 검색" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>품종</th>
                <th>분류</th>
                <th>요청</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((it) => (
                <tr key={keyOf(it)}>
                  <td>{nameOf(it)}</td>
                  <td className="notice">{it.category}</td>
                  <td>
                    {it.requested ? (
                      <span className="badge badge-amber">요청함</span>
                    ) : (
                      <button type="button" className="btn btn-sm" onClick={() => open(it)}>
                        추가 요청
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {shown.length === 0 && (
                <tr>
                  <td colSpan="3">
                    {q.trim() ? `'${q.trim()}'은(는) 이미 계약에 있거나 지금 공급할 수 없는 품종입니다` : '요청할 수 있는 품종이 없습니다'}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <dialog ref={dialog} className="requests-dialog" aria-labelledby="requests-dialog-title">
        <h2 id="requests-dialog-title">품종 추가 요청</h2>
        {target && (
          <p>
            <strong>{nameOf(target)}</strong> <span className="notice">{target.category}</span>
          </p>
        )}
        <label className="requests-memo">
          담당자에게 남길 말 (선택)
          <textarea
            className="input"
            rows="3"
            maxLength={MEMO_MAX}
            placeholder="예: 주 2회, 한 번에 20kg 정도 필요합니다"
            value={memo}
            onChange={(e) => setMemo(e.target.value)}
          />
          <span className="notice">
            {memo.length}/{MEMO_MAX}
          </span>
        </label>
        <p className="notice">가격은 담당자가 정해서 계약에 넣습니다.</p>
        {error && (
          <p role="alert" className="banner banner-red">
            {error}
          </p>
        )}
        <div className="requests-dialog-actions">
          <button type="button" className="btn" onClick={() => dialog.current.close()}>
            돌아가기
          </button>
          <button type="button" className="btn btn-primary" disabled={busy} onClick={submit}>
            {busy ? '요청 중…' : '요청하기'}
          </button>
        </div>
      </dialog>
    </div>
  )
}

export default RequestsPage
