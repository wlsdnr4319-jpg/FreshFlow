import { useEffect, useRef, useState } from 'react'
import { createClient, getClients, resetClientPassword, updateClient } from '../../api/admin'
import './ClientsPage.css'

const pct = (rate) => `${Math.round(rate * 1000) / 10}%` // 0.275 → 27.5%
const pp = (adj) => `${adj >= 0 ? '+' : ''}${(adj * 100).toFixed(1)}%p`
const toAdj = (value) => Math.round(Number(value) * 100) / 10000 // 화면 %p '3.0' → 0.03

const FIELDS = [
  ['name', '상호', 'text'],
  ['manager', '담당자', 'text'],
  ['phone', '연락처', 'tel'],
  ['address', '납품 주소', 'text'],
  ['margin_adj', '수익률 조정값(%p)', 'number'],
  ['login_id', '아이디', 'text'],
  ['password', '초기 비밀번호', 'password'],
]
const EMPTY_FORM = { name: '', manager: '', phone: '', address: '', margin_adj: '0', login_id: '', password: '' }

// 거래처 상태 배지 (화면설계서 SCR-09: 거래 중 초록, 신규 파랑, 사용 중지 회색)
function StatusBadge({ client: c }) {
  if (c.active === 0) return <span className="badge badge-gray">사용 중지</span>
  if (c.record_days < 28) return <span className="badge badge-blue">신규 ({c.record_days}일)</span>
  return <span className="badge badge-green">거래 중</span>
}

function ClientsPage() {
  const [list, setList] = useState(null)
  const [version, setVersion] = useState(0) // 처리 뒤 올려서 목록을 다시 받는다
  const [editing, setEditing] = useState(null) // 고치는 중인 { client_id, kind: 'margin' | 'password', value }
  const [form, setForm] = useState(EMPTY_FORM)
  const [message, setMessage] = useState('')
  const [formError, setFormError] = useState('') // 등록 창 안에 띄우는 실패 문구
  const dialog = useRef(null)

  useEffect(() => {
    getClients().then(setList)
  }, [version])

  // 처리 공통: task 가 돌려준 문구를 띄운다. 실패하면 입력칸을 그대로 둔다
  async function run(task) {
    try {
      setMessage(await task())
      setEditing(null)
    } catch (e) {
      setMessage(e.message)
    }
    setVersion((v) => v + 1)
  }

  function saveEdit() {
    const { client_id, kind, value } = editing
    if (kind === 'margin') {
      run(async () => {
        await updateClient(client_id, { margin_adj: toAdj(value) })
        return `${client_id} 수익률 조정값을 바꿨습니다. 다음에 만드는 계약부터 적용됩니다`
      })
    } else {
      run(async () => {
        await resetClientPassword(client_id, value)
        return `${client_id} 비밀번호를 바꿨습니다. 그 거래처는 다시 로그인해야 합니다`
      })
    }
  }

  function toggleActive(c) {
    const stop = c.active === 1
    if (stop && !window.confirm(`${c.name} 거래처를 사용 중지할까요? 로그인·주문이 바로 막힙니다`)) return
    run(async () => {
      await updateClient(c.client_id, { active: stop ? 0 : 1 })
      return `${c.name} ${stop ? '사용을 중지했습니다' : '다시 사용합니다'}`
    })
  }

  function openRegister() {
    setForm(EMPTY_FORM)
    setFormError('')
    dialog.current.showModal()
  }

  // 실패하면 창을 닫지 않고 입력값을 그대로 둔 채 창 안에 이유를 보인다
  async function register(e) {
    e.preventDefault()
    try {
      const r = await createClient({ ...form, margin_adj: toAdj(form.margin_adj) })
      dialog.current.close()
      setMessage(`${r.name}(${r.client_id})을 등록했습니다. 계약 초안 ${r.contract_id}를 가격 계약 화면에서 확정해야 주문할 수 있습니다`)
      setVersion((v) => v + 1)
    } catch (err) {
      setFormError(err.message)
    }
  }

  if (!list) return <p>불러오는 중…</p>

  return (
    <div>
      <div className="clients-head">
        <p className="notice">수익률 조정은 다음 계약부터 적용됩니다. 아이디는 바꿀 수 없고, 비밀번호는 관리자만 바꿀 수 있습니다.</p>
        <button type="button" className="btn btn-primary" onClick={openRegister}>
          + 거래처 등록
        </button>
      </div>
      {message && (
        <p role="status" className="message">
          {message}
        </p>
      )}

      <table className="table">
        <thead>
          <tr>
            <th>번호</th>
            <th>상호 (아이디)</th>
            <th>담당자 · 연락처</th>
            <th>납품 주소</th>
            <th className="num">수익률</th>
            <th>상태 · 주문</th>
            <th>등록일</th>
            <th>관리</th>
          </tr>
        </thead>
        <tbody>
          {list.map((c) => (
            <tr key={c.client_id}>
              <td>{c.client_id}</td>
              <td>
                {c.name} <span className="notice">({c.login_id})</span>
              </td>
              <td>
                {c.manager} · {c.phone}
              </td>
              <td>{c.address}</td>
              <td className="num">
                <span className="notice">
                  {pct(c.applied_margin - c.margin_adj)} {pp(c.margin_adj)} ={' '}
                </span>
                {pct(c.applied_margin)}
              </td>
              <td>
                <StatusBadge client={c} /> {c.order_count}건
              </td>
              <td>{c.created_date}</td>
              <td>
                {editing?.client_id === c.client_id ? (
                  <span className="client-edit">
                    <input
                      className="input"
                      type={editing.kind === 'margin' ? 'number' : 'password'}
                      step={editing.kind === 'margin' ? '0.1' : undefined}
                      autoComplete="new-password"
                      aria-label={editing.kind === 'margin' ? '수익률 조정값(%p)' : '새 비밀번호'}
                      placeholder={editing.kind === 'margin' ? undefined : '새 비밀번호'}
                      value={editing.value}
                      onChange={(e) => setEditing({ ...editing, value: e.target.value })}
                    />
                    {editing.kind === 'margin' && '%p'}
                    <button type="button" className="btn btn-primary btn-sm" disabled={editing.value === ''} onClick={saveEdit}>
                      저장
                    </button>
                    <button type="button" className="btn btn-sm" onClick={() => setEditing(null)}>
                      취소
                    </button>
                  </span>
                ) : (
                  <span className="client-actions">
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => setEditing({ client_id: c.client_id, kind: 'margin', value: String(Math.round(c.margin_adj * 1000) / 10) })}
                    >
                      수익률 조정
                    </button>
                    <button type="button" className="btn btn-sm" onClick={() => setEditing({ client_id: c.client_id, kind: 'password', value: '' })}>
                      비밀번호 변경
                    </button>
                    <button type="button" className={c.active === 1 ? 'btn btn-sm btn-danger' : 'btn btn-sm'} onClick={() => toggleActive(c)}>
                      {c.active === 1 ? '사용 중지' : '다시 사용'}
                    </button>
                  </span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <dialog ref={dialog} className="client-dialog" aria-labelledby="client-dialog-title">
        <h2 id="client-dialog-title">새 거래처 등록</h2>
        <p className="notice">
          등록하면 아이디가 발급되고, 등록일부터 이번 계약 기간 끝까지의 계약이 초안으로 만들어집니다. 가격 계약 화면에서 확정해야 주문할 수 있습니다.
        </p>
        {formError && (
          <p role="alert" className="banner banner-red">
            {formError}
          </p>
        )}
        <form className="client-form" onSubmit={register}>
          {FIELDS.map(([key, label, type]) => (
            <label key={key}>
              {label}
              <input
                className="input"
                type={type}
                step={type === 'number' ? '0.1' : undefined}
                autoComplete={type === 'password' ? 'new-password' : 'off'}
                required
                value={form[key]}
                onChange={(e) => setForm({ ...form, [key]: e.target.value })}
              />
            </label>
          ))}
          <div className="client-dialog-actions">
            <button type="button" className="btn" onClick={() => dialog.current.close()}>
              취소
            </button>
            <button type="submit" className="btn btn-primary">
              등록
            </button>
          </div>
        </form>
      </dialog>
    </div>
  )
}

export default ClientsPage