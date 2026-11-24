import { createContext, useContext } from 'react'
import type { User } from '../api/auth'

export interface AuthState {
  /** undefined while the first /me check runs, null when logged out. */
  user: User | null | undefined
  setUser: (user: User | null) => void
  logout: () => Promise<void>
}

export const AuthContext = createContext<AuthState | null>(null)

export function useAuth() {
  const state = useContext(AuthContext)
  if (!state) throw new Error('useAuth must be used within AuthProvider')
  return state
}
