import { createContext, useContext } from 'react'

export const AuthContext = createContext(null)

export function useAuth() {
  return useContext(AuthContext)
}

export function homePath(role) {
  return role === 'admin' ? '/admin' : '/user'
}