import type { MaybeRefOrGetter } from 'vue'
import type { EventItem } from '~/types/api'

export const useLiveSeats = () => useState<Record<number, number>>('live-seats', () => ({}))

export function useFreeSeats(event: MaybeRefOrGetter<Pick<EventItem, 'id' | 'free_seats'>>) {
    const live = useLiveSeats()
    return computed(() => {
        const { id, free_seats } = toValue(event)
        return live.value[id] ?? free_seats
    })
}
export const useLiveStatus = () => useState<Record<number, string>>('live-status', () => ({}))
export const useLiveCapacity = () => useState<Record<number, number>>('live-capacity', () => ({}))
export const useLiveConnected = () => useState('live-connected', () => false)

export function watchVisibleStream(path: string, configure: (source: EventSource) => void, onClose?: () => void) {
  let source: EventSource | undefined
  let hideTimer: ReturnType<typeof setTimeout> | undefined
  function open() {
    if (!source) {
      source = new EventSource(path)
      configure(source)
    }
  }
  function close() {
    if (!source) return
    source.close()
    source = undefined
    onClose?.()
  }
  function onVisibilityChange() {
    clearTimeout(hideTimer)
    if (document.visibilityState === 'visible') open()
    else hideTimer = setTimeout(close, 60_000)
  }
  document.addEventListener('visibilitychange', onVisibilityChange)
  onVisibilityChange()
  return () => {
    clearTimeout(hideTimer)
    document.removeEventListener('visibilitychange', onVisibilityChange)
    close()
  }
}

export const useLiveListingRevision = () => useState("live-listing-revision", () => 0)
