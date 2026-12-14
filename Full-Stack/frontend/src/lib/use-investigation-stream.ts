import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api, type InvestigationEvent } from '@/lib/api'

export function useInvestigationStream(id: string) {
  const client = useQueryClient()
  const [events, setEvents] = useState<InvestigationEvent[]>([])
  const [connection, setConnection] = useState<'connecting' | 'live' | 'reconnecting' | 'saved'>('connecting')
  const [generation, setGeneration] = useState(0)
  useEffect(() => {
    let cursor = 0
    let disposed = false
    let source: EventSource | undefined
    let timer: ReturnType<typeof setTimeout> | undefined
    let retryTimer: ReturnType<typeof setTimeout> | undefined
    const saved = new Map<number, InvestigationEvent>()
    const refresh = () => {
      if (timer) return
      timer = setTimeout(() => {
        timer = undefined
        for (const name of ['investigation', 'messages', 'controls', 'evidence']) {
          void client.invalidateQueries({ queryKey: [name, id] })
        }
        void client.invalidateQueries({ queryKey: ['investigations'] })
      }, 200)
    }
    const merge = (incoming: InvestigationEvent[]) => {
      for (const event of incoming) {
        if (event.schema_version !== 1 || event.sequence <= cursor) continue
        saved.set(event.sequence, event)
        cursor = event.sequence
      }
      if (!disposed) setEvents([...saved.values()].sort((a, b) => a.sequence - b.sequence))
    }
    async function connect() {
      try {
        // Drain history before subscribing; SSE replays anything saved during this fetch.
        let page: InvestigationEvent[]
        do {
          page = await api<InvestigationEvent[]>(`/investigations/${id}/events?after=${cursor}`)
          if (disposed) return
          merge(page)
        } while (page.length === 100)
        if (disposed) return
        source = new EventSource(`/api/investigations/${id}/stream?after=${cursor}`)
        source.onopen = () => setConnection('live')
        source.addEventListener('investigation', event => {
          try {
            merge([JSON.parse((event as MessageEvent).data) as InvestigationEvent])
            refresh()
          } catch { setConnection('reconnecting') }
        })
        source.addEventListener('stream.closed', () => {
          source?.close()
          setConnection('saved')
          refresh()
        })
        source.onerror = () => { if (!disposed) setConnection('reconnecting') }
      } catch {
        if (!disposed) {
          setConnection('reconnecting')
          retryTimer = setTimeout(() => { void connect() }, 2000)
        }
      }
    }
    void connect()
    return () => { disposed = true; source?.close(); if (timer) clearTimeout(timer); if (retryTimer) clearTimeout(retryTimer) }
  }, [id, client, generation])
  return { events, connection, reconnect: () => { setConnection('connecting'); setGeneration(value => value + 1) } }
}
