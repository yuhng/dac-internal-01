/** Contract between the UI and the backend modules in the architecture reference. */

/** The structured CV from /api/documents/extract. The backend validates it, so the UI only reads a few fields. */
export interface ResumeDocument {
  document_id: string
  text: string
  [field: string]: unknown
}

export interface ScoreInput {
  title: string
  company: string
  jd: string
  cv: string
  /** Required by the scoring API; only an uploaded PDF produces one. */
  document?: ResumeDocument | null
}

export type Band = 'strong' | 'good' | 'fair' | 'weak'
export type Severity = 'high' | 'med' | 'low'

export interface ScorePart {
  label: string
  weight: number
  score: number
  detail: string
}

export interface Recommendation {
  severity: Severity
  /** Inline rich text, see RichText. */
  text: string
}

export type Tier = 'demonstrated' | 'implied' | 'listed' | 'related' | 'partial' | 'missing' | 'unassessed'

export interface RequirementResult {
  text: string
  kind: 'skill' | 'experience' | 'education'
  importance: 'must' | 'preferred'
  tier: Tier
  /** Null when the requirement could not be assessed and was left out of the score. */
  credit: number | null
  /** The line of the CV that supports this result. */
  evidence: string | null
  method: 'exact' | 'semantic' | null
}

export interface Analysis extends ScoreInput {
  id: string
  /** The backend scoring session; improvement loads this session's CV and JD. */
  sessionId?: string
  overall: number
  band: Band
  bandLabel: string
  parts: ScorePart[]
  matched: string[]
  missing: string[]
  recommendations: Recommendation[]
  requirements: RequirementResult[]
  /** How well the CV is written, separate from how well it fits the job. Not produced by scoring v2. */
  quality?: { score: number; parts: ScorePart[] }
  confidence: { level: 'high' | 'medium' | 'low'; reasons: string[] }
  /** The limit that lowered the score, if one did. */
  cap: number | null
  engineVersion: string
  /** How the score was produced, shown to the user as inline rich text. */
  methodology: string[]
}

export type ChangeType = 'Alignment' | 'Question'

export type ChangeEdit =
  /** Replaces the first match of `find`, ignoring whitespace differences (OCR text and CV text differ in spacing). */
  | { kind: 'replaceText'; find: string; text: string }
  /** Nothing to apply: a question for the user, shown instead of an edit. */
  | { kind: 'none' }

export interface Change {
  id: string
  type: ChangeType
  labels: string[]
  before: string
  after: string
  note?: string
  /** Why this edit is suggested. */
  reason?: string
  acceptedByDefault: boolean
  edit: ChangeEdit
}

export type RichBlock =
  | { kind: 'text'; text: string }
  | { kind: 'quote'; text: string }
  | { kind: 'list'; ordered: boolean; items: string[] }

export interface ChatRequest {
  message: string
  analysis: Analysis | null
}

export const STATUSES = ['Saved', 'Applied', 'Interview', 'Offer', 'Rejected'] as const
export type Status = (typeof STATUSES)[number]

export interface TrackerEntry {
  id: string
  /** The scoring session this entry was saved from; null for entries added by hand. */
  sessionId: string | null
  role: string
  company: string
  /** Read from the scoring session by the backend; null for entries added by hand. */
  score: number | null
  /** What the Improve page suggested for the session; null until improvement has run. */
  improvement: { rewrites: number; questions: number } | null
  status: Status
  date: string
}

/** With a sessionId the backend links the scoring session; without one it is a manual, unscored entry. */
export type NewTrackerEntry = Pick<TrackerEntry, 'role' | 'company'> & { sessionId?: string }

export interface ApiClient {
  documents: {
    /** Resolves to the CV's text and, for PDFs, its structured document. Rejects with ApiError if it can't be read. */
    extract(file: File): Promise<{ text: string; document: ResumeDocument | null }>
  }
  scoring: {
    analyze(input: ScoreInput): Promise<Analysis>
    /** Reopens a saved scoring session as it was scored. */
    load(sessionId: string): Promise<Analysis>
  }
  improvement: {
    suggest(analysis: Analysis): Promise<Change[]>
  }
  chat: {
    send(request: ChatRequest): Promise<RichBlock[]>
  }
  tracker: {
    list(): Promise<TrackerEntry[]>
    add(entry: NewTrackerEntry): Promise<TrackerEntry>
    updateStatus(id: string, status: Status): Promise<void>
    remove(id: string): Promise<void>
  }
}

/** An error whose message is safe to show to the user. */
export class ApiError extends Error {}
