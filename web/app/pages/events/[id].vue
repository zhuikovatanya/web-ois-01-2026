<script setup lang="ts">
import type { EventItem } from '~/types/api'

const route = useRoute()
const config = useRuntimeConfig()

const { data: fetchedEvent, error, refresh } = await useFetch<EventItem>(() => `/api/events/${route.params.id}`)

if (error.value) {
  const notFound = error.value.status === 404 || error.value.status === 422
  throw createError({
    status: notFound ? 404 : 502,
    statusText: notFound ? 'Not Found' : 'Bad Gateway',
    message: notFound ? 'Такого мероприятия нет' : 'Не удалось загрузить мероприятие',
    fatal: true,
  })
}

const lastEvent = shallowRef(fetchedEvent.value)
watch(fetchedEvent, (value) => { if (value) lastEvent.value = value })
const event = computed(() => fetchedEvent.value ?? lastEvent.value)
const statuses = useLiveStatus()
const connected = useLiveConnected()
const viewers = ref<number | null>(null)
const statusNow = computed(() => {
  const current = event.value
  if (!current) return undefined
  if (error.value?.status === 404) return 'unavailable'
  return statuses.value[current.id] ?? current.status
})
// A reconnect may have missed cancellation. A fresh API read reconciles the detail.
watch(connected, (online) => { if (online) void refresh() })
let stopViewers: (() => void) | undefined
onMounted(() => {
  watch(() => statusNow.value === "published" ? event.value?.id : undefined, (id) => {
    stopViewers?.()
    if (!id) return
    stopViewers = watchVisibleStream(`/api/live/events/${id}/viewers`, (source) => {
      source.addEventListener('viewers', (message) => { viewers.value = JSON.parse(message.data) })
    }, () => { viewers.value = null })
  }, { immediate: true })
})
onBeforeUnmount(() => stopViewers?.())

const when = computed(() =>
    event.value ? `${formatDate(event.value.starts_at)}, ${formatTimeRange(event.value.starts_at, event.value.ends_at)}` : '',
)

const description = computed(() =>
    event.value ? `${when.value}, ${event.value.room.name}. ${event.value.description}` : '',
)

useSeoMeta({
  title: () => event.value?.title,
  description,
  ogTitle: () => event.value?.title,
  ogDescription: description,
  ogImage: `${config.public.siteUrl}/og-default.png`,
  ogImageWidth: 1200,
  ogImageHeight: 630,
  ogUrl: () => `${config.public.siteUrl}/events/${route.params.id}`,
  ogType: 'website',
  ogSiteName: 'WEB-ОИС',
  ogLocale: 'ru_RU',
  twitterCard: 'summary_large_image',
})
</script>

<template>
  <article v-if="event" class="event">
    <NuxtLink to="/" class="back">← Вся афиша</NuxtLink>
    <p class="card__club">{{ event.club?.name }}</p>
    <h1>{{ event.title }}</h1>

    <dl class="facts">
      <dt>Когда</dt>
      <dd>{{ when }}</dd>
      <dt>Где</dt>
      <dd>{{ event.room?.name }}, {{ event.room?.building }}</dd>
      <dt>Места</dt>
      <dd><SeatsLabel v-if="statusNow === 'published'" :event="event" show-capacity /><span v-else>мест нет</span></dd>
    </dl>

    <p class="event__description">{{ event.description }}</p>

    <p v-if="viewers !== null">Сейчас смотрят: {{ viewers }}</p>

    <RegisterButton v-if="statusNow === 'published'" :event="event" @changed="refresh()" />
  </article>
</template>
