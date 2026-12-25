import json
from typing import Any

from sqladmin.audit import AuditEntry, DBAuditBackend
from starlette.requests import Request

from app.db import SessionLocal
from app.models import AuditLog


def _json_safe(value: Any) -> Any:
    """Даты и другие нестандартные значения превращаются в строки, чтобы сохранить в jsonb."""
    return json.loads(json.dumps(value, default=str, ensure_ascii=False))


class DatabaseAuditBackend(DBAuditBackend):
    """Пишет каждое изменение в админке в таблицу audit_log вместо лога приложения."""

    def build_row(self, entry: AuditEntry, actor: Any, request: Request) -> AuditLog:
        return AuditLog(
            created_at=entry.timestamp,
            user_id=actor,
            action=entry.action,
            section=entry.identity,
            object_id=entry.pk,
            changes=_json_safe(entry.changes) if entry.changes is not None else None,
        )


def write_audit(action: str, section: str, object_id: str | None, user_id: int | None,
                changes: dict | None = None) -> None:
    """Запись для действий, которые sqladmin сам не журналирует (например, «Опубликовать»)."""
    with SessionLocal() as session:
        session.add(
            AuditLog(
                user_id=user_id,
                action=action,
                section=section,
                object_id=object_id,
                changes=_json_safe(changes) if changes is not None else None,
            )
        )
        session.commit()
