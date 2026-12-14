import { useEffect, useState } from 'react'
import { getMe, login as apiLogin, logout as apiLogout, refreshAccessToken } from '../api/auth'
import { AuthContext } from './AuthContext'

function AuthProvider({ children }) {
  const [account, setAccount] = useState(undefined) // undefined = 확인 중, null = 로그인 안 함

  // 새로고침하면 메모리 토큰이 사라진다 → 쿠키로 갱신해 보고, 되면 로그인 상태로 되살린다
  useEffect(() => {
    refreshAccessToken()
      .then(getMe)
      .then(setAccount)
      .catch(() => setAccount(null))
  }, [])

  async function login(loginId, password) {
    await apiLogin(loginId, password)
    setAccount(await getMe())
  }

  async function logout() {
    await apiLogout().catch(() => {}) // 서버 오류여도 화면에서는 로그아웃
    setAccount(null)
  }

  // 기준 날짜를 바꾼 뒤 상단 칩 등이 새 날짜를 쓰도록 내 정보를 다시 받는다
  async function reloadAccount() {
    setAccount(await getMe())
  }

  if (account === undefined) return null // shortcut: 확인하는 한순간은 빈 화면. 길어지면 '불러오는 중' 표시
  return <AuthContext value={{ account, login, logout, reloadAccount }}>{children}</AuthContext>
}

export default AuthProvider