import { Link } from 'react-router-dom'
import { STATUSES, type Status, type TrackerEntry } from '../api/types'
import { Badge, EmptyState, ErrorAlert, PageHead } from '../components/ui'
import { useRemoveTrackerEntry, useTrackerEntries, useUpdateTrackerStatus } from '../hooks/useTracker'
import { BAND_BADGE, bandForScore } from '../lib/bands'
import { useToast } from '../state/useToast'

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

function ImprovementCell({ entry }: { entry: TrackerEntry }) {
  if (entry.score === null) return <span className="text-muted">—</span>
  if (!entry.improvement) return <span className="text-muted">Not run</span>
  const { rewrites, questions } = entry.improvement
  if (!rewrites && !questions) return <span className="text-muted">No suggestions</span>
  return <>{[rewrites && plural(rewrites, 'rewrite'), questions && plural(questions, 'question')].filter(Boolean).join(' · ')}</>
}

function EntryRow({ entry }: { entry: TrackerEntry }) {
  const toast = useToast()
  const updateStatus = useUpdateTrackerStatus()
  const removeEntry = useRemoveTrackerEntry()

  const changeStatus = (status: Status) =>
    updateStatus.mutate({ id: entry.id, status }, { onSuccess: () => toast(`Status updated to ${status}`) })

  return (
    <tr>
      <td className="table-cell">{entry.role}</td>
      <td className="table-cell">{entry.company}</td>
      <td className="table-cell">
        {entry.score === null
          ? <span className="text-muted">Not scored</span>
          : <Badge className={BAND_BADGE[bandForScore(entry.score)]}>{entry.score}</Badge>}
      </td>
      <td className="table-cell"><ImprovementCell entry={entry} /></td>
      <td className="table-cell">
        <select aria-label={`Status of ${entry.role}`} className="input !w-auto !px-2 !py-[5px]" value={entry.status} onChange={e => changeStatus(e.target.value as Status)}>
          {STATUSES.map(status => <option key={status}>{status}</option>)}
        </select>
      </td>
      <td className="table-cell text-muted">{entry.date}</td>
      <td className="table-cell whitespace-nowrap">
        {entry.sessionId && (
          <Link className="btn btn-sm" aria-label={`Open ${entry.role}`} to={`/tracker/${encodeURIComponent(entry.sessionId)}/score`}>Open</Link>
        )}
        <button
          type="button"
          className="btn btn-sm border-transparent! bg-transparent!"
          aria-label={`Remove ${entry.role}`}
          onClick={() => removeEntry.mutate(entry.id, { onSuccess: () => toast('Application removed') })}
        >
          Remove
        </button>
      </td>
    </tr>
  )
}

export function TrackerPage() {
  const { data: entries = [], error } = useTrackerEntries()

  return (
    <>
      <PageHead title="Application Tracker" subtitle="Keep every scored application in one place." />
      <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {STATUSES.map(status => (
          <div key={status} className="rounded-xl border border-line bg-surface px-4 py-3.5">
            <b className="block text-2xl">{entries.filter(e => e.status === status).length}</b>
            <span className="text-[13px] text-muted">{status}</span>
          </div>
        ))}
      </div>
      <div className="card">
        {error && <ErrorAlert>{error.message}</ErrorAlert>}
        {!error && !entries.length && (
          <EmptyState icon="▤" title="No applications yet">
            <p className="text-[13px]">Score an application and click <b>Save to tracker</b>.</p>
            <Link className="btn mt-4" to="/score">Score an application</Link>
          </EmptyState>
        )}
        {entries.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr>
                  <th className="table-head">Role</th>
                  <th className="table-head">Company</th>
                  <th className="table-head">Match Score</th>
                  <th className="table-head">Improvement</th>
                  <th className="table-head">Status</th>
                  <th className="table-head">Added</th>
                  <th className="table-head" aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {entries.map(entry => <EntryRow key={entry.id} entry={entry} />)}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  )
}
