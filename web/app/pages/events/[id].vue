<script setup lang="ts">
import type { EventItem } from '~/types/api'

interface Participant {
  user_id: number
  full_name: string
  created_at: string
}

const route = useRoute()
const config = useRuntimeConfig()
const user = useUser()

const { data: event, error, refresh } = await useFetch<EventItem>(() => `/api/events/${route.params.id}`)

if (error.value) {
  const notFound = error.value.status === 404 || error.value.status === 422
  throw createError({
    status: notFound ? 404 : 502,
    statusText: notFound ? 'Not Found' : 'Bad Gateway',
    message: notFound ? 'Такого мероприятия нет' : 'Не удалось загрузить мероприятие',
    fatal: true,
  })
}

const timeOf = (iso: string) => new Intl.DateTimeFormat('ru-RU', { timeZone: 'Asia/Tomsk', hour: '2-digit', minute: '2-digit' }).format(new Date(iso))

const STATUS: Record<string, string> = {
  pending: 'На модерации',
  rejected: 'Отклонено',
  cancelled: 'Отменено',
}

const when = computed(() =>
    event.value ? `${formatDate(event.value.starts_at)}, ${formatTimeRange(event.value.starts_at, event.value.ends_at)}` : '',
)

const description = computed(() =>
    event.value ? `${when.value}, ${event.value.room.name}. ${event.value.description}` : '',
)

// Кнопка «Изменить» и список участников — только администратору и организаторам клуба (BR-10).
const canManage = computed(() => canManageClub(user.value, event.value?.club_id ?? -1))

// Список участников грузится в браузере: в HTML страницы с сервера его нет.
const { data: participants } = await useFetch<Participant[]>(
    () => `/bff/events/${route.params.id}/participants`,
    { server: false, immediate: canManage.value, watch: [canManage] },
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
  <div>
    <article v-if="event && route.name === 'events-id'" class="event">
      <NuxtLink to="/" class="back">← Вся афиша</NuxtLink>
      <p class="card__club">{{ event.club?.name }}</p>
      <h1>{{ event.title }}</h1>

      <dl class="facts">
        <dt>Когда</dt>
        <dd>{{ when }}</dd>
        <dt>Где</dt>
        <dd>{{ event.room?.name }}, {{ event.room?.building }}</dd>
        <dt>Места</dt>
        <dd class="seats" :class="{ 'seats--none': event.free_seats <= 0 }">
          {{ seatsLabel(event.free_seats) }} из {{ event.capacity }}
        </dd>
      </dl>

      <p class="event__description">{{ event.description }}</p>

      <p v-if="event.status !== 'published'" class="form__hint">{{ STATUS[event.status] ?? event.status }}</p>

      <NuxtLink v-if="canManage" class="button button--ghost" :to="`/events/${event.id}/edit`">Изменить</NuxtLink>

      <RegisterButton v-if="event.status === 'published'" :event="event" @changed="refresh()" />

      <section v-if="canManage" class="participants">
        <h2>Участники ({{ participants?.length ?? 0 }})</h2>
        <ol v-if="participants?.length">
          <li v-for="p in participants" :key="p.user_id">
            {{ p.full_name }}, записан {{ formatDate(p.created_at) }}, {{ timeOf(p.created_at) }}
          </li>
        </ol>
        <p v-else>Пока никто не записан.</p>
      </section>
    </article>

    <NuxtPage />
  </div>
</template>
