<script setup lang="ts">
import type { User } from '~/types/api'

const route = useRoute()
const user = useUser()

const fullName = ref('')
const email = ref('')
const password = ref('')
const pending = ref(false)
const general = ref('')
const fieldErrors = reactive<{ email: string, password: string }>({ email: '', password: '' })

const next = computed(() => {
  const value = String(route.query.next ?? '/')
  return value.startsWith('/') && !value.startsWith('//') && !value.startsWith('/\\') ? value : '/'
})

// Ошибки API раскладываются по полям: 409 и 422 с loc, оканчивающимся на email или password.
function showError(e: unknown) {
  const body = (e as { data?: { detail?: unknown } }).data
  const detail = body?.detail
  fieldErrors.email = ''
  fieldErrors.password = ''
  general.value = ''

  if (Array.isArray(detail)) {
    for (const item of detail as { loc?: unknown[], msg?: string }[]) {
      const field = String(item.loc?.at(-1) ?? '')
      if (field === 'password') fieldErrors.password = 'Пароль — не короче 15 символов'
      else if (field === 'email') fieldErrors.email = 'Проверьте адрес почты'
    }
    if (!fieldErrors.email && !fieldErrors.password) general.value = 'Проверьте данные формы'
    return
  }
  if (typeof detail === 'string' && detail.includes('уже зарегистрирован')) {
    fieldErrors.email = 'Этот email уже зарегистрирован'
    return
  }
  general.value = apiErrorMessage(e)
}

async function submit() {
  general.value = ''
  pending.value = true
  try {
    // Один запрос из браузера: BFF создаёт пользователя и сразу входит.
    user.value = await $fetch<User>('/bff/register', {
      method: 'POST',
      body: { full_name: fullName.value, email: email.value, password: password.value },
    })
    await navigateTo(next.value)
  }
  catch (e) {
    showError(e)
  }
  finally {
    pending.value = false
  }
}

useSeoMeta({ title: 'Регистрация', robots: 'noindex' })
</script>

<template>
  <form class="form" @submit.prevent="submit">
    <h1>Регистрация</h1>
    <label class="field">
      <span>Имя и фамилия</span>
      <input v-model.trim="fullName" required minlength="2" maxlength="200" autocomplete="name">
    </label>
    <label class="field">
      <span>Email</span>
      <input v-model.trim="email" type="email" required autocomplete="username">
      <small v-if="fieldErrors.email" class="form__error" role="alert">{{ fieldErrors.email }}</small>
    </label>
    <label class="field">
      <span>Пароль</span>
      <input v-model="password" type="password" required minlength="15" autocomplete="new-password">
      <small class="form__hint">Не короче 15 символов</small>
      <small v-if="fieldErrors.password" class="form__error" role="alert">{{ fieldErrors.password }}</small>
    </label>
    <p v-if="general" class="form__error" role="alert">{{ general }}</p>
    <button class="button" :disabled="pending">{{ pending ? 'Создаём аккаунт…' : 'Зарегистрироваться' }}</button>
    <p><NuxtLink :to="{ path: '/login', query: { next } }">Уже есть аккаунт? Войти</NuxtLink></p>
  </form>
</template>
