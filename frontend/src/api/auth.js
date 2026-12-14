import { api, setAccessToken } from './http'

export { refreshAccessToken } from './http'

// API 1번. 성공하면 토큰은 메모리에, 리프레시 토큰은 서버가 쿠키로 심는다
export async function login(loginId, password) {
  const data = await api('/api/auth/login', { method: 'POST', body: { login_id: loginId, password }, csrf: true })
  setAccessToken(data.access_token)
  return data
}

// API 41번. 로그인 응답 account 에는 base_date 가 없어서 이걸로 받는다
export const getMe = () => api('/api/auth/me')

// API 45번. 서버가 실패해도 메모리 토큰은 지운다
export async function logout() {
  try {
    await api('/api/auth/logout', { method: 'POST', csrf: true })
  } finally {
    setAccessToken(null)
  }
}