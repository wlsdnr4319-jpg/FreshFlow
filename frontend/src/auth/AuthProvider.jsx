import { useState } from 'react'
import { AuthContext } from './AuthContext'

// shortcut: 가짜 계정. 5단계에서 API 1번(로그인)으로 바꾼다
const MOCK_ACCOUNTS = {
  admin: { account_id: 'AD-001', role: 'admin', name: '관리자', client_id: null, client_name: null, base_date: '2026-10-30' },
  client_a: { account_id: 'US-001', role: 'user', name: '담당자A', client_id: 'CL-001', client_name: '거래처A', base_date: '2026-10-30' },
}
const MOCK_PASSWORD = 'pass1234'
// 계정 정보만 저장한다. 토큰은 절대 저장하지 않는다 (RTR: 액세스 토큰은 메모리만)
const STORAGE_KEY = 'account'

function loadAccount() {
  try {
    return JSON.parse(sessionStorage.getItem(STORAGE_KEY))
  } catch {
    return null
  }
}

function AuthProvider({ children }) {
  const [account, setAccount] = useState(loadAccount)

  function login(loginId, password) {
    const found = password === MOCK_PASSWORD ? MOCK_ACCOUNTS[loginId] : null
    if (found) {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(found))
      setAccount(found)
    }
    return found ?? null
  }

  function logout() {
    sessionStorage.removeItem(STORAGE_KEY)
    setAccount(null)
  }

  return <AuthContext value={{ account, login, logout }}>{children}</AuthContext>
}

export default AuthProvider