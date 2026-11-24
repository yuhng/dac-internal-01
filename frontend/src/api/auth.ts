import { ApiError } from './types'

export interface User {
  id: number
  email: string
}

const UNREACHABLE = 'Sign-in is unavailable. Try again in a moment.'

/** Fires when any API call gets a 401, so the app can drop back to the login page. */
export const sessionEvents = new EventTarget()
export const SESSION_EXPIRED = 'session-expired'

/** Call after a fetch to a protected endpoint: on 401, signals the app and throws. */
export async function checkSession(response: Response) {
  if (response.status !== 401) return
  sessionEvents.dispatchEvent(new Event(SESSION_EXPIRED))
  throw new ApiError('Your session has ended. Log in again.')
}

/** The session cookie is HttpOnly and same-origin, so fetch sends it without any token handling here. */
async function send(path: string, body?: unknown) {
  let response: Response
  try {
    response = await fetch(`/api/auth/${path}`, body === undefined ? { method: 'POST' } : {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  } catch {
    throw new ApiError(UNREACHABLE)
  }
  return response
}

async function readUser(response: Response): Promise<User> {
  const result: (User & { detail?: unknown }) | null = await response.json().catch(() => null)
  if (response.ok && result) return result
  if (response.status === 422) throw new ApiError('Enter a valid email and a password of at least 8 characters.')
  throw new ApiError(typeof result?.detail === 'string' ? result.detail : UNREACHABLE)
}

export const auth = {
  /** null when not logged in. */
  async me(): Promise<User | null> {
    let response: Response
    try {
      response = await fetch('/api/auth/me')
    } catch {
      throw new ApiError(UNREACHABLE)
    }
    return response.status === 401 ? null : readUser(response)
  },
  login: async (email: string, password: string) => readUser(await send('login', { email, password })),
  register: async (email: string, password: string) => readUser(await send('register', { email, password })),
  logout: async () => { await send('logout') },
}
