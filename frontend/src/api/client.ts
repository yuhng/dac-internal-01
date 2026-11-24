import { httpDocuments, httpImprovement, httpScoring, httpTracker } from './http'
import { mockApi } from './mock'
import type { ApiClient } from './types'

// Everything but chat uses FastAPI. Swap chat in once its endpoint is designed.
export const api: ApiClient = { ...mockApi, documents: httpDocuments, scoring: httpScoring, improvement: httpImprovement, tracker: httpTracker }
