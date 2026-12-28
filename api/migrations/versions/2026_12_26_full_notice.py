"""Однократное уведомление организаторов о заполнении мероприятия."""
from alembic import op
import sqlalchemy as sa

revision = "f1b8c2f011de"
down_revision = "feb606f95fce"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("events", sa.Column("full_notice_queued", sa.Boolean(),
                                      nullable=False, server_default=sa.text("false")))


def downgrade():
    op.drop_column("events", "full_notice_queued")
