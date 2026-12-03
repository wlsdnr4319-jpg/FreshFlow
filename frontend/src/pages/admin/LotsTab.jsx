import { useEffect, useState } from 'react'
import { useAuth } from '../../auth/AuthContext'
import { addDays, fmt, nameOf } from '../../utils/format'
import { getLots, updateLotExpire, uploadLots } from '../../api/admin'

function LotsTab() {
  const { account } = useAuth()
  const [from, setFrom] = useState(() => addDays(account.base_date, -29)) // 기준 날짜 앞 30일
  const [to, setTo] = useState(account.base_date)
  const [remaining, setRemaining] = useState(true)
  const [version, setVersion] = useState(0) // 고치거나 올린 뒤 1 올려서 목록을 다시 받는다
  const [lots, setLots] = useState(null)
  const [editing, setEditing] = useState(null) // 고치는 중인 { lot_id, expire_date }
  const [error, setError] = useState('')
  const [file, setFile] = useState(null)
  const [upload, setUpload] = useState(null) // 올린 결과 { ok, message, errors }

  useEffect(() => {
    let ignore = false // 필터를 빨리 바꿀 때 늦게 온 예전 응답은 버린다
    getLots({ from, to, remaining }).then((data) => {
      if (!ignore) setLots(data)
    })
    return () => {
      ignore = true
    }
  }, [from, to, remaining, version])

  function startEdit(lot) {
    setError('')
    setEditing({ lot_id: lot.lot_id, expire_date: lot.expire_date })
  }

  async function saveExpire() {
    setError('')
    try {
      await updateLotExpire(editing.lot_id, editing.expire_date)
      setEditing(null)
      setVersion((v) => v + 1)
    } catch (e) {
      setError(e.message)
    }
  }

  async function uploadCsv(e) {
    e.preventDefault()
    const form = e.currentTarget // await 뒤에는 currentTarget 이 비어서 미리 잡아 둔다
    setUpload(null)
    try {
    let res
      try {
        res = await uploadLots(file)
      } catch (err) {
        if (err.code !== 'LOT_DUPLICATE') throw err // 다른 오류는 아래 catch 로
        const rows = err.duplicates.map((d) => `${d.row}번째 줄 (${d.lot_id})`).join(', ')
        if (!window.confirm(`이미 입고된 것과 같은 줄이 있습니다: ${rows}\n같은 낙찰을 또 산 게 맞으면 확인을 누르세요.`)) {
          setUpload({ ok: false, message: '올리기를 취소했습니다. 저장한 것은 없습니다', errors: [] })
          return
        }
        res = await uploadLots(file, true)
      }
      setUpload({ ok: true, message: `${res.saved}건 입고했습니다`, errors: [] })
      setFile(null)
      form.reset() // 파일 칸 비우기
      setVersion((v) => v + 1)
    } catch (err) {
      setUpload({ ok: false, message: err.message, errors: err.errors ?? [] })
    }
  }


  if (!lots) return <p>불러오는 중…</p>

  return (
    <div>
      <form className="inventory-filters" onSubmit={uploadCsv}>
        <label>
          낙찰 내역 CSV{' '}
          <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files[0] ?? null)} />
        </label>
        <button type="submit" className="btn btn-primary" disabled={!file}>
          올리기
        </button>
        <span className="notice">열: item_code,kind_code,auction_date,in_qty,in_price (UTF-8)</span>
      </form>

      {upload && (
        <div role={upload.ok ? 'status' : 'alert'} className={upload.ok ? 'banner banner-blue' : 'banner banner-red'}>
          <p>{upload.message}</p>
          {upload.errors.length > 0 && (
            <ul>
              {upload.errors.map((er, i) => (
                <li key={i}>
                  {er.row}번째 줄: {er.message}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      <div className="inventory-filters">
        <label>
          입고일 <input className="input" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        </label>
        ~
        <input className="input" type="date" aria-label="입고일 끝" value={to} onChange={(e) => setTo(e.target.value)} />
        <label>
          <input type="checkbox" checked={remaining} onChange={(e) => setRemaining(e.target.checked)} /> 남은 것만
        </label>
      </div>

      {error && <p role="alert" className="warn">{error}</p>}

      <table className="table">
        <thead>
          <tr>
            <th>로트</th>
            <th>품종</th>
            <th>입고일</th>
            <th className="num">낙찰가(원/kg)</th>
            <th className="num">입고량(kg)</th>
            <th className="num">잔량(kg)</th>
            <th>소비기한</th>
            <th>폐기</th>
          </tr>
        </thead>
        <tbody>
          {lots.map((l) => (
            <tr key={l.lot_id}>
              <td>{l.lot_id}</td>
              <td>{nameOf(l)}</td>
              <td>{l.auction_date}</td>
              <td className="num">{fmt(l.in_price)}</td>
              <td className="num">{fmt(l.in_qty)}</td>
              <td className="num">{fmt(l.current_qty)}</td>
              <td>
                {editing?.lot_id === l.lot_id ? (
                  <span className="lot-edit">
                    <input
                      className="input"
                      type="date"
                      aria-label="새 소비기한"
                      min={l.auction_date}
                      value={editing.expire_date}
                      onChange={(e) => setEditing({ ...editing, expire_date: e.target.value })}
                    />
                    <button type="button" className="btn btn-primary btn-sm" disabled={!editing.expire_date} onClick={saveExpire}>
                      저장
                    </button>
                    <button type="button" className="btn btn-sm" onClick={() => setEditing(null)}>
                      취소
                    </button>
                  </span>
                ) : (
                  <>
                    {l.expire_date}{' '}
                    {l.discarded_qty === 0 && (
                      <button type="button" className="link-btn" onClick={() => startEdit(l)}>
                        고치기
                      </button>
                    )}
                  </>
                )}
              </td>
              <td>{l.discarded_qty > 0 ? <><span className="badge badge-gray">{fmt(l.discarded_qty)}kg 폐기</span> {l.discarded_date}</> : '-'}</td>
            </tr>
          ))}
          {lots.length === 0 && (
            <tr>
              <td colSpan="8">맞는 입고 건이 없습니다</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  )
}

export default LotsTab