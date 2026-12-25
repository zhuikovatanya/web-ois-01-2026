// Регистрация и вход в один запрос из браузера (задание, часть 1).
// BFF создаёт пользователя и сразу входит под ним: браузер получает cookie сессии без второго ввода пароля.
export default defineEventHandler(async (event) => {
    const body = (await readBody(event)) as { email?: string; full_name?: string; password?: string }

    const created = await callApi(event, '/api/auth/register', {
        method: 'POST',
        body: { email: body.email, full_name: body.full_name, password: body.password },
    })
    if (created.status !== 201) {
        setResponseStatus(event, created.status)
        return created.data
    }

    const login = await callApi(event, '/api/auth/login', {
        method: 'POST',
        body: { email: body.email, password: body.password },
    })
    setResponseStatus(event, login.status)
    return login.data
})
