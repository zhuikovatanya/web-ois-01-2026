import type { User } from '~/types/api'

// Может ли пользователь управлять мероприятием клуба: администратор, или организатор именно этого клуба.
// Совпадает с проверкой в API (ensure_can_manage), здесь она нужна только для показа кнопок и страницы.
export function canManageClub(user: User | null | undefined, clubId: number): boolean {
  if (!user) return false
  if (user.role === 'admin') return true
  return user.role === 'organizer' && user.clubs.some(club => club.id === clubId)
}
