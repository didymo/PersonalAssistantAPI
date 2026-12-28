"""Core tables for Sprint 1.

Column meanings are in architecture/schema.md in the planning folder. Table
names carry no schema: create_profile.sh sets search_path for both users.
"""

from alembic import op

from app.config import Settings

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLES = """
CREATE TYPE profile_type AS ENUM ('elder', 'standard', 'caregiver');
CREATE TYPE routine_category AS ENUM
  ('medication', 'meal', 'activity', 'hygiene', 'social', 'other');
CREATE TYPE routine_source AS ENUM ('manual', 'learned');
CREATE TYPE instance_status AS ENUM
  ('pending', 'completed', 'skipped', 'missed');
CREATE TYPE deviation_level AS ENUM
  ('none', 'mild', 'significant', 'critical');
CREATE TYPE notification_type AS ENUM
  ('reminder', 'suggestion', 'escalation', 'caregiver_alert', 'check_in');

-- Encrypted columns are BYTEA holding public.pgp_sym_encrypt() output, which
-- always starts with byte C3. The domain rejects text stored unencrypted by
-- mistake; it cannot prove which key was used.
CREATE DOMAIN encrypted AS BYTEA
  CHECK (substring(VALUE FROM 1 FOR 1) = '\\xc3'::bytea);

CREATE TABLE profiles (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name VARCHAR(100) NOT NULL,
  type profile_type NOT NULL,
  timezone VARCHAR(50) NOT NULL,
  settings JSONB NOT NULL DEFAULT '{}',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- One person per database.
CREATE UNIQUE INDEX idx_profiles_single ON profiles ((true));

CREATE TABLE routines (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  profile_id UUID NOT NULL REFERENCES profiles,
  name VARCHAR(200) NOT NULL,
  category routine_category NOT NULL,
  scheduled_time TIME,
  days_of_week INT[] CHECK (
    days_of_week <@ ARRAY[1, 2, 3, 4, 5, 6, 7]
    AND cardinality(days_of_week) > 0
  ),
  duration_min INT CHECK (duration_min > 0),
  priority INT NOT NULL DEFAULT 3 CHECK (priority BETWEEN 1 AND 5),
  source routine_source NOT NULL DEFAULT 'manual',
  active BOOLEAN NOT NULL DEFAULT true,
  drupal_node_id INT,
  drupal_revision_id INT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX idx_routines_drupal_node
  ON routines (drupal_node_id) WHERE drupal_node_id IS NOT NULL;

CREATE TABLE routine_instances (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  routine_id UUID NOT NULL REFERENCES routines,
  profile_id UUID NOT NULL REFERENCES profiles,
  scheduled_for TIMESTAMPTZ NOT NULL,
  is_fixed_time BOOLEAN NOT NULL,
  completed_at TIMESTAMPTZ,
  status instance_status NOT NULL DEFAULT 'pending',
  acknowledged_at TIMESTAMPTZ,
  deviation_sd FLOAT,
  deviation_level deviation_level,
  notes encrypted
);
-- One row per scheduled dose, whichever of check-in or scheduler is first.
CREATE UNIQUE INDEX idx_routine_instances_occurrence
  ON routine_instances (routine_id, scheduled_for) WHERE is_fixed_time = true;
CREATE INDEX idx_routine_instances_profile_scheduled
  ON routine_instances (profile_id, scheduled_for);

CREATE TABLE observations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  profile_id UUID NOT NULL REFERENCES profiles,
  observed_at TIMESTAMPTZ NOT NULL,
  activity_type VARCHAR(100) NOT NULL,
  source VARCHAR(50) NOT NULL,
  data encrypted NOT NULL,
  -- SET NULL so the retention job can delete an old, corrected row.
  supersedes_id UUID REFERENCES observations ON DELETE SET NULL
);
CREATE INDEX idx_observations_profile_type_time
  ON observations (profile_id, activity_type, observed_at DESC);

CREATE TABLE notifications (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  profile_id UUID NOT NULL REFERENCES profiles,
  routine_instance_id UUID REFERENCES routine_instances,
  title VARCHAR(200) NOT NULL,
  body encrypted NOT NULL,
  type notification_type NOT NULL,
  sent_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  acknowledged_at TIMESTAMPTZ,
  dismissed_at TIMESTAMPTZ,
  escalation_level INT NOT NULL DEFAULT 0
    CHECK (escalation_level BETWEEN 0 AND 2)
);
CREATE INDEX idx_notifications_profile_pending
  ON notifications (profile_id, acknowledged_at)
  WHERE acknowledged_at IS NULL;
"""


def upgrade() -> None:
    op.execute(TABLES)
    app_user = f"{Settings().profile_id}_app"
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE"
        " ON profiles, routines, routine_instances, notifications"
        f" TO {app_user}"
    )
    # No UPDATE: the activity log is append-only (ADR-006).
    op.execute(f"GRANT SELECT, INSERT, DELETE ON observations TO {app_user}")


def downgrade() -> None:
    raise NotImplementedError(
        "Undoing this would delete all of this person's data."
        " Restore a backup instead."
    )
