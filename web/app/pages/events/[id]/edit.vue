<script setup lang="ts">
import type { Club, EventItem, Room } from '~/types/api'
import type { EventFormValues } from '~/components/EventForm.vue'

definePageMeta({ middleware: 'auth' })
useSeoMeta({ title: 'Изменить мероприятие', robots: 'noindex' })

const route = useRoute()
const user = useUser()

const { data: event, error: loadError } = await useFetch<EventItem>(() => `/api/events/${route.params.id}`)
if (loadError.value) {
  throw createError({ status: loadError.value.status === 404 ? 404 : 502, message: 'Мероприятие не найдено', fatal: true })
}

// Прямой заход на /edit без прав: 403, даже если кнопки на странице нет.
if (event.value && !canManageClub(user.value, event.value.club_id)) {
  throw createError({ status: 403, statusText: 'Forbidden', message: 'Менять мероприятие могут организаторы клуба', fatal: true })
}

const { data: options } = await useFetch<{ clubs: Club[], rooms: Room[] }>('/bff/event-form')

// Дата и время в Томске, а не в часовом поясе браузера.
const tomskParts = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Tomsk', year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})

function parts(iso: string) {
  const map = Object.fromEntries(tomskParts.formatToParts(new Date(iso)).map(p => [p.type, p.value]))
  return { date: `${map.year}-${map.month}-${map.day}`, time: `${map.hour}:${map.minute}` }
}

const initial = computed<EventFormValues>(() => {
  const e = event.value!
  const start = parts(e.starts_at)
  return {
    title: e.title,
    description: e.description,
    club_id: e.club_id,
    room_id: e.room_id,
    date: start.date,
    start: start.time,
    end: parts(e.ends_at).time,
    capacity: e.capacity,
  }
})

const error = ref('')
const pending = ref(false)

async function submit(payload: Record<string, unknown>) {
  error.value = ''
  pending.value = true
  try {
    await $fetch(`/bff/events/${route.params.id}`, { method: 'PATCH', body: payload })
    await navigateTo(`/events/${route.params.id}`)
  }
  catch (e) {
    error.value = apiErrorMessage(e)
  }
  finally {
    pending.value = false
  }
}
</script>

<template>
  <div>
    <h1>Изменить мероприятие</h1>
    <EventForm
      v-if="event"
      :initial="initial"
      :options="options ?? { clubs: [], rooms: [] }"
      submit-label="Сохранить"
      :error="error"
      :pending="pending"
      lock-club
      @submit="submit"
    />
  </div>
</template>
