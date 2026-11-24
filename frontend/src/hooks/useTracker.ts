import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import type { Analysis, NewTrackerEntry, Status } from '../api/types'
import { useToast } from '../state/useToast'

const TRACKER_KEY = ['tracker']

export const useTrackerEntries = () => useQuery({ queryKey: TRACKER_KEY, queryFn: api.tracker.list })

function useInvalidateTracker() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: TRACKER_KEY })
}

export function useAddTrackerEntry() {
  const onSuccess = useInvalidateTracker()
  return useMutation({ mutationFn: (entry: NewTrackerEntry) => api.tracker.add(entry), onSuccess })
}

/** Saves a scored application by its session; the tracker reads score and improvement from it. Saving twice keeps one entry. */
export function useSaveToTracker(analysis: Analysis) {
  const addEntry = useAddTrackerEntry()
  const toast = useToast()
  const save = () => addEntry.mutate(
    { role: analysis.title || 'Untitled role', company: analysis.company || '—', sessionId: analysis.sessionId },
    { onSuccess: () => toast('Saved to tracker'), onError: error => toast(error.message) },
  )
  return { save, saving: addEntry.isPending }
}

export function useUpdateTrackerStatus() {
  const onSuccess = useInvalidateTracker()
  return useMutation({
    mutationFn: ({ id, status }: { id: string; status: Status }) => api.tracker.updateStatus(id, status),
    onSuccess,
  })
}

export function useRemoveTrackerEntry() {
  const onSuccess = useInvalidateTracker()
  return useMutation({ mutationFn: (id: string) => api.tracker.remove(id), onSuccess })
}
