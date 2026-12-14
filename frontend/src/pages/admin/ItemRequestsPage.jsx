import { useEffect, useState } from 'react'
import { decideItemRequest, getItemRequests } from '../../api/admin'
import { nameOf } from '../../utils/format'
import './ItemRequestsPage.css'

const STATUSES = [
  ['요청', '처리 대기'],
  ['', '전체'],
  ['반영', '반영'],
  ['거절', '거절'],
]
const STATUS_BADGE = { 요청: 'badge-amber', 반영: 'badge-green', 거절: 'badge-gray' }
const when = (dt) => dt.slice(0, 16).replace('T', ' ')

// admin 품종 추가 요청: 거래처가 요청한 품종을 반영(진행 중 계약에 추천가로 추가) 또는 거절
function ItemRequestsPage() {
  const [status, setStatus] = useState('요청')
  const [rows, setRows] = useState(null)
  const [replies, setReplies] = useState({}) // { 요청 번호: 답 }
  const [busyId, setBusyId] = useState(null)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let ignore = false
    getItemRequests(status)
      .then((r) => !ignore && setRows(r))
      .catch((e) => !ignore && setError(e.message))
    return () => {
      ignore = true
    }
  }, [status, version])

  async function decide(r, action) {
    const reply = (replies[r.request_id] ?? '').trim()
    if (action === '거절' && !reply && !window.confirm('거절 사유 없이 거절할까요?')) return
    setBusyId(r.request_id)
    setError('')
    try {
      await decideItemRequest(r.request_id, { action, reply: reply || null })
      setNotice(
        action === '반영'
          ? `${r.client_name} 진행 중 계약에 ${nameOf(r)}을(를) 추천가로 넣었습니다. 가격은 가격 계약 화면에서 고칠 수 있습니다.`
          : `${r.client_name}의 ${nameOf(r)} 요청을 거절했습니다.`,
      )
      setVersion((v) => v + 1)
    } catch (e) {
      setError(`${nameOf(r)}: ${e.message}`)
    }
    setBusyId(null)
  }

  return (
    <div className="item-requests">
      <p className="notice">
        반영하면 그 거래처의 진행 중 계약에 오늘 추천가로 품종을 넣습니다 (가격 계약의 '품종 추가'와 같은 계산). 다음 계약 초안에는 들어가지 않으니 초안이
        있으면 따로 추가하세요.
      </p>
      <div className="item-requests-status" role="group" aria-label="상태">
        {STATUSES.map(([v, label]) => (
          <button key={label} type="button" className={v === status ? 'btn btn-primary' : 'btn'} aria-pressed={v === status} onClick={() => setStatus(v)}>
            {label}
          </button>
        ))}
      </div>
      {notice && (
        <p role="status" className="banner banner-blue">
          {notice}
        </p>
      )}
      {error && (
        <p role="alert" className="banner banner-red">
          {error}
        </p>
      )}

      {!rows ? (
        <p>불러오는 중…</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>요청일</th>
                <th>거래처</th>
                <th>품종</th>
                <th>남긴 말</th>
                <th>상태</th>
                <th>답 · 처리</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.request_id}>
                  <td className="notice">{when(r.requested_at)}</td>
                  <td>{r.client_name}</td>
                  <td>
                    {nameOf(r)} <span className="notice">{r.category}</span>
                  </td>
                  <td className="notice">{r.memo ?? '-'}</td>
                  <td>
                    <span className={`badge ${STATUS_BADGE[r.status]}`}>{r.status}</span>
                  </td>
                  <td>
                    {r.status === '요청' ? (
                      <div className="item-requests-actions">
                        <input
                          className="input"
                          maxLength={200}
                          placeholder="거래처에 보일 답 (선택)"
                          aria-label={`${nameOf(r)} 요청 답`}
                          value={replies[r.request_id] ?? ''}
                          onChange={(e) => setReplies({ ...replies, [r.request_id]: e.target.value })}
                        />
                        <button type="button" className="btn btn-primary btn-sm" disabled={busyId === r.request_id} onClick={() => decide(r, '반영')}>
                          반영
                        </button>
                        <button type="button" className="btn btn-danger btn-sm" disabled={busyId === r.request_id} onClick={() => decide(r, '거절')}>
                          거절
                        </button>
                      </div>
                    ) : (
                      <span className="notice">
                        {r.reply ?? '-'} {r.handled_at && `(${when(r.handled_at)})`}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
              {rows.length === 0 && (
                <tr>
                  <td colSpan="6">{status === '요청' ? '처리할 요청이 없습니다' : '요청이 없습니다'}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

export default ItemRequestsPage
