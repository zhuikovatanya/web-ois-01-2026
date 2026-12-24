-- 1. Клубы и их опубликованные мероприятия.
-- Клубы без опубликованных мероприятий попадают в результат с нулём. Сортировка по числу, по убыванию.
SELECT c.name,
       COUNT(e.id) FILTER (WHERE e.status = 'published') AS published
FROM clubs c
         LEFT JOIN events e ON e.club_id = c.id
GROUP BY c.id, c.name
ORDER BY published DESC, c.name;

-- 2. Организаторы и клубы, которые они ведут. Клубы одной строкой через запятую, по алфавиту.
SELECT u.full_name,
       string_agg(c.name, ', ' ORDER BY c.name) AS clubs
FROM users u
         JOIN club_organizers co ON co.user_id = u.id
         JOIN clubs c ON c.id = co.club_id
GROUP BY u.id, u.full_name
ORDER BY u.full_name;

-- 3. Активные студенты: у кого две и больше активных записи, и сколько их.
SELECT u.full_name,
       COUNT(*) AS count
FROM users u
         JOIN registrations r ON r.user_id = u.id AND r.status = 'active'
GROUP BY u.id, u.full_name
HAVING COUNT(*) >= 2
ORDER BY u.full_name;

-- 4. Загрузка аудиторий в ноябре 2026: часы занятости мероприятиями на модерации и опубликованными.
-- Отменённые не считаются. Аудитория без подходящих мероприятий попадает с нулём.
SELECT r.name,
       ROUND(COALESCE(SUM(EXTRACT(EPOCH FROM (e.ends_at - e.starts_at))) / 3600, 0)::numeric, 2) AS hours
FROM rooms r
         LEFT JOIN events e
                   ON e.room_id = r.id
                       AND e.status IN ('pending', 'published')
                       AND e.starts_at >= timestamptz '2026-11-01 00:00+07'
                       AND e.starts_at < timestamptz '2026-12-01 00:00+07'
GROUP BY r.id, r.name
ORDER BY hours DESC, r.name;

-- 5. Мероприятия с тегом «IT» по времени начала.
SELECT e.title,
       e.starts_at
FROM events e
         JOIN event_tags et ON et.event_id = e.id
         JOIN tags t ON t.id = et.tag_id
WHERE t.name = 'IT'
ORDER BY e.starts_at;
