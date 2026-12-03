import { useState } from 'react'
import { Navigate } from 'react-router-dom'
import { homePath, useAuth } from '../auth/AuthContext'
import './LoginPage.css'

function LoginPage() {
  const { account, login } = useAuth()
  const [error, setError] = useState('')

  // 로그인 성공하면 account가 생겨서 여기서 자동으로 홈으로 간다
  if (account) return <Navigate to={homePath(account.role)} replace />

  async function handleSubmit(e) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    try {
      await login(form.get('login_id').trim(), form.get('password'))
    } catch (err) {
      setError(err.status === 401 ? '아이디 또는 비밀번호가 맞지 않습니다' : err.message)
    }
  }

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={handleSubmit}>
        <h1>🌿 FreshFlow 로그인</h1>
        <label>
          아이디
          <input className="input" name="login_id" autoComplete="username" required />
        </label>
        <label>
          비밀번호
          <input className="input" name="password" type="password" autoComplete="current-password" required />
        </label>
        {error && (
          <p role="alert" className="warn">
            {error}
          </p>
        )}
        <button type="submit" className="btn btn-primary">
          로그인
        </button>
      </form>
    </div>
  )
}

export default LoginPage