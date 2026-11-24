import { checkSession } from './auth'
import { findText } from '../lib/applyChanges'
import { BAND_LABEL, bandForScore } from '../lib/bands'
import { ApiError, type Analysis, type Change, type NewTrackerEntry, type Recommendation, type RequirementResult, type ResumeDocument, type ScoreInput, type ScorePart, type Status, type TrackerEntry } from './types'

const UNREACHABLE = 'The document service could not be reached. Try again in a moment.'
const SCORING_UNREACHABLE = 'The scoring service could not be reached. Try again in a moment.'
export const NEEDS_PDF = 'Upload your CV as a PDF to score it.'

/** PDFs go through OCR v2; the structured document it returns is what scoring needs. */
async function extract(file: File) {
  if (!/\.pdf$/i.test(file.name)) throw new ApiError(`${file.name} isn't a PDF. ${NEEDS_PDF}`)

  const body = new FormData()
  body.append('file', file)

  let response: Response
  try {
    response = await fetch('/api/documents/extract', { method: 'POST', body })
  } catch {
    throw new ApiError(UNREACHABLE)
  }
  await checkSession(response)

  // The dev proxy answers with an empty 502 when the backend is down, so the body may not be JSON.
  const result: (ResumeDocument & { detail?: unknown }) | null = await response.json().catch(() => null)
  if (response.ok && result?.text) return { text: result.text, document: result as ResumeDocument }
  throw new ApiError(typeof result?.detail === 'string' ? result.detail : UNREACHABLE)
}

type Importance = 'required' | 'preferred' | 'unspecified'

/** The parts of the scoring v2 response the UI reads (see backend scoring_v2/overall_score.py). */
export interface ScoringV2Response {
  session_id: string
  skill_scores: {
    skills: { jd_name: string; importance: Importance; matched: boolean; matches: { original_text: string }[] }[]
    coverage: Record<Importance, { matched: number; requested: number }>
  }
  relevance_scores: { jev_confidence: number | null }
  overall: {
    skill_score_100: number | null
    relevance_score_100: number | null
    overall_score_100: number | null
    method: 'weighted_skills_and_relevance' | 'relevance_only' | null
    provisional: boolean
  }
}

const LOW_CONFIDENCE = 0.6

/** Maps the v2 response onto the Analysis shape the result, chat, improve and tracker pages already use. */
export function toAnalysis(input: ScoreInput, result: ScoringV2Response): Analysis {
  const { skill_scores: skills, relevance_scores: relevance, overall: score } = result
  if (score.overall_score_100 === null || score.relevance_score_100 === null) {
    throw new ApiError('Your experience could not be assessed for this job, so no score was produced. Try again in a moment.')
  }
  const overall = Math.round(score.overall_score_100)
  const band = bandForScore(overall)
  const relevanceOnly = score.method === 'relevance_only'
  const required = skills.coverage.required

  const relevancePart: ScorePart = {
    label: 'Experience relevance', weight: relevanceOnly ? 100 : 60, score: Math.round(score.relevance_score_100),
    detail: 'How closely your work and project experience matches the role',
  }
  const parts: ScorePart[] = relevanceOnly || score.skill_score_100 === null ? [relevancePart] : [
    { label: 'Skills coverage', weight: 40, score: Math.round(score.skill_score_100),
      detail: `${required.matched} of ${required.requested} required skills found` },
    relevancePart,
  ]

  const requirements: RequirementResult[] = skills.skills.map(skill => ({
    text: skill.jd_name,
    kind: 'skill',
    importance: skill.importance === 'required' ? 'must' : 'preferred',
    tier: skill.matched ? 'listed' : 'missing',
    credit: skill.matched ? 1 : 0,
    evidence: skill.matches[0]?.original_text ?? null,
    method: skill.matched ? 'exact' : null,
  }))

  const missing = skills.skills.filter(skill => !skill.matched)
  const recommendations: Recommendation[] = missing.map(skill => ({
    severity: skill.importance === 'required' ? 'high' : 'med',
    text: `Add evidence of **${skill.jd_name}** to your experience or skills, if you have it.`,
  }))
  if (!recommendations.length) {
    recommendations.push({ severity: 'low', text: 'Every skill listed in the job was found in your CV.' })
  }

  const reasons: string[] = []
  if (relevanceOnly) reasons.push('No skills were found in the job description, so this score is based on experience only.')
  else if (score.provisional) reasons.push('The job requirements were extracted automatically and have not been reviewed.')
  const unsure = relevance.jev_confidence !== null && relevance.jev_confidence < LOW_CONFIDENCE
  if (unsure) reasons.push('The experience assessment was uncertain for this match.')

  return {
    ...input,
    id: crypto.randomUUID(),
    sessionId: result.session_id,
    overall,
    band,
    bandLabel: BAND_LABEL[band],
    parts,
    matched: skills.skills.filter(skill => skill.matched).map(skill => skill.jd_name),
    missing: missing.map(skill => skill.jd_name),
    recommendations,
    requirements,
    confidence: { level: unsure ? 'low' : reasons.length ? 'medium' : 'high', reasons },
    cap: null,
    engineVersion: 'scoring-v2',
    methodology: relevanceOnly ? [
      '**Experience relevance (100%)**: a model rates how well your work and project experience fits the job.',
      'No skills were extracted from the job description, so skills coverage is left out.',
    ] : [
      '**Skills coverage (40%)**: skills extracted from the job description, matched by exact name or a known alias in your experience and skills sections. Required skills count most, then preferred.',
      '**Experience relevance (60%)**: a model rates how well your work and project experience fits the job.',
    ],
  }
}

async function analyze(input: ScoreInput) {
  if (!input.document) throw new ApiError(NEEDS_PDF)

  let response: Response
  try {
    response = await fetch('/api/scoring/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: input.title, company: input.company, jd: input.jd, document: input.document }),
    })
  } catch {
    throw new ApiError(SCORING_UNREACHABLE)
  }
  await checkSession(response)

  const result: (ScoringV2Response & { detail?: unknown }) | null = await response.json().catch(() => null)
  if (response.ok && result) return toAnalysis(input, result)
  if (response.status === 422 && Array.isArray(result?.detail)) {
    const labels: Record<string, string> = { title: 'Job title', company: 'Company', jd: 'Job description', document: 'CV' }
    const messages = result.detail.flatMap(issue => {
      if (!issue || typeof issue.msg !== 'string') return []
      const field = Array.isArray(issue.loc) ? issue.loc[1] : undefined
      return [`${labels[field] ?? 'Request'}: ${issue.msg}`]
    })
    throw new ApiError(messages.join('\n') || 'Check your job description and CV, then try again.')
  }
  throw new ApiError(typeof result?.detail === 'string' ? result.detail : SCORING_UNREACHABLE)
}

export const httpDocuments = { extract }
/** A saved session: the /analyze response plus the inputs it scored (backend scoring.py load_session). */
type SavedSession = ScoringV2Response & { title: string; company: string; jd: string; document: ResumeDocument }

async function load(sessionId: string) {
  let response: Response
  try {
    response = await fetch(`/api/scoring/sessions/${encodeURIComponent(sessionId)}`)
  } catch {
    throw new ApiError(SCORING_UNREACHABLE)
  }
  await checkSession(response)

  const result: (SavedSession & { detail?: unknown }) | null = await response.json().catch(() => null)
  if (response.ok && result) {
    const { title, company, jd, document } = result
    return toAnalysis({ title, company, jd, cv: document.text, document }, result)
  }
  throw new ApiError(typeof result?.detail === 'string' ? result.detail : SCORING_UNREACHABLE)
}

export const httpScoring = { analyze, load }

const IMPROVEMENT_UNREACHABLE = 'The improvement service could not be reached. Try again in a moment.'

/** One JD requirement's result from POST /api/improvement/{session_id} (backend improvement/src/cv_improvement.py). */
export interface ImprovementResult {
  requirement_id: string
  requirement: string
  fit_label: 'good_fit' | 'potential_fit' | 'no_fit' | null
  status: 'generated' | 'clarification_needed' | 'missing_evidence' | 'review_needed'
  recommendations: {
    original_text: string | null
    improved_text: string | null
    explanation: string
    clarification_question: string | null
  }[]
}

const FIT_LABEL: Record<NonNullable<ImprovementResult['fit_label']>, string> = {
  good_fit: 'Good fit', potential_fit: 'Potential fit', no_fit: 'No fit',
}

const shorten = (text: string, max = 70) => text.length > max ? `${text.slice(0, max).trimEnd()}…` : text

/** Rewrites become text replacements the user opts into; clarification questions become non-editable rows. */
export function toChanges(cv: string, results: ImprovementResult[]): Change[] {
  return results.flatMap(result => result.recommendations.flatMap((rec, i): Change[] => {
    const id = `${result.requirement_id}:${i}`
    const labels = [FIT_LABEL[result.fit_label ?? 'no_fit'], shorten(result.requirement)]
    if (rec.original_text && rec.improved_text) {
      return [{
        id, type: 'Alignment', labels, before: rec.original_text, after: rec.improved_text, reason: rec.explanation,
        note: findText(cv, rec.original_text) ? undefined : "This text wasn't found in your CV as written, so the preview can't apply it. Copy it in manually.",
        acceptedByDefault: false,
        edit: { kind: 'replaceText', find: rec.original_text, text: rec.improved_text },
      }]
    }
    if (rec.clarification_question) {
      return [{
        id, type: 'Question', labels, before: result.requirement, after: rec.clarification_question, reason: rec.explanation,
        acceptedByDefault: false, edit: { kind: 'none' },
      }]
    }
    return []
  }))
}

async function suggest(analysis: Analysis) {
  if (!analysis.sessionId) throw new ApiError('Score your CV again to get tailored improvements.')

  let response: Response
  try {
    response = await fetch(`/api/improvement/${encodeURIComponent(analysis.sessionId)}`, { method: 'POST' })
  } catch {
    throw new ApiError(IMPROVEMENT_UNREACHABLE)
  }
  await checkSession(response)

  const result: ImprovementResult[] | { detail?: unknown } | null = await response.json().catch(() => null)
  if (response.ok && Array.isArray(result)) return toChanges(analysis.cv, result)
  const detail = result && !Array.isArray(result) ? result.detail : undefined
  throw new ApiError(typeof detail === 'string' ? detail : IMPROVEMENT_UNREACHABLE)
}

export const httpImprovement = { suggest }

const TRACKER_UNREACHABLE = 'The tracker could not be reached. Try again in a moment.'

/** JSON call to /api/tracker; resolves to the body, or null for 204. */
async function trackerRequest(path: string, method: string, body?: unknown) {
  let response: Response
  try {
    response = await fetch(`/api/tracker${path}`, body === undefined ? { method } : {
      method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    })
  } catch {
    throw new ApiError(TRACKER_UNREACHABLE)
  }
  await checkSession(response)
  if (response.status === 204) return null
  const result: unknown = await response.json().catch(() => null)
  if (response.ok && result !== null) return result
  const detail = (result as { detail?: unknown } | null)?.detail
  throw new ApiError(typeof detail === 'string' ? detail : TRACKER_UNREACHABLE)
}

export const httpTracker = {
  list: async () => await trackerRequest('', 'GET') as TrackerEntry[],
  add: async ({ role, company, sessionId }: NewTrackerEntry) =>
    await trackerRequest('', 'POST', { role, company, session_id: sessionId }) as TrackerEntry,
  updateStatus: async (id: string, status: Status) => { await trackerRequest(`/${encodeURIComponent(id)}`, 'PATCH', { status }) },
  remove: async (id: string) => { await trackerRequest(`/${encodeURIComponent(id)}`, 'DELETE') },
}
