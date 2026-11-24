import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { Link, NavLink, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Analysis } from '../api/types'
import { Result } from '../components/ResultPanel'
import { EmptyState, ErrorAlert, PageHead } from '../components/ui'
import { ImprovementsLoader } from './ImprovePage'

/** Loads a saved scoring session from the tracker. Read-only: the current Score and Improve pages are left untouched. */
function useSavedSession() {
  const { sessionId = '' } = useParams()
  const query = useQuery({ queryKey: ['session', sessionId], queryFn: () => api.scoring.load(sessionId), staleTime: Infinity })
  return { sessionId, ...query }
}

const tab = ({ isActive }: { isActive: boolean }) => `btn btn-sm ${isActive ? 'btn-primary' : ''}`

/** Toolbar shared by both saved-session pages; each page brings its own heading. */
function SessionFrame({ analysis, error, children }: {
  analysis?: Analysis; error: Error | null; children(analysis: Analysis): ReactNode
}) {
  const { sessionId } = useSavedSession()
  const base = `/tracker/${encodeURIComponent(sessionId)}`
  const role = analysis ? `${analysis.title || 'Untitled role'}${analysis.company ? ` · ${analysis.company}` : ''}` : ''

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Link className="btn btn-sm" to="/tracker">← Tracker</Link>
        <span className="mr-auto text-[13px] text-muted">Saved session{role && `: ${role}`}</span>
        <NavLink className={tab} to={`${base}/score`}>Score</NavLink>
        <NavLink className={tab} to={`${base}/improve`}>Improvements</NavLink>
      </div>
      {error && <ErrorAlert>{error.message}</ErrorAlert>}
      {!error && !analysis && <div className="card"><EmptyState title="Loading session"><p className="text-[13px]">Fetching the saved score.</p></EmptyState></div>}
      {analysis && children(analysis)}
    </>
  )
}

export function SessionScorePage() {
  const { sessionId, data: analysis, error } = useSavedSession()
  return (
    <SessionFrame analysis={analysis} error={error}>
      {a => (
        <>
          <PageHead title="Match Score" subtitle="This application as it was scored. Score again on the Score page to compare." />
          <div className="card">
            <Result
              analysis={a}
              actions={<Link className="btn btn-primary" to={`/tracker/${encodeURIComponent(sessionId)}/improve`}>View improvements →</Link>}
            />
          </div>
        </>
      )}
    </SessionFrame>
  )
}

export function SessionImprovePage() {
  const { sessionId, data: analysis, error } = useSavedSession()
  // Ticks stay on this page; they aren't saved and don't affect the current Improve page.
  const [selection, setSelection] = useState<Record<string, boolean>>({})
  return (
    <SessionFrame analysis={analysis} error={error}>
      {a => (
        <ImprovementsLoader
          analysis={a}
          view={{ selection, setSelection, scorePath: `/tracker/${encodeURIComponent(sessionId)}/score`, saved: true }}
        />
      )}
    </SessionFrame>
  )
}
