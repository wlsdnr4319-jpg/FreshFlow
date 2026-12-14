import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { createClient, getClients, resetClientPassword, updateClient } from '../../api/admin'
import { matchesKorean } from '../../utils/format'
import './ClientsPage.css'

const pct = (rate) => `${Math.round(rate * 1000) / 10}%` // 0.275 → 27.5%
const pp = (adj) => `${adj >= 0 ? '+' : ''}${(adj * 100).toFixed(1)}%p`
const toAdj = (value) => Math.round(Number(value) * 100) / 10000 // 화면 %p '3.0' → 0.03
const toPpInput = (adj) => String(Math.round(adj * 1000) / 10)

const REGISTER_FIELDS = [
  ['name', '상호', 'text'],
  ['manager', '담당자', 'text'],
  ['phone', '연락처', 'tel'],
  ['address', '납품 주소', 'text'],
  ['margin_adj', '수익률 조정값(%p)', 'number'],
  ['login_id', '아이디', 'text'],
  ['password', '초기 비밀번호', 'password'],
]
const EDIT_FIELDS = REGISTER_FIELDS.slice(0, 5)
const EMPTY_FORM = { name: '', manager: '', phone: '', address: '', margin_adj: '0', login_id: '', password: '' }

// 거래처 상태 배지 (거래 중 초록, 신규 파랑, 사용 중지 회색)
function StatusBadge({ client: c }) {
  if (c.active === 0) return <span className="badge badge-gray">사용 중지</span>
  if (c.record_days < 28) return <span className="badge badge-blue">신규 ({c.record_days}/28일)</span>
  return <span className="badge badge-green">거래 중</span>
}

function ClientsPage() {
  const [list, setList] = useState(null)
  const [version, setVersion] = useState(0) // 처리 뒤 올려서 목록을 다시 받는다
  const [statusFilter, setStatusFilter] = useState('all') // 'all' | 'active' | 'new' | 'inactive'
  const [q, setQ] = useState('')
  const [pwEdit, setPwEdit] = useState(null) // 비밀번호 변경 중 { client_id, value }
  const [form, setForm] = useState(EMPTY_FORM)
  const [editTarget, setEditTarget] = useState(null)
  const [editForm, setEditForm] = useState(null)
  const [message, setMessage] = useState(null) // { ok: boolean, text: string }
  const [loadError, setLoadError] = useState('')
  const [formError, setFormError] = useState('') // 등록 창 안에 띄우는 실패 문구
  const [editError, setEditError] = useState('') // 정보 수정 창 안에 띄우는 실패 문구
  const registerDialog = useRef(null)
  const editDialog = useRef(null)

  useEffect(() => {
    let ignore = false
    setLoadError('')
    getClients()
      .then((d) => {
        if (!ignore) setList(d)
      })
      .catch((e) => {
        if (!ignore) setLoadError(e.message)
      })
    return () => {
      ignore = true
    }
  }, [version])

  async function run(task) {
    try {
      setMessage({ ok: true, text: await task() })
      setPwEdit(null)
    } catch (e) {
      setMessage({ ok: false, text: e.message })
    }
    setVersion((v) => v + 1)
  }

  function savePassword() {
    run(async () => {
      await resetClientPassword(pwEdit.client_id, pwEdit.value)
      return `${pwEdit.client_id} 비밀번호를 바꿨습니다. 그 거래처는 다시 로그인해야 합니다`
    })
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
    registerDialog.current.showModal()
  }

  async function register(e) {
    e.preventDefault()
    try {
      const r = await createClient({ ...form, margin_adj: toAdj(form.margin_adj) })
      registerDialog.current.close()
      setMessage({
        ok: true,
        text: `${r.name}(${r.client_id})을 등록했습니다. 계약 초안 ${r.contract_id}를 가격 계약 화면에서 확정해야 주문할 수 있습니다`,
      })
      setVersion((v) => v + 1)
    } catch (err) {
      setFormError(err.message)
    }
  }

  function openEdit(c) {
    setEditTarget(c)
    setEditForm({
      name: c.name,
      manager: c.manager,
      phone: c.phone,
      address: c.address,
      margin_adj: toPpInput(c.margin_adj),
    })
    setEditError('')
    editDialog.current.showModal()
  }

  function buildChanges() {
    if (!editTarget || !editForm) return {}
    const changes = {}
    for (const key of ['name', 'manager', 'phone', 'address']) {
      const trimmed = editForm[key].trim()
      if (trimmed !== editTarget[key]) changes[key] = trimmed
    }
    const nextAdj = toAdj(editForm.margin_adj)
    if (editForm.margin_adj !== '' && nextAdj !== editTarget.margin_adj) {
      changes.margin_adj = nextAdj
    }
    return changes
  }

  async function submitEdit(e) {
    e.preventDefault()
    const changes = buildChanges()
    if (Object.keys(changes).length === 0) return
    try {
      await updateClient(editTarget.client_id, changes)
      editDialog.current.close()
      setMessage({
        ok: true,
        text:
          changes.margin_adj !== undefined
            ? `${editTarget.name} 정보를 수정했습니다. 수익률 조정값은 다음 계약부터 적용됩니다`
            : `${editTarget.name} 정보를 수정했습니다`,
      })
      setEditTarget(null)
      setVersion((v) => v + 1)
    } catch (err) {
      setEditError(err.message)
    }
  }

  if (loadError && !list) return <p role="alert" className="banner banner-red">거래처 목록을 불러오지 못했습니다: {loadError}</p>
  if (!list) return <p>불러오는 중…</p>

  const activeClients = list.filter((c) => c.active === 1 && c.record_days >= 28)
  const newClients = list.filter((c) => c.active === 1 && c.record_days < 28)
  const inactiveClients = list.filter((c) => c.active === 0)

  const summaryCards = [
    { key: 'all', label: '전체 거래처', count: list.length, sub: `활성 ${activeClients.length + newClients.length}곳`, tone: 'all' },
    { key: 'active', label: '거래 중', count: activeClients.length, sub: '28일 이상 · 예측 포함', tone: 'ok' },
    { key: 'new', label: '신규 (예측 대기)', count: newClients.length, sub: '주문 기록 28일 미만', tone: 'info' },
    { key: 'inactive', label: '사용 중지', count: inactiveClients.length, sub: '로그인·주문 차단', tone: 'muted' },
  ]

  const query = q.trim()
  const shown = list.filter((c) => {
    if (statusFilter === 'active' && !(c.active === 1 && c.record_days >= 28)) return false
    if (statusFilter === 'new' && !(c.active === 1 && c.record_days < 28)) return false
    if (statusFilter === 'inactive' && c.active !== 0) return false
    if (!query) return true
    return [c.client_id, c.name, c.login_id ?? '', c.manager, c.phone].some((v) => matchesKorean(v, query))
  })

  const pendingChanges = buildChanges()
  const editValid =
    editForm &&
    ['name', 'manager', 'phone', 'address'].every((k) => editForm[k].trim() !== '') &&
    editForm.margin_adj !== '' &&
    Number.isFinite(Number(editForm.margin_adj)) &&
    Object.keys(pendingChanges).length > 0

  return (
    <div className="clients-page">
      <div className="clients-summary">
        {summaryCards.map((card) => {
          const isActive = statusFilter === card.key
          return (
            <button
              key={card.key}
              type="button"
              className={`clients-summary-card clients-tone-${card.tone} ${isActive ? 'is-active' : ''}`}
              aria-pressed={isActive}
              onClick={() => setStatusFilter(card.key !== 'all' && isActive ? 'all' : card.key)}
            >
              <span className="clients-summary-label">{card.label}</span>
              <strong className="clients-summary-value">{card.count}곳</strong>
              <span className="notice">{card.sub}</span>
            </button>
          )
        })}
      </div>

      <div className="clients-toolbar">
        <input
          className="input clients-search"
          type="search"
          placeholder="상호·아이디·담당자·연락처 검색"
          aria-label="거래처 검색"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <p className="notice">수익률 조정은 다음 계약부터 적용됩니다. 아이디는 바꿀 수 없고, 비밀번호는 관리자만 바꿀 수 있습니다.</p>
        <button type="button" className="btn btn-primary" onClick={openRegister}>
          + 거래처 등록
        </button>
      </div>

      {message && (
        <div role={message.ok ? 'status' : 'alert'} className={`banner clients-msg ${message.ok ? 'banner-blue' : 'banner-red'}`}>
          <span>{message.text}</span>
          <button type="button" className="btn btn-sm" onClick={() => setMessage(null)}>
            닫기
          </button>
        </div>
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
            <th>바로가기</th>
            <th>관리</th>
          </tr>
        </thead>
        <tbody>
          {shown.map((c) => (
            <tr key={c.client_id} className={c.active === 0 ? 'row-inactive' : ''}>
              <td>{c.client_id}</td>
              <td>
                {c.name}{' '}
                {c.login_id ? (
                  <span className="notice">({c.login_id})</span>
                ) : (
                  <span className="notice">계정 없음</span>
                )}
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
                <span className="client-links">
                  <Link className="btn btn-sm" to={`/admin/contracts?client=${c.client_id}`}>
                    계약
                  </Link>
                  <Link className="btn btn-sm" to={`/admin/orders?client=${c.client_id}&status=전체`}>
                    주문
                  </Link>
                </span>
              </td>
              <td>
                {pwEdit?.client_id === c.client_id ? (
                  <span className="client-edit">
                    <input
                      className="input"
                      type="password"
                      autoComplete="new-password"
                      aria-label="새 비밀번호"
                      placeholder="새 비밀번호"
                      value={pwEdit.value}
                      onChange={(e) => setPwEdit({ ...pwEdit, value: e.target.value })}
                    />
                    <button type="button" className="btn btn-primary btn-sm" disabled={pwEdit.value === ''} onClick={savePassword}>
                      저장
                    </button>
                    <button type="button" className="btn btn-sm" onClick={() => setPwEdit(null)}>
                      취소
                    </button>
                  </span>
                ) : (
                  <span className="client-actions">
                    <button type="button" className="btn btn-sm" onClick={() => openEdit(c)}>
                      정보 수정
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={!c.login_id}
                      title={!c.login_id ? '로그인 계정이 없는 거래처입니다' : undefined}
                      onClick={() => setPwEdit({ client_id: c.client_id, value: '' })}
                    >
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
          {shown.length === 0 && (
            <tr>
              <td colSpan="9">조건에 맞는 거래처가 없습니다</td>
            </tr>
          )}
        </tbody>
      </table>

      <dialog ref={registerDialog} className="client-dialog" aria-labelledby="client-dialog-title">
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
          {REGISTER_FIELDS.map(([key, label, type]) => (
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
            <button type="button" className="btn" onClick={() => registerDialog.current.close()}>
              취소
            </button>
            <button type="submit" className="btn btn-primary">
              등록
            </button>
          </div>
        </form>
      </dialog>

      <dialog ref={editDialog} className="client-dialog" aria-labelledby="client-edit-title">
        <h2 id="client-edit-title">{editTarget ? `${editTarget.name} (${editTarget.client_id}) 정보 수정` : '거래처 정보 수정'}</h2>
        <p className="notice">수익률 조정값(%p) 변경은 다음 계약부터 적용됩니다. 나머지 기본 정보는 바로 반영됩니다.</p>
        {editError && (
          <p role="alert" className="banner banner-red">
            {editError}
          </p>
        )}
        {editForm && (
          <form className="client-form" onSubmit={submitEdit}>
            {EDIT_FIELDS.map(([key, label, type]) => (
              <label key={key}>
                {label}
                <input
                  className="input"
                  type={type}
                  step={type === 'number' ? '0.1' : undefined}
                  required
                  value={editForm[key]}
                  onChange={(e) => setEditForm({ ...editForm, [key]: e.target.value })}
                />
              </label>
            ))}
            <div className="client-dialog-actions">
              <button type="button" className="btn" onClick={() => editDialog.current.close()}>
                취소
              </button>
              <button type="submit" className="btn btn-primary" disabled={!editValid}>
                저장
              </button>
            </div>
          </form>
        )}
      </dialog>
    </div>
  )
}

export default ClientsPage
