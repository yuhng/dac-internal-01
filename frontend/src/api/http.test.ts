import { afterEach, expect, it, vi } from 'vitest'
import { applyChanges } from '../lib/applyChanges'
import { sampleAnalysis } from './mock/fixtures'
import { httpDocuments, httpImprovement, httpScoring, httpTracker, toChanges, type ImprovementResult, type ScoringV2Response } from './http'

afterEach(() => vi.unstubAllGlobals())

const document = {
  schema_version: '2', document_id: 'CV_001', document_version: 1,
  document_type: 'resume', text: 'SUMMARY\nPython analyst',
  metadata: { collection_method: 'claude_pdf', review_status: 'pending' },
  sections: [], parsing_warnings: [],
}
const input = { title: 'Analyst', company: 'Acme', jd: 'SQL and Python', cv: document.text, document }

const v2 = (overall: Partial<ScoringV2Response['overall']> = {}): ScoringV2Response => ({
  session_id: 'SESSION_1',
  skill_scores: {
    skills: [
      { jd_name: 'Python', importance: 'required', matched: true, matches: [{ original_text: 'Skills: Python' }] },
      { jd_name: 'SQL', importance: 'required', matched: false, matches: [] },
      { jd_name: 'Docker', importance: 'preferred', matched: false, matches: [] },
    ],
    coverage: {
      required: { matched: 1, requested: 2 }, preferred: { matched: 0, requested: 1 }, unspecified: { matched: 0, requested: 0 },
    },
  },
  relevance_scores: { jev_confidence: 0.8 },
  overall: {
    skill_score_100: 35.29, relevance_score_100: 75, overall_score_100: 59.12,
    method: 'weighted_skills_and_relevance', provisional: false, ...overall,
  },
})

const respond = (body: unknown, status = 200) => {
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }))
  vi.stubGlobal('fetch', fetch)
  return fetch
}

it('uploads a PDF and keeps both its text and the structured document', async () => {
  const fetch = respond(document)
  const file = new File(['%PDF-1.7'], 'cv.pdf', { type: 'application/pdf' })
  await expect(httpDocuments.extract(file)).resolves.toEqual({ text: document.text, document })
  expect(fetch).toHaveBeenCalledWith('/api/documents/extract', { method: 'POST', body: expect.any(FormData) })
  expect(fetch.mock.calls[0][1].body.get('file')).toBe(file)
})

it('rejects non-PDF uploads without calling the backend', async () => {
  const fetch = respond(document)
  await expect(httpDocuments.extract(new File(['cv'], 'cv.txt'))).rejects.toThrow('Upload your CV as a PDF')
  expect(fetch).not.toHaveBeenCalled()
})

it('shows OCR v2 service errors to the uploader', async () => {
  respond({ detail: 'The resume extraction service is unavailable. Try again in a moment.' }, 503)
  await expect(httpDocuments.extract(new File(['pdf'], 'cv.pdf'))).rejects.toThrow('extraction service is unavailable')
})

it('needs an uploaded PDF before scoring', async () => {
  const fetch = respond(v2())
  await expect(httpScoring.analyze({ ...input, document: null })).rejects.toThrow('Upload your CV as a PDF')
  expect(fetch).not.toHaveBeenCalled()
})

it('sends the structured document and maps the v2 score into an analysis', async () => {
  const fetch = respond(v2())
  const analysis = await httpScoring.analyze(input)
  expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ title: 'Analyst', company: 'Acme', jd: 'SQL and Python', document })
  expect(analysis.overall).toBe(59)
  expect(analysis.band).toBe('fair')
  expect(analysis.parts.map(p => [p.label, p.weight, p.score])).toEqual([['Skills coverage', 40, 35], ['Experience relevance', 60, 75]])
  expect(analysis.matched).toEqual(['Python'])
  expect(analysis.missing).toEqual(['SQL', 'Docker'])
  expect(analysis.requirements[0]).toMatchObject({ text: 'Python', importance: 'must', tier: 'listed', evidence: 'Skills: Python' })
  expect(analysis.recommendations.map(r => r.severity)).toEqual(['high', 'med'])
  expect(analysis.confidence.level).toBe('high')
  expect(analysis.quality).toBeUndefined()
  expect(analysis.cv).toBe(document.text)
})

it('explains a relevance-only score and flags it', async () => {
  respond(v2({ method: 'relevance_only', skill_score_100: null, overall_score_100: 75, provisional: true }))
  const analysis = await httpScoring.analyze(input)
  expect(analysis.parts.map(p => [p.label, p.weight])).toEqual([['Experience relevance', 100]])
  expect(analysis.confidence.level).toBe('medium')
  expect(analysis.confidence.reasons[0]).toContain('based on experience only')
})

it('reports a missing relevance score instead of showing a number', async () => {
  respond(v2({ relevance_score_100: null, overall_score_100: null, method: null }))
  await expect(httpScoring.analyze(input)).rejects.toThrow('no score was produced')
})

it('shows field validation errors instead of reporting an unreachable service', async () => {
  respond({
    detail: [
      { loc: ['body', 'jd'], msg: 'String should have at most 50000 characters' },
      { loc: ['body', 'document', 'sections', 0, 'section_name'], msg: 'Input should be a valid section name' },
    ],
  }, 422)
  await expect(httpScoring.analyze(input)).rejects.toThrow(
    'Job description: String should have at most 50000 characters\nCV: Input should be a valid section name',
  )
})

it('preserves the explanation for an unscorable job', async () => {
  respond({ detail: 'No skills extracted and no explanation supplied' }, 422)
  await expect(httpScoring.analyze(input)).rejects.toThrow('No skills extracted')
})

it('handles an empty proxy error response', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 502 })))
  await expect(httpScoring.analyze(input)).rejects.toThrow('The scoring service could not be reached')
})

it('signals an expired session and asks the user to log in again on 401', async () => {
  const { sessionEvents, SESSION_EXPIRED } = await import('./auth')
  const expired = vi.fn()
  sessionEvents.addEventListener(SESSION_EXPIRED, expired)
  respond({ detail: 'Your session has ended. Log in again.' }, 401)
  await expect(httpScoring.analyze(input)).rejects.toThrow('Log in again')
  expect(expired).toHaveBeenCalledOnce()
  sessionEvents.removeEventListener(SESSION_EXPIRED, expired)
})

const cv = 'EXPERIENCE\n- Built  Python ETL\n  pipelines for sales data'
const improvement: ImprovementResult[] = [
  { requirement_id: 'CHUNK_0001', requirement: 'Develop ETL pipelines', fit_label: 'good_fit', status: 'generated',
    recommendations: [{ original_text: 'Built Python ETL pipelines for sales data', improved_text: 'Designed Python ETL pipelines for sales data',
      explanation: 'Stresses design.', clarification_question: null }] },
  { requirement_id: 'CHUNK_0002', requirement: 'AWS experience', fit_label: 'potential_fit', status: 'clarification_needed',
    recommendations: [{ original_text: null, improved_text: null, explanation: 'No AWS evidence.', clarification_question: 'Have you used AWS?' }] },
]

it('keeps the scoring session so improvement can load it', async () => {
  respond(v2())
  await expect(httpScoring.analyze(input)).resolves.toMatchObject({ sessionId: 'SESSION_1' })
})

it('turns rewrites into opt-in text edits and questions into non-edits', () => {
  const [rewrite, question] = toChanges(cv, improvement)
  expect(rewrite).toMatchObject({ type: 'Alignment', labels: ['Good fit', 'Develop ETL pipelines'], acceptedByDefault: false, note: undefined })
  expect(question).toMatchObject({ type: 'Question', after: 'Have you used AWS?', edit: { kind: 'none' } })
  // CV spacing and line breaks differ from the OCR text, but the edit still lands.
  expect(applyChanges(cv, [rewrite, question])).toBe('EXPERIENCE\n- Designed Python ETL pipelines for sales data')
})

it('warns when a rewrite cannot be found in the CV', () => {
  const [rewrite] = toChanges('EXPERIENCE\n- Something else', improvement)
  expect(rewrite.note).toMatch("wasn't found")
  expect(applyChanges('EXPERIENCE\n- Something else', [rewrite])).toBe('EXPERIENCE\n- Something else')
})

it('posts to the scoring session and shows backend errors', async () => {
  const analysis = { ...sampleAnalysis(cv), sessionId: 'SESSION_1' }
  const fetch = respond(improvement)
  await expect(httpImprovement.suggest(analysis)).resolves.toHaveLength(2)
  expect(fetch).toHaveBeenCalledWith('/api/improvement/SESSION_1', { method: 'POST' })

  respond({ detail: 'That score was not found. Score your CV again.' }, 404)
  await expect(httpImprovement.suggest(analysis)).rejects.toThrow('Score your CV again')
  await expect(httpImprovement.suggest({ ...analysis, sessionId: undefined })).rejects.toThrow('Score your CV again')
})

it('saves a scored application by its session and lists entries from the backend', async () => {
  const entry = { id: 'TRACK_1', sessionId: 'SESSION_1', role: 'Analyst', company: 'Acme', score: 72, improvement: { rewrites: 2, questions: 1 }, status: 'Saved', date: '2026-11-21' }
  const fetch = respond(entry, 201)
  await expect(httpTracker.add({ role: 'Analyst', company: 'Acme', sessionId: 'SESSION_1' })).resolves.toEqual(entry)
  expect(fetch).toHaveBeenCalledWith('/api/tracker', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ role: 'Analyst', company: 'Acme', session_id: 'SESSION_1' }),
  })

  respond([entry])
  await expect(httpTracker.list()).resolves.toEqual([entry])
})

it('updates and removes entries, and shows tracker errors', async () => {
  const fetch = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  vi.stubGlobal('fetch', fetch)
  await httpTracker.updateStatus('TRACK_1', 'Offer')
  await httpTracker.remove('TRACK_1')
  expect(fetch.mock.calls.map(([url, init]) => [url, init.method])).toEqual([['/api/tracker/TRACK_1', 'PATCH'], ['/api/tracker/TRACK_1', 'DELETE']])

  respond({ detail: 'That application was not found.' }, 404)
  await expect(httpTracker.remove('TRACK_x')).rejects.toThrow('not found')
})

it('reopens a saved session with the inputs it was scored with', async () => {
  const fetch = respond({ ...v2(), title: 'Analyst', company: 'Acme', jd: 'SQL and Python', document })
  const analysis = await httpScoring.load('SESSION_1')
  expect(fetch).toHaveBeenCalledWith('/api/scoring/sessions/SESSION_1')
  expect(analysis).toMatchObject({ sessionId: 'SESSION_1', title: 'Analyst', company: 'Acme', jd: 'SQL and Python', cv: document.text, document, overall: 59 })

  respond({ detail: 'That score was not found.' }, 404)
  await expect(httpScoring.load('SESSION_x')).rejects.toThrow('not found')
})
