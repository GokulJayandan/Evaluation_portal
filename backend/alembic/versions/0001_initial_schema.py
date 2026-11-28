"""Initial schema for the evaluation platform."""
from alembic import op

from app.models import Base

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=False)
    op.execute("""
    CREATE OR REPLACE FUNCTION enforce_evaluation_score_bounds() RETURNS trigger AS $$
    DECLARE criterion_max numeric; criterion_places integer;
    BEGIN
      SELECT max_score, decimal_places INTO criterion_max, criterion_places
      FROM criteria
      WHERE id = NEW.criterion_id AND event_id = NEW.event_id AND criteria_version_id = NEW.criteria_version_id;
      IF NOT FOUND THEN RAISE EXCEPTION 'unknown criterion'; END IF;
      IF NEW.score < 0 OR NEW.score > criterion_max THEN RAISE EXCEPTION 'score outside criterion bounds'; END IF;
      IF NEW.score <> round(NEW.score, criterion_places) THEN RAISE EXCEPTION 'score precision exceeds criterion precision'; END IF;
      RETURN NEW;
    END;
    $$ LANGUAGE plpgsql
    """)
    op.execute("CREATE TRIGGER trg_evaluation_score_bounds BEFORE INSERT OR UPDATE ON evaluation_scores FOR EACH ROW EXECUTE FUNCTION enforce_evaluation_score_bounds()")
    op.execute("""
    CREATE OR REPLACE FUNCTION prevent_append_only_mutation() RETURNS trigger AS $$
    BEGIN RAISE EXCEPTION 'append-only history cannot be changed'; END;
    $$ LANGUAGE plpgsql
    """)
    op.execute("CREATE TRIGGER trg_audit_append_only BEFORE UPDATE OR DELETE ON audit_logs FOR EACH ROW EXECUTE FUNCTION prevent_append_only_mutation()")
    op.execute("CREATE TRIGGER trg_revision_append_only BEFORE UPDATE OR DELETE ON evaluation_revisions FOR EACH ROW EXECUTE FUNCTION prevent_append_only_mutation()")


def downgrade():
    op.execute("DROP TRIGGER IF EXISTS trg_revision_append_only ON evaluation_revisions")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_append_only ON audit_logs")
    op.execute("DROP TRIGGER IF EXISTS trg_evaluation_score_bounds ON evaluation_scores")
    op.execute("DROP FUNCTION IF EXISTS prevent_append_only_mutation()")
    op.execute("DROP FUNCTION IF EXISTS enforce_evaluation_score_bounds()")
    Base.metadata.drop_all(bind=op.get_bind(), checkfirst=True)
