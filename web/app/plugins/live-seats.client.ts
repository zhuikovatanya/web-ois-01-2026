import type { SeatsUpdate } from '~/types/api'

export default defineNuxtPlugin(() => {
  const live = useLiveSeats()
  const statuses = useLiveStatus()
  const capacities = useLiveCapacity()
  const connected = useLiveConnected()
  const listingRevision = useLiveListingRevision()

  onNuxtReady(() => {
    const stop = watchVisibleStream('/api/live/seats', (source) => {
      source.addEventListener('open', () => { connected.value = source.readyState === EventSource.OPEN })
      source.addEventListener('error', () => { connected.value = source.readyState === EventSource.OPEN })
      source.addEventListener('snapshot', (message) => {
        const items: SeatsUpdate[] = JSON.parse(message.data)
        live.value = Object.fromEntries(items.map(item => [item.event_id, item.free_seats]))
        statuses.value = Object.fromEntries(items.map(item => [item.event_id, item.status ?? 'published']))
        capacities.value = Object.fromEntries(items.flatMap(item =>
          item.capacity === undefined ? [] : [[item.event_id, item.capacity]],
        ))
      })
      source.addEventListener('seats', (message) => {
        const { event_id, free_seats, status, capacity, listing_changed }: SeatsUpdate = JSON.parse(message.data)
        live.value[event_id] = free_seats
        if (status !== undefined) statuses.value[event_id] = status
        if (capacity !== undefined) capacities.value[event_id] = capacity
        if (listing_changed) listingRevision.value++
      })
    }, () => { connected.value = false })
    if (import.meta.hot) import.meta.hot.dispose(stop)
  })
})
