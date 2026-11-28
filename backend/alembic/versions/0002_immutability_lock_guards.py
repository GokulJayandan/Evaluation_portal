"""Add case-insensitive team names and database-enforced rubric/score guards."""
from alembic import op

revision = "0002_guards"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_team_event_name_ci ON teams (event_id, lower(name))")
    op.execute("""
    CREATE OR REPLACE FUNCTION protect_published_criteria() RETURNS trigger AS $$
    DECLARE v_state text;
    BEGIN
      IF TG_TABLE_NAME = 'criteria_versions' THEN
        IF TG_OP = 'DELETE' AND OLD.state <> 'DRAFT' THEN RAISE EXCEPTION 'published criteria versions are immutable'; END IF;
        IF TG_OP = 'UPDATE' AND (NEW.event_id <> OLD.event_id OR NEW.version <> OLD.version OR NEW.created_by <> OLD.created_by OR NEW.created_at <> OLD.created_at) THEN RAISE EXCEPTION 'criteria version identity is immutable'; END IF;
        IF TG_OP = 'UPDATE' AND NOT ((OLD.state = 'DRAFT' AND NEW.state = 'ACTIVE') OR (OLD.state = 'ACTIVE' AND NEW.state = 'RETIRED') OR (OLD.state = NEW.state)) THEN RAISE EXCEPTION 'invalid criteria version transition'; END IF;
      ELSE
        SELECT state INTO v_state FROM criteria_versions WHERE id = OLD.criteria_version_id;
        IF v_state <> 'DRAFT' THEN RAISE EXCEPTION 'published criteria are immutable'; END IF;
      END IF;
      IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
      RETURN NEW;
    END;
    $$ LANGUAGE plpgsql
    """)
    op.execute("CREATE TRIGGER trg_criteria_version_immutable BEFORE UPDATE OR DELETE ON criteria_versions FOR EACH ROW EXECUTE FUNCTION protect_published_criteria()")
    op.execute("CREATE TRIGGER trg_criteria_immutable BEFORE UPDATE OR DELETE ON criteria FOR EACH ROW EXECUTE FUNCTION protect_published_criteria()")
    op.execute("""
    CREATE OR REPLACE FUNCTION enforce_evaluation_write_window() RETURNS trigger AS $$
    DECLARE target_eval uuid; target_event uuid; target_evaluator uuid; event_state text; lifecycle text; membership_state text; active_user boolean;
    BEGIN
      target_eval := CASE WHEN TG_OP = 'DELETE' THEN OLD.evaluation_id ELSE NEW.evaluation_id END;
      SELECT event_id, evaluator_id INTO target_event, target_evaluator FROM evaluations WHERE id = target_eval FOR KEY SHARE;
      IF target_event IS NULL THEN RAISE EXCEPTION 'evaluation not found'; END IF;
      SELECT lifecycle_state::text, evaluation_state::text INTO lifecycle, event_state FROM events WHERE id = target_event FOR UPDATE;
      SELECT status INTO membership_state FROM event_memberships WHERE event_id = target_event AND evaluator_id = target_evaluator;
      SELECT is_active INTO active_user FROM users WHERE id = target_evaluator;
      IF lifecycle <> 'ACTIVE' OR event_state <> 'OPEN' OR membership_state <> 'ACTIVE' OR NOT active_user THEN
        RAISE EXCEPTION 'evaluation writes are closed or evaluator is unauthorized';
      END IF;
      IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
      RETURN NEW;
    END;
    $$ LANGUAGE plpgsql
    """)
    op.execute("CREATE TRIGGER trg_evaluation_write_window BEFORE INSERT OR UPDATE OR DELETE ON evaluation_scores FOR EACH ROW EXECUTE FUNCTION enforce_evaluation_write_window()")


def downgrade():
    op.execute("DROP TRIGGER IF EXISTS trg_evaluation_write_window ON evaluation_scores")
    op.execute("DROP FUNCTION IF EXISTS enforce_evaluation_write_window()")
    op.execute("DROP TRIGGER IF EXISTS trg_criteria_immutable ON criteria")
    op.execute("DROP TRIGGER IF EXISTS trg_criteria_version_immutable ON criteria_versions")
    op.execute("DROP FUNCTION IF EXISTS protect_published_criteria()")
    op.execute("DROP INDEX IF EXISTS uq_team_event_name_ci")
