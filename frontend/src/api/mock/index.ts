import type { ApiClient } from '../types'
import { reply } from './chat'

const CHAT_DELAY_MS = 650

const sleep = (ms: number) => new Promise(resolve => setTimeout(resolve, ms))

/** Modules that have no backend endpoint yet. Everything else uses FastAPI (see client.ts). */
export const mockApi: Pick<ApiClient, 'chat'> = {
  chat: {
    async send({ message, analysis }) {
      await sleep(CHAT_DELAY_MS)
      return reply(message, analysis)
    },
  },
}
