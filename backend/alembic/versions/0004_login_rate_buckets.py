"""Create the login rate limit table for databases at revision 0003."""
from alembic import op

revision = "0004_login_rate_buckets"
down_revision = "0003_lock_order"
branch_labels = None
depends_on = None


def upgrade():
    # The initial migration creates current ORM metadata for fresh installs.
    # Existing installations at 0003 need this explicit forward migration.
    op.execute("""
    CREATE TABLE IF NOT EXISTS login_rate_buckets (
        key_hash BYTEA PRIMARY KEY,
        window_started_at TIMESTAMP WITH TIME ZONE NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        blocked_until TIMESTAMP WITH TIME ZONE
    )
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS login_rate_buckets")
