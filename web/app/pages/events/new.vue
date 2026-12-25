<script setup lang="ts">
import type { Club, EventItem, Room } from '~/types/api'
import type { EventFormValues } from '~/components/EventForm.vue'

definePageMeta({ middleware: 'organizer' })
useSeoMeta({ title: 'Новое мероприятие', robots: 'noindex' })

const { data: options } = await useFetch<{ clubs: Club[], rooms: Room[] }>('/bff/event-form')

const onlyClub = options.value?.clubs.length === 1 ? options.value.clubs[0]!.id : null

const initial: EventFormValues = {
  title: '',
  description: '',
  club_id: onlyClub,
  room_id: null,
  date: '',
  start: '18:00',
  end: '20:00',
  capacity: 30,
}

const error = ref('')
const pending = ref(false)

async function submit(payload: Record<string, unknown>) {
  error.value = ''
  pending.value = true
  try {
    const created = await $fetch<EventItem>('/bff/events', { method: 'POST', body: payload })
    await navigateTo(`/events/${created.id}`)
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
    <h1>Новое мероприятие</h1>
    <EventForm
      :initial="initial"
      :options="options ?? { clubs: [], rooms: [] }"
      submit-label="Создать"
      :error="error"
      :pending="pending"
      @submit="submit"
    />
  </div>
</template>
