<script setup lang="ts">
import type { Club, EventPage } from '~/types/api'

const route = useRoute()
const config = useRuntimeConfig()
const slug = computed(() => String(route.params.slug))

const { data: club, error: clubError } = await useFetch<Club>(() => `/api/clubs/slug/${slug.value}`)

if (clubError.value) {
  const notFound = clubError.value.status === 404 || clubError.value.status === 422
  throw createError({
    status: notFound ? 404 : 502,
    statusText: notFound ? 'Not Found' : 'Bad Gateway',
    message: notFound ? 'Такого клуба нет' : 'Не удалось загрузить клуб',
    fatal: true,
  })
}

// Опубликованные мероприятия клуба: API отдаёт только published в списке афиши.
const { data: afisha } = await useFetch<EventPage>('/api/events', {
  query: computed(() => ({ club_id: club.value?.id, size: 100 })),
  immediate: true,
  watch: [club],
})

const events = computed(() => afisha.value?.items ?? [])

const description = computed(() => club.value?.description || `Мероприятия клуба «${club.value?.name ?? ''}»`)
const url = computed(() => `${config.public.siteUrl}/clubs/${slug.value}`)

useSeoMeta({
  title: () => club.value?.name,
  description,
  ogTitle: () => club.value?.name,
  ogDescription: description,
  ogImage: `${config.public.siteUrl}/og-default.png`,
  ogUrl: url,
  ogType: 'website',
  ogLocale: 'ru_RU',
  twitterCard: 'summary_large_image',
})
</script>

<template>
  <article v-if="club" class="club">
    <NuxtLink to="/" class="back">← Вся афиша</NuxtLink>
    <h1>{{ club.name }}</h1>
    <p class="event__description">{{ club.description }}</p>

    <h2>Мероприятия</h2>
    <p v-if="!events.length" class="empty">У клуба пока нет мероприятий</p>
    <div v-else class="grid">
      <EventCard v-for="event in events" :key="event.id" :event="event" />
    </div>
  </article>
</template>
