"""Use the event-first row-lock order in the DB score guard."""
from alembic import op

revision = "0003_lock_order"
down_revision = "0002_guards"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE OR REPLACE FUNCTION enforce_evaluation_write_window() RETURNS trigger AS $$
    DECLARE target_eval uuid; target_event uuid; eval_event uuid; target_evaluator uuid; event_state text; lifecycle text; membership_state text; active_user boolean;
    BEGIN
      target_eval := CASE WHEN TG_OP = 'DELETE' THEN OLD.evaluation_id ELSE NEW.evaluation_id END;
      target_event := CASE WHEN TG_OP = 'DELETE' THEN OLD.event_id ELSE NEW.event_id END;
      SELECT lifecycle_state::text, evaluation_state::text INTO lifecycle, event_state FROM events WHERE id = target_event FOR UPDATE;
      IF lifecycle IS NULL THEN RAISE EXCEPTION 'event not found'; END IF;
      SELECT event_id, evaluator_id INTO eval_event, target_evaluator FROM evaluations WHERE id = target_eval FOR KEY SHARE;
      IF eval_event IS NULL OR eval_event <> target_event THEN RAISE EXCEPTION 'evaluation not found for event'; END IF;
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


def downgrade():
    # Keep the safer lock order even when rolling back application features.
    pass
