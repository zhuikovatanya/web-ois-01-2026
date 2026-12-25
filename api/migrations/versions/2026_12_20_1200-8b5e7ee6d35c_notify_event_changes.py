"""Publish live seats on event updates."""

from alembic import op

revision = "8b5e7ee6d35c"
down_revision = "7222c5e25ea9"


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION notify_event_change() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            free integer;
        BEGIN
            free := CASE WHEN NEW.status = 'published' THEN
                greatest(0, NEW.capacity - (
                    SELECT count(*) FROM registrations
                    WHERE event_id = NEW.id AND status = 'active'
                ))
                ELSE 0 END;
            PERFORM pg_notify('seats', json_build_object(
                'event_id', NEW.id, 'free_seats', free,
                'status', NEW.status, 'capacity', NEW.capacity,
                'listing_changed', OLD.status IS DISTINCT FROM NEW.status
            )::text);
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("""
        CREATE TRIGGER events_notify_change AFTER UPDATE OF capacity, status ON events
        FOR EACH ROW WHEN (OLD.capacity IS DISTINCT FROM NEW.capacity
                        OR OLD.status IS DISTINCT FROM NEW.status)
        EXECUTE FUNCTION notify_event_change();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER events_notify_change ON events")
    op.execute("DROP FUNCTION notify_event_change()")
