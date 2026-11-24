import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { auth, SESSION_EXPIRED, sessionEvents, type User } from '../api/auth'
import { AuthContext } from './useAuth'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null | undefined>(undefined)
  const queryClient = useQueryClient()

  useEffect(() => {
    // A failed check shows the login page; logging in from there retries the backend.
    auth.me().then(setUser, () => setUser(null))
    const expire = () => setUser(null)
    sessionEvents.addEventListener(SESSION_EXPIRED, expire)
    return () => sessionEvents.removeEventListener(SESSION_EXPIRED, expire)
  }, [])

  // Cached query results belong to whoever was logged in; drop them when that changes.
  useEffect(() => {
    if (user === null) queryClient.clear()
  }, [user, queryClient])

  const logout = useCallback(async () => {
    try {
      await auth.logout()
    } finally {
      setUser(null)
    }
  }, [])

  const value = useMemo(() => ({ user, setUser, logout }), [user, logout])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
