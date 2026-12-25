// Список участников для организаторов (задание, часть 3).
// Email в браузер не передаётся: на странице он не нужен, а в HTML попадать ему незачем.
export default defineEventHandler(async (event) => {
    const { status, data } = await callApi(event, `/api/events/${idParam(event)}/registrations`)
    setResponseStatus(event, status)
    if (status !== 200 || !Array.isArray(data)) {
        return data ?? null
    }
    return data.map(({ email: _email, ...rest }: { email?: string }) => rest)
})
