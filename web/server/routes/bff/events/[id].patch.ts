// Изменение мероприятия (задание, часть 2): номер — только цифры, как и в остальных маршрутах.
export default defineEventHandler((event) => {
    return readBody(event).then(body =>
        relayApi(event, `/api/events/${idParam(event)}`, { method: 'PATCH', body }),
    )
})
